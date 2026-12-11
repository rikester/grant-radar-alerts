from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from dotenv import dotenv_values
from pydantic import BaseModel, Field

ALLOWED_FAILOVER_MODELS: list[str] = [
    "gemini-3.5-flash-lite",
    "gemini-4-hydrogen",
    "gemini-4-argon",
]

DEPRECATED_PREFIXES: tuple[str, ...] = (
    "gemini-2.5",
    "gemini-2.0",
    "gemini-1.5",
    "gemini-1.0",
)


class NicheConfig(BaseModel):
    id: str
    name: str
    enabled: bool = True
    buyer_profile: str
    keywords: list[str] = Field(default_factory=list)
    min_award: int | None = None
    max_award: int | None = None
    agencies: list[str] = Field(default_factory=list)
    rows_per_keyword: int = 15
    max_results_to_score: int = 8
    min_fit_score: int = 5


class NichesFile(BaseModel):
    niches: list[NicheConfig]


class Opportunity(BaseModel):
    opportunity_id: str
    opportunity_number: str = ""
    title: str
    agency: str = "Unknown Agency"
    agency_code: str = ""
    source: Literal["grants.gov", "sam.gov"] = "grants.gov"
    status: str = "posted"
    open_date: str = ""
    close_date: str = ""
    award_floor: float | None = None
    award_ceiling: float | None = None
    estimated_funding: float | None = None
    eligibility: str = ""
    description: str = ""
    url: str = ""
    matched_keyword: str = ""
    raw_cfda: list[str] = Field(default_factory=list)


class ScoreResult(BaseModel):
    fit_score: int = Field(ge=1, le=10)
    decision: Literal["GO", "MAYBE", "NO-GO"]
    deadline: str
    estimated_award_range: str
    eligibility_summary: str
    action_brief: list[str] = Field(min_length=3, max_length=3)
    rationale: str = ""
    scoring_engine: str = "offline-heuristic"


class ScoredOpportunity(BaseModel):
    opportunity: Opportunity
    score: ScoreResult


@dataclass(frozen=True)
class AppSettings:
    project_root: Path
    gemini_api_key: str
    gemini_key_source: str
    gemini_models: list[str]
    sam_api_key: str
    sender_name: str
    sender_email: str
    subscription_price: str
    checkout_url: str
    checkout_custom_url: str
    smtp_host: str
    smtp_port: int
    smtp_user: str
    smtp_pass: str
    work_dir: Path
    output_dir: Path
    site_dir: Path
    niches_path: Path
    state_path: Path
    subscribers_path: Path

    @property
    def has_smtp(self) -> bool:
        return bool(self.smtp_host and self.smtp_user and self.smtp_pass)


def get_project_root() -> Path:
    # src/grant_radar/config.py -> project root is two levels up from src/
    return Path(__file__).resolve().parents[2]


def _read_env_file(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    raw = dotenv_values(path)
    return {k: (v or "").strip() for k, v in raw.items() if k}


def _build_model_chain(requested_model: str) -> list[str]:
    model = requested_model.strip()
    if not model or any(model.startswith(p) for p in DEPRECATED_PREFIXES):
        model = "gemini-3.5-flash-lite"
    chain = [model]
    for fallback in ALLOWED_FAILOVER_MODELS:
        if fallback not in chain:
            chain.append(fallback)
    return chain


def load_settings(project_root: Path | None = None) -> AppSettings:
    root = project_root or get_project_root()
    local_env = _read_env_file(root / ".env")
    fallback_env_path = root.parent / "clipping-bot" / ".env"

    def get_val(key: str, default: str = "") -> str:
        env_v = os.environ.get(key, "").strip()
        if env_v:
            return env_v
        local_v = local_env.get(key, "").strip()
        if local_v:
            return local_v
        return default

    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    key_source = "environment" if gemini_key else "none"

    if not gemini_key:
        local_key = local_env.get("GEMINI_API_KEY", "").strip()
        if local_key:
            gemini_key = local_key
            key_source = ".env"

    if not gemini_key and fallback_env_path.is_file():
        fallback_env = _read_env_file(fallback_env_path)
        fallback_key = fallback_env.get("GEMINI_API_KEY", "").strip()
        if fallback_key:
            gemini_key = fallback_key
            key_source = "../clipping-bot/.env"

    requested_model = get_val("GEMINI_MODEL", "gemini-3.5-flash-lite")
    models = _build_model_chain(requested_model)

    work_dir = root / "work"
    output_dir = root / "output"
    site_dir = root / "site"
    try:
        smtp_port = int(get_val("SMTP_PORT", "587"))
    except ValueError:
        smtp_port = 587
    return AppSettings(
        project_root=root,
        gemini_api_key=gemini_key,
        gemini_key_source=key_source,
        gemini_models=models,
        sam_api_key=get_val("SAM_API_KEY", ""),
        sender_name=get_val("SENDER_NAME", "Grant Radar Alerts"),
        sender_email=get_val("SENDER_EMAIL", "alerts@example.com"),
        subscription_price=get_val("SUBSCRIPTION_PRICE", "$99/mo"),
        checkout_url=get_val("CHECKOUT_URL", ""),
        checkout_custom_url=get_val("CHECKOUT_CUSTOM_URL", get_val("CHECKOUT_URL", "")),
        smtp_host=get_val("SMTP_HOST", ""),
        smtp_port=smtp_port,
        smtp_user=get_val("SMTP_USER", ""),
        smtp_pass=get_val("SMTP_PASS", ""),
        work_dir=work_dir,
        output_dir=output_dir,
        site_dir=site_dir,
        niches_path=root / "niches.json",
        state_path=work_dir / "state.json",
        subscribers_path=root / "subscribers.json",
    )


def load_niches(niches_path: Path) -> list[NicheConfig]:
    with niches_path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    parsed = NichesFile.model_validate(data)
    return parsed.niches
