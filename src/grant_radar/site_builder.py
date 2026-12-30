"""Static B2B landing page & redacted live-sample generator for Grant Radar (zero hosting cost)."""

from __future__ import annotations

import csv
import html
import shutil
from datetime import datetime, timezone
from pathlib import Path

from .config import AppSettings, NicheConfig


def _load_recent_niche_rows(output_dir: Path, niches: list[NicheConfig]) -> list[dict[str, str]]:
    niche_names = {n.id: n.name for n in niches}
    rows: list[dict[str, str]] = []
    for niche in niches:
        csv_path = output_dir / niche.id / "opportunities.csv"
        if not csv_path.is_file():
            continue
        with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
            for row in csv.DictReader(fh):
                row["_niche_name"] = niche_names.get(niche.id, niche.id)
                rows.append(row)
    rows.sort(
        key=lambda r: (r.get("date_discovered", ""), int(r.get("fit_score") or 0)),
        reverse=True,
    )
    return rows


def build_grant_radar_site(settings: AppSettings, niches: list[NicheConfig]) -> Path:
    """Generate site/index.html with live redacted federal opportunities for free GitHub Pages hosting."""
    rows = _load_recent_niche_rows(settings.output_dir, niches)
    top_samples = rows[:12]
    go_count = sum(1 for r in rows if (r.get("decision") or "").upper() == "GO")
    checkout_url = settings.checkout_url or f"mailto:{settings.sender_email}?subject=Grant%20Radar%203-Day%20Free%20Trial"
    checkout_custom_url = settings.checkout_custom_url or checkout_url
    updated_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    sample_rows_html: list[str] = []
    for r in top_samples:
        decision = (r.get("decision") or "MAYBE").upper()
        badge_cls = "b-go" if decision == "GO" else ("b-maybe" if decision == "MAYBE" else "b-nogo")
        sample_rows_html.append(
            f"""
            <tr>
              <td><span class="badge {badge_cls}">{html.escape(decision)} · {html.escape(r.get('fit_score') or '-')}/10</span></td>
              <td><strong>{html.escape(r.get('title') or '')}</strong><br /><span class="muted">{html.escape(r.get('_niche_name') or '')}</span></td>
              <td>{html.escape(r.get('agency') or '')}</td>
              <td>{html.escape(r.get('estimated_award_range') or 'TBD')}</td>
              <td style="white-space:nowrap;">{html.escape(r.get('deadline') or 'See notice')}</td>
              <td><a href="{html.escape(checkout_url)}">Unlock Brief &rarr;</a></td>
            </tr>
            """
        )

    if not sample_rows_html:
        sample_rows_html.append(
            '<tr><td colspan="6" style="text-align:center;color:#64748b;padding:24px;">Run a daily scan to populate live federal opportunities.</td></tr>'
        )

    niche_cards = "".join(
        f"""
        <div class="niche-card">
          <div class="niche-tag">DAILY EMAIL BRIEF</div>
          <h3>{html.escape(n.name)}</h3>
          <p>{html.escape(n.buyer_profile)}</p>
        </div>
        """
        for n in niches
        if n.enabled
    )

    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{html.escape(settings.sender_name)} — Daily Federal Grant &amp; Contract Go/No-Go Briefs</title>
  <meta name="description" content="Automated daily Grants.gov and SAM.gov opportunity radar with AI Go/No-Go scoring delivered straight to your inbox. Zero phone calls." />
  <link rel="canonical" href="https://grant-radar.louis-gilson.workers.dev/" />
  <link rel="icon" href="/favicon.ico" sizes="any" />
  <meta property="og:title" content="{html.escape(settings.sender_name)} — Daily Federal Grant &amp; Contract Go/No-Go Briefs" />
  <meta property="og:description" content="Automated daily Grants.gov and SAM.gov opportunity radar with AI Go/No-Go scoring delivered straight to your inbox. Zero phone calls." />
  <meta property="og:type" content="website" />
  <meta property="og:url" content="https://grant-radar.louis-gilson.workers.dev/" />
  <meta property="og:image" content="https://grant-radar.louis-gilson.workers.dev/og-image.png" />
  <meta name="twitter:card" content="summary_large_image" />
  <style>
    :root {{
      --bg: #f8fafc;
      --surface: #ffffff;
      --ink: #0f172a;
      --muted: #475569;
      --border: #e2e8f0;
      --accent: #0f766e;
      --accent-dark: #115e59;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
      background: var(--bg);
      color: var(--ink);
      line-height: 1.55;
    }}
    a {{ color: var(--accent); text-decoration: none; font-weight: 600; }}
    a:hover {{ text-decoration: underline; }}
    .wrap {{ max-width: 1080px; margin: 0 auto; padding: 0 20px; }}
    header {{
      background: var(--surface);
      border-bottom: 1px solid var(--border);
      position: sticky;
      top: 0;
      z-index: 10;
    }}
    .nav {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding: 16px 0;
      gap: 16px;
      flex-wrap: wrap;
    }}
    .brand {{ font-weight: 800; font-size: 1.05rem; color: var(--ink); }}
    .btn {{
      display: inline-block;
      background: var(--accent);
      color: #ffffff;
      padding: 10px 18px;
      border-radius: 8px;
      font-weight: 700;
      border: 1px solid transparent;
    }}
    .btn:hover {{ background: var(--accent-dark); text-decoration: none; }}
    .btn-outline {{
      background: var(--surface);
      color: var(--ink);
      border-color: var(--border);
    }}
    .hero {{ padding: 60px 0 36px; text-align: center; }}
    .pill {{
      display: inline-block;
      padding: 5px 12px;
      border-radius: 999px;
      background: #ccfbf1;
      color: #115e59;
      font-size: 0.8rem;
      font-weight: 700;
      margin-bottom: 14px;
    }}
    h1 {{
      margin: 0 auto 14px;
      max-width: 780px;
      font-size: clamp(1.95rem, 4.2vw, 3rem);
      line-height: 1.14;
      letter-spacing: -0.02em;
    }}
    .sub {{ max-width: 660px; margin: 0 auto 26px; color: var(--muted); font-size: 1.05rem; }}
    .cta-row {{ display: flex; gap: 12px; justify-content: center; flex-wrap: wrap; }}
    .stats {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
      gap: 14px;
      margin: 34px 0;
    }}
    .stat {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 18px;
    }}
    .stat-label {{ font-size: 0.78rem; text-transform: uppercase; color: var(--muted); font-weight: 700; }}
    .stat-val {{ font-size: 1.7rem; font-weight: 800; margin-top: 4px; }}
    .section {{ padding: 30px 0; }}
    .niche-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
      gap: 16px;
      margin-top: 16px;
    }}
    .niche-card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 20px;
    }}
    .niche-tag {{ font-size: 0.72rem; font-weight: 800; color: var(--accent); letter-spacing: 0.5px; }}
    .niche-card h3 {{ margin: 6px 0 8px; font-size: 1.1rem; }}
    .niche-card p {{ margin: 0; color: var(--muted); font-size: 0.9rem; }}
    .table-wrap {{
      overflow-x: auto;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      margin-top: 14px;
    }}
    table {{ width: 100%; border-collapse: collapse; min-width: 740px; font-size: 0.9rem; }}
    th, td {{ padding: 12px 14px; text-align: left; border-bottom: 1px solid var(--border); vertical-align: top; }}
    th {{ background: #f1f5f9; font-size: 0.76rem; text-transform: uppercase; color: var(--muted); }}
    .muted {{ color: var(--muted); font-size: 0.82rem; }}
    .badge {{ display: inline-block; padding: 3px 9px; border-radius: 999px; font-size: 0.75rem; font-weight: 700; white-space: nowrap; }}
    .b-go {{ background: #d1fae5; color: #065f46; }}
    .b-maybe {{ background: #fef3c7; color: #92400e; }}
    .b-nogo {{ background: #fee2e2; color: #991b1b; }}
    .pricing {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
      gap: 18px;
      margin-top: 18px;
    }}
    .plan {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 26px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
    }}
    .plan.featured {{ border-color: var(--accent); box-shadow: 0 0 0 1px rgba(15, 118, 110, 0.25); }}
    .price {{ font-size: 2.1rem; font-weight: 800; margin: 10px 0; }}
    .price span {{ font-size: 0.95rem; font-weight: 500; color: var(--muted); }}
    .plan ul {{ padding-left: 18px; color: var(--muted); margin: 12px 0 22px; }}
    .plan li {{ margin-bottom: 8px; }}
    footer {{
      margin: 40px 0 54px;
      text-align: center;
      color: var(--muted);
      font-size: 0.85rem;
    }}
  </style>
</head>
<body>
  <header>
    <div class="wrap nav">
      <div class="brand">{html.escape(settings.sender_name)}</div>
      <div style="display:flex;gap:18px;align-items:center;">
        <a href="#live-radar">Recent Matches</a>
        <a href="#pricing">Pricing</a>
        <a class="btn" href="{html.escape(checkout_url)}">Start Free 3-Day Trial</a>
      </div>
    </div>
  </header>

  <main class="wrap">
    <section class="hero">
      <div class="pill">UPDATED {html.escape(updated_utc)} · 100% ASYNC EMAIL DELIVERY · ZERO SALES CALLS</div>
      <h1>Stop Missing $100k–$5M Federal Grants &amp; Contracts</h1>
      <p class="sub">
        Every morning we scan Grants.gov and SAM.gov, filter out the noise, score every new solicitation 1–10 (GO / MAYBE / NO-GO), and email your team a 3-bullet action brief.
      </p>
      <div class="cta-row">
        <a class="btn" href="{html.escape(checkout_url)}">Subscribe ({html.escape(settings.subscription_price)})</a>
        <a class="btn btn-outline" href="#live-radar">See Live Scored Matches</a>
      </div>
    </section>

    <section class="stats">
      <div class="stat">
        <div class="stat-label">Opportunities Tracked</div>
        <div class="stat-val">{len(rows)}</div>
      </div>
      <div class="stat">
        <div class="stat-label">Rated "GO"</div>
        <div class="stat-val">{go_count}</div>
      </div>
      <div class="stat">
        <div class="stat-label">Active Verticals</div>
        <div class="stat-val">{sum(1 for n in niches if n.enabled)}</div>
      </div>
      <div class="stat">
        <div class="stat-label">Delivery Format</div>
        <div class="stat-val">Daily Email</div>
      </div>
    </section>

    <section class="section">
      <h2>Active Funding Verticals</h2>
      <div class="niche-grid">{niche_cards}</div>
    </section>

    <section id="live-radar" class="section">
      <h2>Recent Scored Federal Opportunities</h2>
      <p class="muted">Subscribers receive direct solicitation links, eligibility breakdowns, and 3-step action briefs every morning.</p>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Rating</th>
              <th>Solicitation</th>
              <th>Agency</th>
              <th>Est. Award</th>
              <th>Deadline</th>
              <th>Action Brief</th>
            </tr>
          </thead>
          <tbody>
            {"".join(sample_rows_html)}
          </tbody>
        </table>
      </div>
    </section>

    <section id="pricing" class="section">
      <h2>Flat Monthly Pricing — Cancel Anytime</h2>
      <div class="pricing">
        <div class="plan">
          <div>
            <h3>Single-Vertical Radar</h3>
            <div class="price">{html.escape(settings.subscription_price)}</div>
            <ul>
              <li>Daily HTML Go/No-Go digest for 1 funding vertical</li>
              <li>Grants.gov + SAM.gov federal opportunity coverage</li>
              <li>Eligibility check, award ceiling &amp; 3-bullet action brief</li>
              <li>Async email support — zero meetings required</li>
            </ul>
          </div>
          <a class="btn btn-outline" href="{html.escape(checkout_url)}">Start Single-Vertical</a>
        </div>

        <div class="plan featured">
          <div>
            <h3>Custom Profile &amp; All-Access</h3>
            <div class="price">$149 <span>/ mo</span></div>
            <ul>
              <li>Custom keyword, NAICS, agency &amp; award-size filter</li>
              <li>Access to all active federal verticals</li>
              <li>Cumulative CSV tracker for your proposal pipeline</li>
              <li>Delivered to up to 5 team inboxes every morning</li>
            </ul>
          </div>
          <a class="btn" href="{html.escape(checkout_custom_url)}">Start Custom Radar ($149/mo)</a>
        </div>
      </div>
    </section>

    <section class="section" style="margin-top:24px;">
      <div style="background:#0f172a;color:#f8fafc;border-radius:14px;padding:24px;display:flex;justify-content:space-between;align-items:center;gap:18px;flex-wrap:wrap;">
        <div style="max-width:680px;">
          <div style="font-size:0.75rem;font-weight:700;text-transform:uppercase;letter-spacing:0.06em;color:#38bdf8;margin-bottom:6px;">Free Companion Browser Extension (Chrome &amp; Firefox)</div>
          <h3 style="margin:0 0 6px;font-size:1.25rem;color:#ffffff;">BidClipper — 1-Click SAM.gov &amp; Grants.gov Bid Tracker</h3>
          <p style="margin:0;color:#cbd5e1;font-size:0.92rem;">Save any solicitation or grant notice into a local Go/No-Go pipeline in 1 click and export CSV/Markdown.</p>
        </div>
        <div style="display:flex;gap:10px;flex-wrap:wrap;">
          <a class="btn" href="https://chromewebstore.google.com/detail/lpccebeblpkpecefpghadfbeonapfgpf" target="_blank" rel="noopener">Add Free to Chrome &rarr;</a>
          <a class="btn" style="background:#1e293b;color:#f8fafc;border:1px solid #334155;" href="https://addons.mozilla.org/en-US/firefox/addon/bidclipper-gov-tracker/" target="_blank" rel="noopener">Add Free to Firefox &rarr;</a>
        </div>
      </div>
    </section>

    <footer>
      {html.escape(settings.sender_name)} · Contact: {html.escape(settings.sender_email)} · Independent private monitoring service — not affiliated with Grants.gov, SAM.gov, or any U.S. government agency. Informational summaries only; verify all solicitation details on official portals.
    </footer>
  </main>
</body>
</html>
"""
    settings.site_dir.mkdir(parents=True, exist_ok=True)
    index_path = settings.site_dir / "index.html"
    index_path.write_text(doc, encoding="utf-8")
    site_url = "https://grant-radar.louis-gilson.workers.dev"
    (settings.site_dir / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\nSitemap: {site_url}/sitemap.xml\n",
        encoding="utf-8",
    )
    (settings.site_dir / "sitemap.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n  <url><loc>{site_url}/</loc></url>\n</urlset>\n',
        encoding="utf-8",
    )
    for seo_asset in ("favicon.ico", "og-image.png"):
        src_asset = settings.project_root / "static_seo" / seo_asset
        if src_asset.is_file():
            shutil.copy2(src_asset, settings.site_dir / seo_asset)
    docs_dir = settings.project_root / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)
    (docs_dir / "index.html").write_text(doc, encoding="utf-8")
    return index_path
