from __future__ import annotations

import html
import re
from datetime import date, timedelta
from typing import Any

import requests

from .config import NicheConfig, Opportunity

GRANTS_SEARCH2_URL = "https://api.grants.gov/v1/api/search2"
GRANTS_FETCH_OPP_URL = "https://api.grants.gov/v1/api/fetchOpportunity"
SAM_SEARCH_URL = "https://api.sam.gov/opportunities/v2/search"

DEFAULT_HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json",
    "User-Agent": "GrantRadarBot/0.1 (+https://grants.gov)",
}


def _strip_html(text: str) -> str:
    if not text:
        return ""
    cleaned = re.sub(r"<[^>]+>", " ", html.unescape(text))
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _to_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        cleaned = str(val).replace("$", "").replace(",", "").strip()
        if not cleaned or cleaned.lower() in {"none", "n/a", "null"}:
            return None
        num = float(cleaned)
        return num if num >= 0 else None
    except (TypeError, ValueError):
        return None


def _matches_agency_filter(opp: Opportunity, agencies: list[str]) -> bool:
    if not agencies:
        return True
    haystack = f"{opp.agency} {opp.agency_code}".lower()
    return any(a.strip().lower() in haystack for a in agencies if a.strip())


def _matches_award_filter(opp: Opportunity, niche: NicheConfig) -> bool:
    # Only exclude when explicit numeric bounds conflict with the niche bounds.
    ceiling = opp.award_ceiling
    floor = opp.award_floor
    if niche.min_award is not None and ceiling is not None and ceiling > 0:
        if ceiling < niche.min_award:
            return False
    if niche.max_award is not None and floor is not None and floor > 0:
        if floor > niche.max_award:
            return False
    return True


def fetch_grants_gov_search(
    niche: NicheConfig,
    *,
    session: requests.Session | None = None,
    timeout: int = 25,
) -> tuple[list[Opportunity], list[str]]:
    """Poll the free Grants.gov Search2 API for posted opportunities matching niche keywords."""
    sess = session or requests.Session()
    by_id: dict[str, Opportunity] = {}
    warnings: list[str] = []

    for keyword in niche.keywords:
        payload: dict[str, Any] = {
            "keyword": keyword,
            "oppStatuses": "posted",
            "rows": niche.rows_per_keyword,
        }
        try:
            resp = sess.post(
                GRANTS_SEARCH2_URL,
                json=payload,
                headers=DEFAULT_HEADERS,
                timeout=timeout,
            )
            resp.raise_for_status()
            body = resp.json()
        except Exception as exc:
            warnings.append(f"Grants.gov search failed for '{keyword}': {exc}")
            continue

        data = body.get("data") if isinstance(body, dict) else None
        hits = (data or {}).get("oppHits") if isinstance(data, dict) else None
        if not isinstance(hits, list):
            continue

        for hit in hits:
            if not isinstance(hit, dict):
                continue
            raw_id = str(hit.get("id") or "").strip()
            if not raw_id:
                continue
            opp_id = f"grants-{raw_id}"
            if opp_id in by_id:
                continue

            opp_num = str(hit.get("number") or "").strip()
            title = _strip_html(str(hit.get("title") or "Untitled Grant Opportunity"))
            agency = str(hit.get("agency") or hit.get("agencyName") or "Federal Agency").strip()
            agency_code = str(hit.get("agencyCode") or "").strip()
            open_date = str(hit.get("openDate") or "").strip()
            close_date = str(hit.get("closeDate") or "").strip()
            status = str(hit.get("oppStatus") or "posted").strip()
            cfda_raw = hit.get("cfdaList") or []
            cfda_list = [str(c) for c in cfda_raw] if isinstance(cfda_raw, list) else [str(cfda_raw)]

            opp = Opportunity(
                opportunity_id=opp_id,
                opportunity_number=opp_num,
                title=title,
                agency=agency,
                agency_code=agency_code,
                source="grants.gov",
                status=status,
                open_date=open_date,
                close_date=close_date,
                url=f"https://www.grants.gov/search-results-detail/{raw_id}",
                matched_keyword=keyword,
                raw_cfda=cfda_list,
            )

            if _matches_agency_filter(opp, niche.agencies):
                by_id[opp_id] = opp

    return list(by_id.values()), warnings


def enrich_grants_gov_opportunity(
    opp: Opportunity,
    *,
    session: requests.Session | None = None,
    timeout: int = 15,
) -> Opportunity:
    """Best-effort enrichment via Grants.gov fetchOpportunity API for synopsis, awards & eligibility."""
    if opp.source != "grants.gov" or not opp.opportunity_id.startswith("grants-"):
        return opp

    numeric_str = opp.opportunity_id.removeprefix("grants-")
    if not numeric_str.isdigit():
        return opp

    sess = session or requests.Session()
    try:
        resp = sess.post(
            GRANTS_FETCH_OPP_URL,
            json={"opportunityId": int(numeric_str)},
            headers=DEFAULT_HEADERS,
            timeout=timeout,
        )
        resp.raise_for_status()
        body = resp.json()
    except Exception:
        return opp

    data = body.get("data") if isinstance(body, dict) else None
    if not isinstance(data, dict):
        return opp

    synopsis = data.get("synopsis") if isinstance(data.get("synopsis"), dict) else {}
    desc = _strip_html(str(synopsis.get("synopsisDesc") or ""))
    if len(desc) > 2200:
        desc = desc[:2200].rsplit(" ", 1)[0] + "..."

    applicant_types = synopsis.get("applicantTypes") or []
    elig_parts: list[str] = []
    if isinstance(applicant_types, list):
        for item in applicant_types:
            if isinstance(item, dict) and item.get("description"):
                elig_parts.append(str(item["description"]).strip())
    elig_desc = _strip_html(str(synopsis.get("applicantEligibilityDesc") or ""))
    if elig_desc:
        elig_parts.append(elig_desc[:500])

    # Prefer the Search2 agency name (synopsis.agencyName often contains a grantor contact name/newline)
    raw_agency = _strip_html(
        str(data.get("agencyName") or synopsis.get("agencyName") or "")
    )
    agency_name = opp.agency
    if (
        (not agency_name or agency_name == "Federal Agency")
        and raw_agency
        and "grantor" not in raw_agency.lower()
    ):
        agency_name = raw_agency
    agency_name = _strip_html(agency_name)

    close_date = _strip_html(
        str(synopsis.get("responseDate") or synopsis.get("responseDateDesc") or opp.close_date)
    )

    return opp.model_copy(
        update={
            "agency": agency_name or opp.agency,
            "close_date": close_date or opp.close_date,
            "award_floor": _to_float(synopsis.get("awardFloor")),
            "award_ceiling": _to_float(synopsis.get("awardCeiling")),
            "estimated_funding": _to_float(synopsis.get("estimatedFunding")),
            "eligibility": "; ".join(dict.fromkeys(p for p in elig_parts if p)),
            "description": desc,
        }
    )


def fetch_sam_gov_opportunities(
    niche: NicheConfig,
    api_key: str,
    *,
    session: requests.Session | None = None,
    timeout: int = 25,
) -> tuple[list[Opportunity], list[str]]:
    """Optional SAM.gov federal contract solicitations scan when SAM_API_KEY is configured."""
    if not api_key:
        return [], []

    sess = session or requests.Session()
    by_id: dict[str, Opportunity] = {}
    warnings: list[str] = []

    today = date.today()
    posted_from = (today - timedelta(days=30)).strftime("%m/%d/%Y")
    posted_to = today.strftime("%m/%d/%Y")

    for keyword in niche.keywords:
        params = {
            "api_key": api_key,
            "postedFrom": posted_from,
            "postedTo": posted_to,
            "title": keyword,
            "limit": min(niche.rows_per_keyword, 25),
            "ptype": "o,p,k",
        }
        try:
            resp = sess.get(SAM_SEARCH_URL, params=params, timeout=timeout)
            resp.raise_for_status()
            body = resp.json()
        except Exception as exc:
            warnings.append(f"SAM.gov search failed for '{keyword}': {exc}")
            continue

        records = body.get("opportunitiesData") if isinstance(body, dict) else None
        if not isinstance(records, list):
            continue

        for rec in records:
            if not isinstance(rec, dict):
                continue
            notice_id = str(rec.get("noticeId") or "").strip()
            if not notice_id:
                continue
            opp_id = f"sam-{notice_id}"
            if opp_id in by_id:
                continue

            title = _strip_html(str(rec.get("title") or "Untitled Federal Contract"))
            agency = str(rec.get("fullParentPathName") or rec.get("department") or "Federal Agency").strip()
            agency_code = str(rec.get("fullParentPathCode") or "").strip()
            close_date = str(rec.get("responseDeadLine") or "").strip()
            open_date = str(rec.get("postedDate") or "").strip()
            set_aside = str(rec.get("typeOfSetAsideDescription") or rec.get("typeOfSetAside") or "").strip()
            sol_num = str(rec.get("solicitationNumber") or "").strip()
            ui_link = str(rec.get("uiLink") or f"https://sam.gov/opp/{notice_id}/view").strip()

            award_obj = rec.get("award") if isinstance(rec.get("award"), dict) else {}
            award_amt = _to_float(award_obj.get("amount"))

            opp = Opportunity(
                opportunity_id=opp_id,
                opportunity_number=sol_num,
                title=title,
                agency=agency,
                agency_code=agency_code,
                source="sam.gov",
                status="active",
                open_date=open_date,
                close_date=close_date,
                award_ceiling=award_amt,
                eligibility=set_aside or "See SAM.gov solicitation requirements",
                description=_strip_html(str(rec.get("description") or "")),
                url=ui_link,
                matched_keyword=keyword,
            )

            if _matches_agency_filter(opp, niche.agencies) and _matches_award_filter(opp, niche):
                by_id[opp_id] = opp

    return list(by_id.values()), warnings


def collect_niche_opportunities(
    niche: NicheConfig,
    *,
    sam_api_key: str = "",
    enrich_limit: int = 12,
) -> tuple[list[Opportunity], list[str]]:
    """Collect opportunities from Grants.gov (and SAM.gov if key is set), enriching top candidates."""
    session = requests.Session()
    warnings: list[str] = []

    grants_opps, grants_warn = fetch_grants_gov_search(niche, session=session)
    warnings.extend(grants_warn)

    sam_opps, sam_warn = fetch_sam_gov_opportunities(niche, sam_api_key, session=session)
    warnings.extend(sam_warn)

    # Enrich top Grants.gov candidates before award-range filtering so ceiling/floor & synopsis are populated
    enriched_grants: list[Opportunity] = []
    for idx, opp in enumerate(grants_opps):
        if idx < enrich_limit:
            opp = enrich_grants_gov_opportunity(opp, session=session)
        if _matches_award_filter(opp, niche):
            enriched_grants.append(opp)

    return enriched_grants + sam_opps, warnings
