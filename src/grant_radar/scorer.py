from __future__ import annotations

import json
import re
from typing import Literal

from google import genai
from pydantic import BaseModel, Field

from .config import ALLOWED_FAILOVER_MODELS, NicheConfig, Opportunity, ScoreResult


class _GeminiScoreSchema(BaseModel):
    fit_score: int = Field(ge=1, le=10, description="Fit score from 1 (poor) to 10 (ideal match).")
    decision: Literal["GO", "MAYBE", "NO-GO"] = Field(
        description="GO for fit_score >= 7, MAYBE for 5-6, NO-GO for <= 4."
    )
    deadline: str = Field(description="Application deadline date or 'Not specified — check notice'.")
    estimated_award_range: str = Field(
        description="Estimated dollar award range (e.g. '$100,000 – $500,000' or 'Not specified in notice')."
    )
    eligibility_summary: str = Field(
        description="One concise sentence summarizing who is eligible to apply."
    )
    action_brief: list[str] = Field(
        min_length=3,
        max_length=3,
        description="Exactly 3 concrete, actionable next steps for a bid/grant team.",
    )
    rationale: str = Field(description="One short sentence justifying the Go/No-Go rating.")


def _fmt_money(amount: float | None) -> str:
    if amount is None or amount <= 0:
        return ""
    if amount >= 1_000_000:
        return f"${amount / 1_000_000:.2f}M".rstrip("0").rstrip(".")
    return f"${amount:,.0f}"


def _derive_award_range(opp: Opportunity) -> str:
    floor_s = _fmt_money(opp.award_floor)
    ceil_s = _fmt_money(opp.award_ceiling)
    est_s = _fmt_money(opp.estimated_funding)
    if floor_s and ceil_s:
        return f"{floor_s} – {ceil_s}"
    if ceil_s:
        return f"Up to {ceil_s}"
    if floor_s:
        return f"From {floor_s}"
    if est_s:
        return f"Est. total pool {est_s}"
    return "Not specified in notice"


def _is_transient_error(exc: Exception) -> bool:
    text = f"{type(exc).__name__}: {exc}".lower()
    transient_markers = (
        "503",
        "429",
        "500",
        "502",
        "504",
        "unavailable",
        "resource_exhausted",
        "rate limit",
        "quota",
        "timeout",
        "timed out",
        "deadline",
        "overloaded",
        "connection",
        "temporarily",
    )
    return any(marker in text for marker in transient_markers)


def _normalize_action_bullets(bullets: list[str], opp: Opportunity) -> list[str]:
    cleaned = [b.strip().lstrip("-•* ").strip() for b in bullets if b and b.strip()]
    defaults = [
        f"Review full notice {opp.opportunity_number or opp.opportunity_id} on {opp.source} and confirm registration requirements (SAM.gov / UEI).",
        f"Verify eligibility and cost-share rules against {opp.agency} solicitation guidelines.",
        f"Assign proposal owner and build a compliance checklist ahead of deadline ({opp.close_date or 'TBD'}).",
    ]
    while len(cleaned) < 3:
        cleaned.append(defaults[len(cleaned)])
    return cleaned[:3]


def score_opportunity_offline(opp: Opportunity, niche: NicheConfig) -> ScoreResult:
    """Deterministic offline heuristic scorer when no GEMINI_API_KEY is available."""
    haystack = f"{opp.title} {opp.description} {opp.eligibility} {opp.agency}".lower()
    score = 4

    keyword_hits = 0
    for kw in niche.keywords:
        tokens = [t for t in re.split(r"\W+", kw.lower()) if len(t) > 2]
        if kw.lower() in haystack:
            keyword_hits += 2
        elif tokens and any(tok in haystack for tok in tokens):
            keyword_hits += 1

    score += min(4, keyword_hits)

    if opp.award_ceiling and niche.min_award and opp.award_ceiling >= niche.min_award:
        score += 1
    if opp.close_date:
        score += 1

    score = max(1, min(10, score))
    decision: Literal["GO", "MAYBE", "NO-GO"] = (
        "GO" if score >= 7 else ("MAYBE" if score >= 5 else "NO-GO")
    )

    eligibility = (
        opp.eligibility[:220].strip()
        if opp.eligibility
        else f"Confirm applicant eligibility criteria directly on {opp.source} for {opp.agency}."
    )
    deadline = opp.close_date or "Not specified — verify on notice page"
    award_range = _derive_award_range(opp)

    action_brief = [
        f"Open {opp.url or opp.source} and download the full NOFO/solicitation package for {opp.opportunity_number or opp.opportunity_id}.",
        f"Verify organizational eligibility ({eligibility[:90]}) and active SAM.gov / Grants.gov credentials.",
        f"Draft a 1-page Go/No-Go compliance matrix targeting the {deadline} submission deadline.",
    ]

    return ScoreResult(
        fit_score=score,
        decision=decision,
        deadline=deadline,
        estimated_award_range=award_range,
        eligibility_summary=eligibility,
        action_brief=action_brief,
        rationale=f"Matched niche '{niche.name}' keywords ({opp.matched_keyword or 'general'}) via offline scoring.",
        scoring_engine="offline-heuristic",
    )


class GeminiOpportunityScorer:
    """Scores grant/contract opportunities using the current google-genai Interactions API."""

    def __init__(
        self,
        *,
        api_key: str,
        models: list[str] | None = None,
        force_offline: bool = False,
        timeout_ms: int = 30_000,
    ) -> None:
        self.force_offline = force_offline or not bool(api_key.strip())
        self.models = models or list(ALLOWED_FAILOVER_MODELS)
        self.client: genai.Client | None = None
        if not self.force_offline:
            self.client = genai.Client(
                api_key=api_key.strip(),
                http_options={"timeout": timeout_ms},
            )
        self.warnings: list[str] = []

    def _build_prompt(self, opp: Opportunity, niche: NicheConfig) -> str:
        award_hint = _derive_award_range(opp)
        target_budget = (
            f"${niche.min_award:,}" if niche.min_award else "Any"
        ) + " to " + (
            f"${niche.max_award:,}" if niche.max_award else "Any"
        )
        return (
            "You are a senior federal capture & grant strategy analyst preparing a concise "
            "Go/No-Go brief for paying B2B alert subscribers.\n\n"
            f"SUBSCRIBER NICHE: {niche.name}\n"
            f"TARGET BUYER PROFILE: {niche.buyer_profile}\n"
            f"NICHE KEYWORDS: {', '.join(niche.keywords)}\n"
            f"TARGET AWARD RANGE: {target_budget}\n\n"
            "OPPORTUNITY DATA:\n"
            f"- Source: {opp.source}\n"
            f"- Opportunity ID: {opp.opportunity_id}\n"
            f"- Opportunity Number: {opp.opportunity_number or 'N/A'}\n"
            f"- Title: {opp.title}\n"
            f"- Agency: {opp.agency} ({opp.agency_code or 'N/A'})\n"
            f"- Status: {opp.status}\n"
            f"- Open Date: {opp.open_date or 'N/A'}\n"
            f"- Close Date / Deadline: {opp.close_date or 'Not listed'}\n"
            f"- Known Award Info: {award_hint}\n"
            f"- Eligibility Info: {opp.eligibility or 'Not explicitly listed in search metadata'}\n"
            f"- Matched Keyword: {opp.matched_keyword or 'N/A'}\n"
            f"- Synopsis / Description: {opp.description or 'No synopsis text provided in API metadata.'}\n\n"
            "INSTRUCTIONS:\n"
            "1. Score fit_score from 1 to 10 for the TARGET BUYER PROFILE.\n"
            "2. Set decision to 'GO' (7-10), 'MAYBE' (5-6), or 'NO-GO' (1-4).\n"
            "3. Extract the clearest deadline string and estimated_award_range (do not invent dollar figures if absent; say 'Not specified in notice').\n"
            "4. Write a 1-sentence eligibility_summary.\n"
            "5. Write exactly 3 concrete, practical bullets in action_brief tailored to this specific opportunity.\n"
            "6. Return valid JSON matching the required schema."
        )

    def score(self, opp: Opportunity, niche: NicheConfig) -> ScoreResult:
        if self.force_offline or self.client is None:
            return score_opportunity_offline(opp, niche)

        prompt = self._build_prompt(opp, niche)
        schema = _GeminiScoreSchema.model_json_schema()
        last_error: Exception | None = None

        for idx, model in enumerate(self.models):
            try:
                interaction = self.client.interactions.create(
                    model=model,
                    input=prompt,
                    response_format={
                        "type": "text",
                        "mime_type": "application/json",
                        "schema": schema,
                    },
                )
                raw_text = (interaction.output_text or "").strip()
                if not raw_text:
                    raise ValueError(f"Empty output_text returned by {model}")

                parsed = _GeminiScoreSchema.model_validate(json.loads(raw_text))
                bullets = _normalize_action_bullets(parsed.action_brief, opp)
                return ScoreResult(
                    fit_score=parsed.fit_score,
                    decision=parsed.decision,
                    deadline=parsed.deadline.strip() or (opp.close_date or "Not specified"),
                    estimated_award_range=parsed.estimated_award_range.strip()
                    or _derive_award_range(opp),
                    eligibility_summary=parsed.eligibility_summary.strip(),
                    action_brief=bullets,
                    rationale=parsed.rationale.strip(),
                    scoring_engine=model,
                )
            except Exception as exc:
                last_error = exc
                has_more = idx + 1 < len(self.models)
                if has_more and _is_transient_error(exc):
                    self.warnings.append(
                        f"Model {model} transient error on {opp.opportunity_id}; failing over to {self.models[idx + 1]}."
                    )
                    continue
                if has_more:
                    self.warnings.append(
                        f"Model {model} failed on {opp.opportunity_id} ({type(exc).__name__}); trying {self.models[idx + 1]}."
                    )
                    continue

        if last_error is not None:
            self.warnings.append(
                f"All Gemini models failed for {opp.opportunity_id} ({type(last_error).__name__}); used offline heuristic."
            )
        return score_opportunity_offline(opp, niche)
