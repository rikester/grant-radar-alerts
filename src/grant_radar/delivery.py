"""Zero-cost automated subscriber email delivery via standard SMTP (Brevo/Resend/Gmail free tiers)."""

from __future__ import annotations

import json
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from pathlib import Path

from .config import AppSettings


@dataclass(frozen=True)
class Subscriber:
    email: str
    name: str
    niches: tuple[str, ...]
    active: bool = True


@dataclass(frozen=True)
class DeliveryReport:
    niche_id: str
    attempted: int
    sent: int
    skipped_reason: str = ""


def load_subscribers(path: Path) -> list[Subscriber]:
    """Load active subscribers from subscribers.json (creates a sample file if missing)."""
    if not path.is_file():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    items = raw.get("subscribers", []) if isinstance(raw, dict) else []
    results: list[Subscriber] = []
    for entry in items:
        if not isinstance(entry, dict):
            continue
        email = str(entry.get("email") or "").strip()
        if not email or "@" not in email:
            continue
        niches = tuple(str(n).strip() for n in (entry.get("niches") or []) if str(n).strip())
        results.append(
            Subscriber(
                email=email,
                name=str(entry.get("name") or "").strip(),
                niches=niches,
                active=bool(entry.get("active", True)),
            )
        )
    return results


def send_niche_brief_to_subscribers(
    *,
    niche_id: str,
    niche_name: str,
    run_date: str,
    html_path: Path,
    markdown_path: Path,
    settings: AppSettings,
    dry_run: bool = False,
) -> DeliveryReport:
    """Deliver a niche's daily HTML brief to every active subscriber subscribed to that niche."""
    subscribers = [
        s
        for s in load_subscribers(settings.subscribers_path)
        if s.active and (niche_id in s.niches or "all" in s.niches)
    ]
    if not subscribers:
        return DeliveryReport(
            niche_id=niche_id,
            attempted=0,
            sent=0,
            skipped_reason="no active subscribers for this niche",
        )

    if dry_run or not settings.has_smtp:
        reason = "dry-run" if dry_run else "SMTP not configured in .env"
        return DeliveryReport(
            niche_id=niche_id,
            attempted=len(subscribers),
            sent=0,
            skipped_reason=reason,
        )

    html_body = html_path.read_text(encoding="utf-8")
    plain_body = (
        markdown_path.read_text(encoding="utf-8")
        if markdown_path.is_file()
        else f"Daily Grant & Contract Radar — {niche_name} ({run_date})"
    )
    subject = f"[{niche_name}] Daily Federal Grant & Contract Radar — {run_date}"

    sent_count = 0
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as server:
        server.starttls()
        server.login(settings.smtp_user, settings.smtp_pass)
        for sub in subscribers:
            msg = EmailMessage()
            msg["Subject"] = subject
            msg["From"] = f"{settings.sender_name} <{settings.sender_email}>"
            msg["To"] = f"{sub.name} <{sub.email}>" if sub.name else sub.email
            msg.set_content(plain_body, charset="utf-8")
            msg.add_alternative(html_body, subtype="html", charset="utf-8")
            server.send_message(msg)
            sent_count += 1

    return DeliveryReport(
        niche_id=niche_id,
        attempted=len(subscribers),
        sent=sent_count,
    )
