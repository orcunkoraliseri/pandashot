# PandaShot Marketing & Search Implementation Plan

**Last updated:** 2027-01-01. Single source of truth for PandaShot marketing, Google search optimization (SEO), AI search optimization (GEO/AEO for Gemini, Claude, and ChatGPT), GitHub community discovery, and Reddit sharing.

## Core Positioning (Keep Consistent Everywhere)

- **One-line identity:** PandaShot is a free, open-source (GPL-3.0) offline screenshot tool that saves pixel-exact, searchable PDFs with on-device OCR (English, Turkish, French), no account, no uploads, and no network connections.
- **Public platforms today:** **macOS** (13+, Apple Silicon & Intel) and **Windows** (10 2004+ / 11, 64-bit).
- **In progress (do not announce as public yet):**
  - **Chrome add-on** (whole-page searchable PDF capture): v0.1.1 submitted 2026-12-30, currently **Pending review** on the Chrome Web Store.
  - **Android** (10+, zero permissions, zero internet, shared Rust PDF core + Tesseract OCR): built and emulator-verified across Android 10/11/15 on branch `android-milestone`; held back from website and public marketing until the owner's spare-phone check passes.
- **Planned / upcoming:** **iPadOS**, **Linux**, additional languages (**Spanish, Hindi, Chinese**), and optional local **AI summary**.
- **Owner & brand rules:** Always write the owner's name as `Orcun Koral Iseri` (plain letters, all languages). Never claim Mac-only. Keep `https://pandashot.app` free of tracking scripts, cookies, and third-party analytics. Facebook stays on hold until the owner decides.

---

## 1. What We Did So Far (2026-12-27 to 2026-12-31)

- **Brand, website & donations:**
  - Renamed to **PandaShot** with panda icon (`icon.svg`), public GPL-3.0 repository (`https://github.com/orcunkoraliseri/pandashot`), and custom domain (`https://pandashot.app` via Porkbun + GitHub Pages).
  - Built and launched the approved one-screen multilingual homepage (`index.html` in English, Turkish, French) with interactive live search demo, Mac + Windows download switcher, French OCR listed on Mac (`32a0088`), privacy policy (`privacy.html`), and Ko-fi + crypto donation modal.
- **Public downloads live:**
  - GitHub Release `v0.1.0` holds `PandaShot.dmg` (macOS universal), `PandaShot-Setup.exe` (Windows per-user, no admin required), and `PandaShot-Windows-Portable.zip`, all refreshed on 2026-12-29 with the Shot Button slip fix and Chrome Web Store add-on compatibility.
- **Four social channels live & populated (2026-12-27 to 2026-12-30):**
  - **YouTube:** 1 wide video + Shorts 1–4, 7, and 8 live (Short 4 replaced with the updated "For Mac and Windows" copy).
  - **X (`https://x.com/pandashotapp`):** profile art, updated bio ("For Mac and Windows."), and Shorts 1–4, 7, and 8 live.
  - **Instagram (`https://www.instagram.com/pandashotapp/`):** profile picture, bio, and Shorts 1–4, 7, and 8 live.
  - **TikTok (`https://www.tiktok.com/@pandashotapp`):** profile picture, display name (`PandaShot`), bio, and Shorts 1–4, 7, and 8 all public ("Everyone") with "AI-generated content" and "Your brand" labels verified.
- **Chrome Web Store submission (2026-12-30):**
  - Add-on v0.1.1 (`ielfefcfefnjceipiopmmdcjhgajocmp`) submitted (Pending review). Shorts 5 and 6 (whole-page and email capture) are finished with captions and ready to publish once approved.
- **15-week free live demo campaign (EN/FR/TR, 2026-12-30):**
  - Recorded and visually verified 15 real screen recordings of PandaShot (5 everyday topics × English, French, Turkish; folders `9`–`23` in `PandaShot archive/PandaShot video vertical/`) with localized captions for weekly Monday 12:00 PM London posts (2027-01-04 to 2027-04-12).
  - **X:** all 15 Mondays scheduled and verified.
  - **YouTube Shorts:** Weeks 1–9 (Jan 4 – Mar 1) scheduled and verified; Weeks 10–15 (Mar 8 – Apr 12) hit YouTube's 24h daily upload cap on Dec 30 and are ready to schedule starting **2027-01-01**.
  - **Instagram & TikTok:** all 15 Monday-noon Google Calendar reminders added with exact file paths and copy-paste captions (real screen recordings — do **not** enable "AI-generated content" on TikTok).

---

## 2. Current Search & Discovery Audit (2027-01-01)

Live checks on `https://pandashot.app` and `https://github.com/orcunkoraliseri/pandashot` identified the exact gaps holding back Google and AI search visibility:

- **Website (`pandashot.app`):**
  - `/robots.txt`, `/sitemap.xml`, and `/llms.txt` all return **HTTP 404**.
  - `<title>` is only `PandaShot` with no descriptive keywords.
  - Missing `<link rel="canonical">`, Open Graph (`og:*`) / Twitter Card metadata, social preview image (`og-image.png`), and `Schema.org` JSON-LD structured data.
  - The homepage is intentionally minimal and one-screen, leaving very little crawlable explanatory text (no FAQ or comparison pages), and Turkish/French copy is CSS/JS-hidden on a single URL rather than crawlable localized URLs.
- **GitHub (`orcunkoraliseri/pandashot`) — baseline audit before 2027-01-01 fixes (now resolved):**
  - Description previously said `"PandaShot website"` (updated 2027-01-01).
  - Repository `homepage` URL was empty (now `https://pandashot.app`).
  - Repository `topics` list was empty (now 14 topics live).
  - **GitHub Discussions** was disabled (enabled & seeded with 3 starter threads on 2027-01-01).
  - `README.md` was developer/build-oriented (showcase header published on `main` 2027-01-01).
- **Third-party authority:**
  - 0 stars/forks and no listings yet on AlternativeTo, GitHub Awesome lists, Reddit, Hacker News, or package managers.
  - **Why this matters for AI search:** Gemini, Claude, and ChatGPT cross-check official websites against GitHub repositories, software directories, YouTube, and authentic Reddit/community discussions before recommending a tool. All three layers (website, GitHub, community) need to reinforce each other with consistent facts.

---

## 3. What We Will Do From Now On (Phased Implementation Plan)

### Phase 0 — Immediate & Triggered Social / Release Tasks (Ongoing)

1. **Finish YouTube Shorts Weeks 10–15 — Done (2027-01-01):**
   - Scheduled Mar 8 – Apr 12 (`_Fi4Sorb2OY`, `hk1JjA2wy-Q`, `X0r8UaZCH8o`, `PYyiOBCQcO0`, `yi20mozByUc`, `__xBDmUorn0`), verified all 15 Mondays (`Jan 4`–`Apr 12`) live as Scheduled in YouTube Studio, and updated all 6 Google Calendar reminders to `Instagram & TikTok` with their YouTube URLs.
2. **Weekly Mondays (2027-01-04 to 2027-04-12):**
   - Publish each week's live screen demo to Instagram and TikTok from the Google Calendar reminders (X and YouTube post automatically).
3. **When Chrome Web Store approves v0.1.1:**
   - Test one live whole-page save on Mac and one on Windows using the store add-on.
   - Publish Shorts 5 and 6 across YouTube, X, Instagram, and TikTok, and add the Chrome Web Store link to `pandashot.app`, `README.md`, and `llms.txt`.
4. **When Android passes the owner's spare-phone check and merges to `main`:**
   - Publish `PandaShot-Android.apk` on GitHub Releases, add Android to `index.html`, `/llms.txt`, JSON-LD, `README.md`, and social bios, and unlock Android community sharing (`r/androidapps`, `r/fossdroid`, F-Droid / IzzyOnDroid evaluation).

### Phase 1 — Google Search (SEO) & AI Search Optimization (GEO/AEO) on `pandashot.app`

*Status (2027-01-01):* **Complete (2027-01-01)** — website SEO/GEO files published live on `main` (`robots.txt`, `sitemap.xml`, `llms.txt`, `og-image.png`, updated `index.html` and `privacy.html`, plus new `faq.html`, `compare.html`, `tr/index.html`, and `fr/index.html`), **Google Search Console** verified via Porkbun DNS TXT (`sitemap.xml` submitted, 7 pages discovered, all 5 main URLs requested indexing), and **Bing Webmaster Tools** imported from Google Search Console (`sitemap.xml` submitted, processing).

*Branch & design guardrails:* Execute on `main` (or after `android-milestone` merges — never publish unapproved Android claims early). Keep the desktop homepage (`index.html`) clean and fitting one screen; place detailed crawlable copy on linked lightweight subpages.

1. **Crawler & AI Bot Access (`/robots.txt` + `/sitemap.xml`):**
   - Add `/robots.txt` explicitly allowing search and live-retrieval crawlers: `Googlebot`, `Googlebot-Image`, `Bingbot`, `OAI-SearchBot`, `ChatGPT-User`, `Claude-SearchBot`, `Claude-User`, `PerplexityBot`, `Applebot`, and `DuckDuckBot`, plus `Sitemap: https://pandashot.app/sitemap.xml`.
   - Include AI training bots (`Google-Extended`, `GPTBot`, `ClaudeBot`) according to the owner's choice below (**recommended: Allow**, so future Gemini, ChatGPT, and Claude models learn PandaShot natively).
   - Add `/sitemap.xml` listing `/`, `/faq.html`, `/compare.html`, `/privacy.html`, `/tr/`, `/fr/`, and `/llms.txt` with `lastmod` dates.
2. **AI-Readable Product Guide (`/llms.txt`):**
   - Create `https://pandashot.app/llms.txt` in clean, fluff-free Markdown for Gemini, Claude, ChatGPT, and Perplexity retrieval:
     - One-sentence definition, GPL-3.0 license, and zero-network privacy guarantee.
     - Supported platforms & exact current availability, download URLs, and GitHub link.
     - Honest, clear explanation of macOS Gatekeeper / Windows SmartScreen unsigned warnings so AI answers accurately rather than warning users away.
     - Concise Q&A pairs matching real prompts users type into AI search (e.g., offline screenshot to searchable PDF on Mac/Windows, open-source alternative to Snagit/CleanShot X, offline Turkish/French/English screenshot OCR).
3. **Homepage `<head>` Metadata, Social Cards & Structured Data (`index.html` + `og-image.png`):**
   - Upgrade `<title>` (e.g., `PandaShot — Free Searchable PDF Screenshot Tool for Mac & Windows`) and `<meta name="description">`.
   - Add `<link rel="canonical" href="https://pandashot.app/">`, Open Graph (`og:*`) and Twitter Card (`twitter:*`) tags, and a crisp static `og-image.png` (1200×630) so links shared on Reddit, X, GitHub, and chat apps preview cleanly.
   - Embed `Schema.org` JSON-LD (`WebSite` + `SoftwareApplication` / `SoftwareSourceCode` with `operatingSystem`, `applicationCategory`, `offers` = free, `license` = GPL-3.0, `codeRepository`, `downloadUrl`, `featureList`, `author` = `Orcun Koral Iseri`, and `sameAs` links to GitHub, YouTube, X, Instagram, TikTok, Ko-fi).
   - Add subtle footer links to `FAQ` and `Compare` without breaking the desktop one-screen fit.
4. **Crawlable Answer & Multilingual Pages:**
   - **`/faq.html`:** Direct 2–3 sentence factual answers to high-intent questions (searchable PDF screenshots, offline privacy verification, EN/TR/FR OCR, safely opening unsigned Mac/Windows builds, Chrome whole-page capture, output formats), paired with matching `FAQPage` JSON-LD.
   - **`/compare.html`:** Fair, factual comparison table (PandaShot vs. macOS Screenshot, Windows Snipping Tool, paid tools like CleanShot X / Snagit, and cloud OCR tools). Clean comparison tables are heavily cited by ChatGPT, Claude, and Gemini.
   - **`/tr/index.html` and `/fr/index.html`:** Lightweight static Turkish and French entry pages with proper `<html lang="tr">` / `<html lang="fr">`, localized titles, meta descriptions, and key Q&A, plus bidirectional `<link rel="alternate" hreflang="en|tr|fr|x-default">` tags so Turkish and French Google and AI searches index PandaShot directly.
5. **Search Engine Webmaster Registration — Done (2027-01-01, Free, Zero Website Tracking):**
   - **Google Search Console:** Verified `pandashot.app` via Porkbun DNS TXT record (`google-site-verification=drVZMQCZE-rDby5hQnPIN_J7FaC8Gt2htLDbBJq3t38`, verified live via `dig`), submitted `https://pandashot.app/sitemap.xml` (Success, 7 discovered pages), and requested indexing for `/`, `/faq.html`, `/compare.html`, `/tr/`, and `/fr/` (5/5 added to priority crawl queue).
   - **Bing Webmaster Tools:** Imported `https://pandashot.app/` from Google Search Console and submitted `https://pandashot.app/sitemap.xml` (Status: `Processing`, 0 errors/warnings).
   - Verify clean public crawlability for **Claude Search** (`Claude-SearchBot` / Brave index).

### Phase 2 — GitHub Optimization, Shareable Community Sections & Directories

*Status (2027-01-01):* **Repo files, live GitHub setup, AlternativeTo, LibHunt, SaaSHub & 2 Awesome-list PRs done (2027-01-01)** — upgraded `README.md` showcase and `.github/ISSUE_TEMPLATE/` published on `main`; live GitHub About description, homepage (`https://pandashot.app`), 14 topics, and Discussions (with 3 starter posts, #1 pinned: Announcements, Show and tell, Q&A) verified live via the GitHub API and web pages. **LibHunt** is live immediately (`https://www.libhunt.com/r/pandashot`, auto-approved; 12 extra topics pending review). **AlternativeTo** submitted in the free normal queue with zero missing items (icon, screenshot, short + full description, 3 languages, 4 socials, 6 linked alternatives). **SaaSHub** submitted free (`https://www.saashub.com/pandashot`, pending approval; 6 competitors + 8 categories). **Awesome-list PRs opened:** `jaywcjlove/awesome-mac#7232` (122K stars, 5 languages synced) and `serhii-londar/open-source-mac-os-apps#3456` (52.7K stars, `applications.json`). **OpenAlternative** and `0PandaDEV/awesome-windows` deferred until repo meets 50+ stars (250+ for OpenAlternative if < 6 months old). Copy-paste directory & Reddit drafts saved locally in gitignored `PandaShot archive/marketing-drafts.md`. Remaining: Reddit karma warmup (Wave 1 paused after new-account filters), later package managers/Show HN/Product Hunt, and monthly AI checks.

1. **Fix Repository Metadata — Done (2027-01-01):**
   - Description: `"Free, open-source offline screenshot tool that saves exact, searchable PDFs (OCR) for Mac and Windows"` (add Android once public).
   - Homepage URL: `https://pandashot.app`.
   - Topics: `screenshot`, `pdf`, `ocr`, `searchable-pdf`, `tesseract`, `offline`, `privacy`, `open-source`, `macos`, `windows`, `tauri`, `rust`, `chrome-extension`, `screenshot-tool` (add `android` once public).
2. **Upgrade `README.md` for Humans & AI Assistants — Done (2027-01-01):**
   - Add a clear top showcase section (short tagline, visual demo GIF/screenshot showing Shot → Cmd+F search inside the PDF, direct download links to `pandashot.app` and Releases, feature bullets, quick FAQ, and links to Discussions & socials), keeping all build, install, and testing notes neatly below.
3. **Enable & Seed GitHub Discussions — Done (2027-01-01):**
   - Turn on **GitHub Discussions** with four categories:
     - **Announcements:** Clean release and milestone links easy to share anywhere.
     - **Show & Tell / Use Cases:** Seed 2–3 starter workflows (receipts/expenses, study notes, invoices/records) so visitors can share their own.
     - **Q&A / Help:** Searchable troubleshooting (Gatekeeper/SmartScreen, shortcuts, OCR languages) indexed by Google and AI crawlers.
     - **Ideas:** Requests for new languages, Linux, iPad, and AI summary feedback.
   - Add `.github/ISSUE_TEMPLATE/` (`bug_report.md`, `feature_request.md`) and a pinned Welcome Discussion.
4. **Release Notes, Curated Lists & Software Directories:**
   - Write clear, human-readable GitHub Release notes (features, checksums, `pandashot.app` link) on every release.
   - Create factual, consistent profiles on **AlternativeTo** (submitted 2027-01-01, free normal queue — awaiting review, `https://alternativeto.net/software/pandashot/`), **LibHunt** (live & auto-approved 2027-01-01, `https://www.libhunt.com/r/pandashot`), **SaaSHub** (submitted free 2027-01-01 — pending approval, `https://www.saashub.com/pandashot`), **OpenAlternative** (deferred until GitHub stars reach 50+ / 250+ if < 6 months old), and later launch on **Hacker News (`Show HN`)** and **Product Hunt**.
   - Submit respectful PRs to matching GitHub **Awesome lists** — **Opened 2027-01-01:** `https://github.com/jaywcjlove/awesome-mac/pull/7232` (all 5 READMEs) and `https://github.com/serhii-londar/open-source-mac-os-apps/pull/3456` (`applications.json`). Deferred `0PandaDEV/awesome-windows` (requires 50+ stars); skipped `awesome-tauri` (no end-user Apps section).
   - Evaluate **Homebrew Cask** (macOS) and **Winget / Scoop** (Windows) once release cadence settles — package registries are strong signals for LLM recommendations.
5. **GitHub Comment Etiquette (Zero-Spam Rule):**
   - Only comment in open, directly relevant GitHub Discussions or Issues when someone asks for an offline searchable-PDF screenshot tool. Always disclose authorship clearly, be genuinely helpful first, and never drop unsolicited links on unrelated repos.

### Phase 3 — Reddit Posts & Helpful Comment Playbook

1. **Zero-Spam & Authenticity Rules (Protect Account & Domain):**
   - Check every subreddit's self-promotion rules, allowed days, and required flair before posting.
   - Always disclose openly ("I built PandaShot, a free GPL-3.0 open-source tool...") and mention the unsigned Mac/Windows warning upfront — honesty builds immediate trust.
   - Space launch posts out (1–2 per week, written specifically for each community). Never cross-post spam in one day, and never use multiple accounts or vote manipulation.
   - Answer every comment promptly — active Q&A threads rank high in Google and are cited frequently by Gemini, Claude, and ChatGPT.
2. **Phased Subreddit Rollout (Owner Reviews Drafts & Posts Directly):**
   - **Wave 1 (Mac + Windows ready, right after Phase 1 & 2 polish):** `r/opensource` (**blocked until ~2027-10**: AutoModerator requires 1-year-old account; `u/No_Friend8992` is 3 months old with 1 karma on 2027-01-01), `r/coolgithubprojects` (post `1yyz2ui` caught by Reddit's site-wide filters on 2027-01-01 due to 1 karma + 2 link posts 12 min apart — **pause new Reddit posts**, politely ask `r/coolgithubprojects` mods to approve or warm up account with normal helpful comments first), `r/DigitalEscapeTools` (saved for later once account has karma; uses `Stop AI` app + requires flair), `r/macapps`, `r/windowsapps`, `r/software`, `r/SideProject` / `r/indieapps`, and `r/privacy` (where account-age/karma rules allow).
   - **Wave 2 (Turkish, French & use-case communities):** Turkish tech communities (e.g., Technopat Sosyal), French open-source communities (e.g., LinuxFr.org), and helpful answers in student, research, and productivity threads when directly relevant.
   - **Wave 3 (Post-release triggers):** `r/androidapps` and `r/fossdroid` once Android ships; `r/chrome` / `r/chrome_extensions` once Chrome Web Store approves v0.1.1.
3. **Ongoing Helpful Reddit Comment Routine (15 min/week):**
   - Weekly search for recent threads asking for searchable PDF screenshots or offline screenshot OCR (`site:reddit.com` in EN, TR, and FR).
   - Leave concise, helpful replies (mentioning built-in OS tips when relevant, plus a transparent mention of PandaShot when it genuinely solves the question). Write each reply naturally for that thread — never copy-paste spam.

### Phase 4 — Privacy-First Measurement & Monthly AI Visibility Check

- **Zero website tracking:** Never add Google Analytics, cookies, or tracking pixels to `pandashot.app`.
- **Monthly 15-minute scorecard:**
  - Test a fixed set of 8–10 real prompts across **Gemini**, **Claude**, **ChatGPT**, and **Google Search** (EN, TR, FR, plus `"What is PandaShot?"`) and record whether PandaShot is mentioned, accurately described, and linked.
  - Review external free metrics only: Google Search Console (clicks, impressions, queries), Bing Webmaster Tools, GitHub Insights (traffic, stars, release download counts), social video views, and Ko-fi support.

---

## 4. Known Obstacles, Income & Open Decisions

- **Largest conversion obstacle — unsigned app warnings:** macOS Gatekeeper and Windows SmartScreen warn new users because the apps are unsigned. On 2026-12-29 the owner decided to wait on the paid Apple Developer Program (~99 USD/year) until the iPad app starts. Mitigate meanwhile with transparent install steps, `/faq.html`, `/llms.txt`, and public open-source code.
- **Income:** Stay free with voluntary donations (Ko-fi + crypto already live) and review download and community traction after 2–3 months before considering paid support or store distribution (never add paywalls that weaken the "free" promise).
- **Owner decisions (updated 2027-01-01):**
  1. **AI training bots in `robots.txt`:** **Decided (2027-01-01)** — allow both AI search bots and AI training bots (`Google-Extended`, `GPTBot`, `ClaudeBot`) so future models know PandaShot natively.
  2. **Timing for Phase 1 & Phase 2:** **Decided (2027-01-01)** — publish Phase 1 (website SEO/GEO on `main`) and Phase 2 (GitHub README/templates) for Mac and Windows now, and do Android real-phone testing later.
  3. **Facebook:** Still on hold (current default) unless you decide otherwise.
