# Grant Radar Bot

Automated federal grant & contract alert scanner with **Gemini Go/No-Go scoring** and **email-ready subscriber briefs** — built for an email/chat-only alert service (zero phone calls).

## What It Does

1. **Polls Live Federal Funding APIs**
   - **Grants.gov Search2 API** (free, no API key required) plus detail enrichment for award ceilings, eligibility, and synopses.
   - **SAM.gov Opportunities API** (optional — automatically enabled if you add a free `SAM_API_KEY` to `.env`).
2. **Deduplicates Automatically (`work/state.json`)**
   - Tracks every `opportunity_id` already alerted per niche so daily runs only report brand-new opportunities.
3. **Scores Every Opportunity with Gemini**
   - Uses the current `google-genai` **Interactions API** (`gemini-3.5-flash-lite` by default, with automatic failover to `gemini-4-hydrogen` and `gemini-4-argon`, plus an offline heuristic fallback if no key is present).
   - Produces a **1–10 Fit Score**, **GO / MAYBE / NO-GO** rating, deadline, estimated award range, eligibility summary, and a **3-bullet action brief**.
4. **Generates Ready-to-Send Outputs (`output/<niche>/`)**
   - `daily_brief_<date>.md` — Markdown subscriber digest.
   - `daily_brief_<date>.html` — Styled, responsive HTML email ready to send to paying \$50–\$150/mo subscribers.
   - `sample_pitch_<date>.eml` — Unsent email draft (`X-Unsent: 1`) offering 2 free matched opportunities to prospective businesses over email (double-click to open directly in Outlook/Thunderbird as an editable draft).
   - `opportunities.csv` — Cumulative opportunity tracker spreadsheet.

## Quick Start (Windows)

1. **API Key (Automatic)**: Leave `GEMINI_API_KEY=` blank in `.env` — the bot automatically inherits your key from `..\clipping-bot\.env` if present (or paste your own key into `.env`).
2. **Double-click `run.bat`** to scan all enabled niches in `niches.json` and generate today's briefs, pitch drafts, and CSV trackers.

## Command-Line Usage

```powershell
# Scan all enabled niches
uv run --python 3.12 grant-radar

# Scan a single niche and score up to 5 new opportunities
uv run --python 3.12 grant-radar --niche cybersecurity_it --max-score 5

# Re-preview already-seen opportunities without updating state
uv run --python 3.12 grant-radar --niche cybersecurity_it --include-seen --no-save-state

# Run with the offline heuristic scorer (no API calls)
uv run --python 3.12 grant-radar --niche cybersecurity_it --offline
```

## Customizing Niches (`niches.json`)

Edit `niches.json` to add or edit buyer profiles:
- `enabled`: `true` or `false`
- `buyer_profile`: Plain-English description of who is subscribing
- `keywords`: Search terms polled on Grants.gov (and SAM.gov if configured)
- `min_award` / `max_award`: Optional dollar bounds
- `agencies`: Optional list of agency names/codes to filter by (leave `[]` for all federal agencies)
- `max_results_to_score`: Maximum new opportunities scored per daily run

## Optional Configuration (`.env`)

- `GEMINI_API_KEY` — Leave blank to auto-inherit from `..\clipping-bot\.env`.
- `GEMINI_MODEL` — Defaults to `gemini-3.5-flash-lite` (auto-fails over to `gemini-4-hydrogen` → `gemini-4-argon`).
- `SAM_API_KEY` — Optional free public key from [sam.gov](https://sam.gov) to include federal contract solicitations alongside Grants.gov.
- `SENDER_NAME`, `SENDER_EMAIL`, `SUBSCRIPTION_PRICE` — Branding used in generated HTML briefs and `.eml` drafts.
