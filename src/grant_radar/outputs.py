from __future__ import annotations

import csv
import html
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formatdate
from pathlib import Path

from .config import AppSettings, NicheConfig, ScoredOpportunity


@dataclass(frozen=True)
class OutputBundle:
    niche_dir: Path
    markdown_path: Path
    html_path: Path
    pitch_eml_path: Path
    csv_path: Path


def _decision_colors(decision: str) -> tuple[str, str]:
    if decision == "GO":
        return ("#065f46", "#d1fae5")
    if decision == "MAYBE":
        return ("#92400e", "#fef3c7")
    return ("#991b1b", "#fee2e2")


def _md_cell(text: str) -> str:
    return " ".join(text.replace("|", "\\|").split())


def render_markdown_brief(
    niche: NicheConfig,
    scored: list[ScoredOpportunity],
    run_date: str,
    settings: AppSettings,
) -> str:
    go_count = sum(1 for item in scored if item.score.decision == "GO")
    maybe_count = sum(1 for item in scored if item.score.decision == "MAYBE")
    nogo_count = sum(1 for item in scored if item.score.decision == "NO-GO")

    lines: list[str] = [
        f"# Daily Grant & Contract Radar — {niche.name}",
        f"**Date:** {run_date}  ",
        f"**Target Profile:** {niche.buyer_profile}  ",
        f"**New Opportunities Analyzed:** {len(scored)} (`{go_count} GO` · `{maybe_count} MAYBE` · `{nogo_count} NO-GO`)",
        "",
    ]

    if not scored:
        lines.append(
            "_No brand-new matching opportunities were posted since the last scan. "
            "Your deduplication state is up to date._"
        )
        return "\n".join(lines) + "\n"

    lines.extend(
        [
            "## Quick Summary",
            "",
            "| Score | Decision | Opportunity | Agency | Deadline | Est. Award |",
            "| :---: | :---: | :--- | :--- | :--- | :--- |",
        ]
    )

    for item in scored:
        opp = item.opportunity
        sc = item.score
        safe_title = _md_cell(opp.title)
        title_cell = f"[{safe_title}]({opp.url})" if opp.url else safe_title
        lines.append(
            f"| **{sc.fit_score}/10** | **{sc.decision}** | {title_cell} | {_md_cell(opp.agency)} | {_md_cell(sc.deadline)} | {_md_cell(sc.estimated_award_range)} |"
        )

    lines.extend(["", "## Go/No-Go Action Briefs", ""])

    for idx, item in enumerate(scored, start=1):
        opp = item.opportunity
        sc = item.score
        lines.extend(
            [
                f"### {idx}. {opp.title}",
                f"- **Decision:** `{sc.decision}` (**Fit Score: {sc.fit_score}/10**) · _Engine: {sc.scoring_engine}_",
                f"- **Agency / Source:** {opp.agency} (`{opp.source}` · ID `{opp.opportunity_number or opp.opportunity_id}`)",
                f"- **Deadline:** {sc.deadline}",
                f"- **Estimated Award Range:** {sc.estimated_award_range}",
                f"- **Eligibility Summary:** {sc.eligibility_summary}",
                f"- **Why It Scored {sc.fit_score}/10:** {sc.rationale}",
                f"- **Notice Link:** {opp.url or 'N/A'}",
                "",
                "**3-Step Action Brief:**",
            ]
        )
        for bullet in sc.action_brief:
            lines.append(f"- {bullet}")
        lines.append("")

    lines.extend(
        [
            "---",
            f"_Prepared by {settings.sender_name} ({settings.sender_email}). "
            "Delivered asynchronously via email/chat — reply anytime to adjust keywords, agencies, or award ranges._",
        ]
    )
    return "\n".join(lines) + "\n"


def render_html_brief(
    niche: NicheConfig,
    scored: list[ScoredOpportunity],
    run_date: str,
    settings: AppSettings,
) -> str:
    go_count = sum(1 for item in scored if item.score.decision == "GO")
    maybe_count = sum(1 for item in scored if item.score.decision == "MAYBE")
    nogo_count = sum(1 for item in scored if item.score.decision == "NO-GO")

    cards_html: list[str] = []
    if not scored:
        cards_html.append(
            '<div style="background:#ffffff;border:1px solid #e2e8f0;border-radius:10px;padding:24px;'
            'color:#475569;font-size:15px;">'
            "No brand-new matching opportunities were posted since your last scan. "
            "We'll alert you as soon as fresh solicitations drop."
            "</div>"
        )
    else:
        for item in scored:
            opp = item.opportunity
            sc = item.score
            fg, bg = _decision_colors(sc.decision)
            bullets_html = "".join(
                f'<li style="margin:0 0 6px 0;color:#1e293b;line-height:1.45;">{html.escape(b)}</li>'
                for b in sc.action_brief
            )
            cta_html = (
                f'<a href="{html.escape(opp.url)}" '
                'style="display:inline-block;margin-top:12px;padding:9px 16px;background:#0f172a;'
                'color:#ffffff;text-decoration:none;border-radius:6px;font-size:13px;font-weight:600;">'
                "Open Official Solicitation &rarr;</a>"
                if opp.url
                else ""
            )

            cards_html.append(
                f"""
                <div style="background:#ffffff;border:1px solid #e2e8f0;border-radius:10px;padding:20px 22px;margin-bottom:16px;">
                  <div style="margin-bottom:10px;">
                    <span style="display:inline-block;padding:4px 10px;border-radius:999px;font-size:12px;font-weight:700;color:{fg};background:{bg};letter-spacing:0.4px;">
                      {html.escape(sc.decision)} &middot; {sc.fit_score}/10
                    </span>
                    <span style="display:inline-block;margin-left:8px;font-size:12px;color:#64748b;">
                      {html.escape(opp.source.upper())} &middot; {html.escape(opp.opportunity_number or opp.opportunity_id)}
                    </span>
                  </div>
                  <h2 style="margin:0 0 8px 0;font-size:17px;line-height:1.35;color:#0f172a;">
                    {html.escape(opp.title)}
                  </h2>
                  <p style="margin:0 0 12px 0;font-size:13px;color:#475569;">
                    <strong>Agency:</strong> {html.escape(opp.agency)}
                  </p>
                  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f8fafc;border-radius:8px;margin-bottom:12px;">
                    <tr>
                      <td style="padding:10px 12px;font-size:13px;color:#334155;width:50%;">
                        <div style="font-size:11px;text-transform:uppercase;color:#64748b;font-weight:600;">Deadline</div>
                        <div style="margin-top:2px;font-weight:600;color:#0f172a;">{html.escape(sc.deadline)}</div>
                      </td>
                      <td style="padding:10px 12px;font-size:13px;color:#334155;width:50%;border-left:1px solid #e2e8f0;">
                        <div style="font-size:11px;text-transform:uppercase;color:#64748b;font-weight:600;">Estimated Award</div>
                        <div style="margin-top:2px;font-weight:600;color:#0f172a;">{html.escape(sc.estimated_award_range)}</div>
                      </td>
                    </tr>
                  </table>
                  <p style="margin:0 0 10px 0;font-size:13px;color:#334155;line-height:1.5;">
                    <strong>Eligibility:</strong> {html.escape(sc.eligibility_summary)}
                  </p>
                  <p style="margin:0 0 10px 0;font-size:13px;color:#475569;line-height:1.45;">
                    <strong>Analyst Note:</strong> {html.escape(sc.rationale)}
                  </p>
                  <div style="font-size:12px;text-transform:uppercase;color:#0f172a;font-weight:700;letter-spacing:0.3px;margin:12px 0 6px 0;">
                    3-Bullet Action Brief
                  </div>
                  <ul style="margin:0;padding-left:18px;font-size:13px;">
                    {bullets_html}
                  </ul>
                  {cta_html}
                </div>
                """
            )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Daily Grant &amp; Contract Radar — {html.escape(niche.name)} ({html.escape(run_date)})</title>
</head>
<body style="margin:0;padding:0;background:#f1f5f9;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;color:#0f172a;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f1f5f9;padding:24px 12px;">
    <tr>
      <td align="center">
        <table role="presentation" width="640" cellpadding="0" cellspacing="0" style="max-width:640px;width:100%;">
          <tr>
            <td style="background:#0f172a;color:#ffffff;padding:24px 26px;border-radius:12px 12px 0 0;">
              <div style="font-size:12px;text-transform:uppercase;letter-spacing:1px;color:#38bdf8;font-weight:700;">
                {html.escape(settings.sender_name)} &middot; Daily Subscriber Brief
              </div>
              <h1 style="margin:6px 0 6px 0;font-size:22px;line-height:1.25;color:#ffffff;">
                {html.escape(niche.name)}
              </h1>
              <div style="font-size:13px;color:#cbd5e1;">
                Scan Date: {html.escape(run_date)} &nbsp;|&nbsp; New Opportunities: {len(scored)}
              </div>
            </td>
          </tr>
          <tr>
            <td style="background:#ffffff;border-left:1px solid #e2e8f0;border-right:1px solid #e2e8f0;border-bottom:1px solid #e2e8f0;padding:14px 24px;border-radius:0 0 12px 12px;">
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0">
                <tr>
                  <td style="font-size:13px;color:#065f46;font-weight:700;">GO: {go_count}</td>
                  <td style="font-size:13px;color:#92400e;font-weight:700;text-align:center;">MAYBE: {maybe_count}</td>
                  <td style="font-size:13px;color:#991b1b;font-weight:700;text-align:right;">NO-GO: {nogo_count}</td>
                </tr>
              </table>
            </td>
          </tr>
          <tr>
            <td style="padding-top:18px;">
              {"".join(cards_html)}
            </td>
          </tr>
          <tr>
            <td style="padding:12px 8px 24px 8px;text-align:center;font-size:12px;color:#64748b;line-height:1.5;">
              Sent by {html.escape(settings.sender_name)} ({html.escape(settings.sender_email)}).<br />
              Want to tweak your keywords, target agencies, or award range? Just reply to this email — no calls needed.
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>
"""


def write_pitch_eml(
    path: Path,
    niche: NicheConfig,
    scored: list[ScoredOpportunity],
    run_date: str,
    settings: AppSettings,
) -> None:
    """Create an unsent .eml draft (X-Unsent: 1) offering 2 free matched opportunities via email only."""
    strong = [item for item in scored if item.score.fit_score >= niche.min_fit_score]
    top_two = (strong if len(strong) >= 2 else scored)[:2]

    lines: list[str] = [
        "Hi [First Name / Team],",
        "",
        f"I run an automated daily federal grant & contract alert brief for {niche.name} teams.",
        f"While scanning today's live federal postings ({run_date}), I flagged {len(top_two) or 'two'} "
        "open opportunities that look directly relevant to your work—sharing them here for free:",
        "",
    ]

    if top_two:
        for idx, item in enumerate(top_two, start=1):
            opp = item.opportunity
            sc = item.score
            lines.extend(
                [
                    f"{idx}) {opp.title}",
                    f"   - Agency: {opp.agency}",
                    f"   - Fit Rating: {sc.fit_score}/10 ({sc.decision}) | Deadline: {sc.deadline}",
                    f"   - Estimated Award: {sc.estimated_award_range}",
                    f"   - Eligibility: {sc.eligibility_summary}",
                    f"   - First Step: {sc.action_brief[0]}",
                    f"   - Link: {opp.url or 'Available on Grants.gov'}",
                    "",
                ]
            )
    else:
        lines.extend(
            [
                "1) [Sample Opportunity #1 — run again when new postings drop]",
                "2) [Sample Opportunity #2 — run again when new postings drop]",
                "",
            ]
        )

    lines.extend(
        [
            "Everything is delivered cleanly by email (no phone calls or discovery meetings required).",
            f"Subscribers receive a daily Go/No-Go digest filtered to their exact keywords, agencies, "
            f"and award sizes for {settings.subscription_price}.",
            "",
            "If you'd like me to send a custom 3-day free trial brief tailored to your capabilities, "
            "just reply to this email with 3–5 keywords and your ideal award size.",
            "",
            "Best,",
            settings.sender_name,
            settings.sender_email,
        ]
    )

    msg = EmailMessage()
    msg["From"] = f"{settings.sender_name} <{settings.sender_email}>"
    msg["To"] = "prospect@example.com"
    msg["Date"] = formatdate(localtime=True)
    msg["Subject"] = f"2 open {niche.name} funding matches from today's federal scan ({run_date})"
    msg["X-Unsent"] = "1"
    msg.set_content("\n".join(lines), charset="utf-8")

    path.write_bytes(msg.as_bytes())


CSV_FIELDS = [
    "date_discovered",
    "opportunity_id",
    "opportunity_number",
    "source",
    "niche_id",
    "fit_score",
    "decision",
    "title",
    "agency",
    "deadline",
    "estimated_award_range",
    "eligibility_summary",
    "action_brief",
    "rationale",
    "url",
    "scoring_engine",
]


def update_opportunities_csv(
    csv_path: Path,
    niche: NicheConfig,
    scored: list[ScoredOpportunity],
    run_date: str,
) -> None:
    existing_rows: dict[str, dict[str, str]] = {}
    if csv_path.is_file():
        with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                key = row.get("opportunity_id") or ""
                if key:
                    existing_rows[key] = row

    for item in scored:
        opp = item.opportunity
        sc = item.score
        existing_rows[opp.opportunity_id] = {
            "date_discovered": existing_rows.get(opp.opportunity_id, {}).get(
                "date_discovered", run_date
            ),
            "opportunity_id": opp.opportunity_id,
            "opportunity_number": opp.opportunity_number,
            "source": opp.source,
            "niche_id": niche.id,
            "fit_score": str(sc.fit_score),
            "decision": sc.decision,
            "title": opp.title,
            "agency": opp.agency,
            "deadline": sc.deadline,
            "estimated_award_range": sc.estimated_award_range,
            "eligibility_summary": sc.eligibility_summary,
            "action_brief": " | ".join(sc.action_brief),
            "rationale": sc.rationale,
            "url": opp.url,
            "scoring_engine": sc.scoring_engine,
        }

    ordered = sorted(
        existing_rows.values(),
        key=lambda r: (r.get("date_discovered", ""), int(r.get("fit_score") or 0)),
        reverse=True,
    )

    with csv_path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for row in ordered:
            writer.writerow({k: row.get(k, "") for k in CSV_FIELDS})


def write_niche_outputs(
    niche: NicheConfig,
    scored: list[ScoredOpportunity],
    run_date: str,
    settings: AppSettings,
) -> OutputBundle:
    niche_dir = settings.output_dir / niche.id
    niche_dir.mkdir(parents=True, exist_ok=True)

    md_path = niche_dir / f"daily_brief_{run_date}.md"
    html_path = niche_dir / f"daily_brief_{run_date}.html"
    eml_path = niche_dir / f"sample_pitch_{run_date}.eml"
    csv_path = niche_dir / "opportunities.csv"

    md_path.write_text(
        render_markdown_brief(niche, scored, run_date, settings), encoding="utf-8"
    )
    html_path.write_text(
        render_html_brief(niche, scored, run_date, settings), encoding="utf-8"
    )
    write_pitch_eml(eml_path, niche, scored, run_date, settings)
    update_opportunities_csv(csv_path, niche, scored, run_date)

    return OutputBundle(
        niche_dir=niche_dir,
        markdown_path=md_path,
        html_path=html_path,
        pitch_eml_path=eml_path,
        csv_path=csv_path,
    )
