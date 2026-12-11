# Track 2: Grant & Contract Radar — \$0 B2B Recurring Launch Kit

Everything needed to run `grant-radar-bot` as a **\$99–\$149/mo** faceless, email-only B2B subscription at **\$0/mo fixed cost**.

## 1. Unlock Federal Contracts for \$0 (Highest-Paying Buyers)
Grants are great for nonprofits, but **small IT, cybersecurity, and engineering firms pay \$99–\$149/mo much faster for federal contracts**:
1. Create a free account at [sam.gov](https://sam.gov) → Account Details → Request a Public API Key (**\$0**).
2. Paste it into `.env` as `SAM_API_KEY=...`. The bot automatically starts pulling live SAM.gov solicitations alongside Grants.gov.

## 2. \$0 Checkout + \$0 Storefront
1. Create two recurring Payment Links in **Stripe** (or **Whop**) — **\$0 upfront, \$0/mo**:
   - **Single-Vertical Radar:** \$99/mo
   - **Custom Profile & All-Access:** \$149/mo
2. Paste your checkout link into `.env` as `CHECKOUT_URL=https://...`.
3. Run `uv run grant-radar --build-site-only` (or any normal daily scan) to regenerate `site/index.html` with live redacted matches from your CSVs.
4. Host `site/index.html` on **GitHub Pages** or **Cloudflare Pages** for **\$0/mo**.

## 3. \$0 Automated Daily Subscriber Delivery
1. Sign up for a free SMTP account (**Brevo** = 300 emails/day free, **Resend** = 3,000 emails/month free, or a **Gmail App Password**).
2. Fill in `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS` in `.env`.
3. Copy `subscribers.example.json` to `subscribers.json` and add each paying customer with `"active": true` and their niche IDs (`"cybersecurity_it"`, `"clean_energy_env"`, `"nonprofit_education"`, or `"all"`).
4. Run daily scans with `--send`:
   ```powershell
   uv run --python 3.12 grant-radar --send
   ```

## 4. Email-Only Customer Acquisition (No Calls, In the Shadows)
Every daily run already writes ready-to-send `sample_pitch_<date>.eml` files inside `output/<niche>/` containing **2 real, live federal funding matches** from that morning.
- **Who to email (10–15/day):**
  - Small cybersecurity / managed IT MSPs (`cybersecurity_it`)
  - Environmental engineering & solar/clean-tech consultancies (`clean_energy_env`)
  - Independent grant writers & mid-sized nonprofits (`nonprofit_education`)
- **Why it converts without phone calls:** You aren't pitching a vague service—you're handing them 2 real, open \$100k–\$2M federal opportunities in the first email and offering a 3-day free custom trial by reply.
- **Target math:** 85–100 subscribers @ \$99–\$149/mo = **\$10,000+/mo recurring**.
