# SEO Audit Assistant

Enter a product website URL. The app crawls up to 50 pages of the site, reports five SEO metrics with an overall score, and uses an LLM to turn the findings into a short action list for a marketing team.

**Every metric value and the score are computed by the crawler. The LLM only writes the action list, and its output is checked before it is shown.**

- **Demo video:** [watch on Google Drive](https://drive.google.com/file/d/1T-3DG_FiK70QMpmgNF9ciOOszvAuDfEN/view)
- Site audited for this submission: **obsidian.md**. See [RESULTS.md](RESULTS.md).
- Assumptions and open questions in the brief: [DECISIONS.md](DECISIONS.md)
- How AI was used: [AI_USAGE.md](AI_USAGE.md)

## Setup

Python 3.11+.

```bash
git clone https://github.com/sreeja-dende/seo-audit-assistant.git
cd seo-audit-assistant
python -m venv .venv
.venv\Scripts\activate            # Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env            # Mac/Linux: cp .env.example .env
```

Put a Gemini API key in `.env` (free from aistudio.google.com). Without one, set `LLM_PROVIDER=none`: everything works, and the action list comes from fixed rules instead.

## Run

**Web page**
```bash
python -m uvicorn app.main:app --reload
```
Open http://127.0.0.1:8000, enter a URL, and click **Audit** (10–60 seconds). Interactive API docs are at http://127.0.0.1:8000/docs.

**Command line**
```bash
python -m app.cli https://obsidian.md
```
This prints a summary and saves the full report to `results/<site>.json`.

**Tests** (offline; a fake website is used, so no internet is needed)
```bash
python -m pytest
```

## API

`POST /api/audit` with body `{"url": "https://obsidian.md", "max_pages": 50}`. It returns the full audit as JSON: `overall_score`, `metrics` (each with `score`, `passed`, `rule`, `summary`, `details`) and `action_plan` (`source` is `llm` or `rules`, plus `actions` and any `dropped` AI suggestions).

| Status | When |
|---|---|
| 200 | Audit finished (also saved; `GET /api/audits/{id}` returns it again) |
| 422 `invalid_request` | Missing or wrong fields, `max_pages` not 1–50 |
| 422 `invalid_url` | Not http(s), no domain, username/password in URL, domain does not exist, or it points to a private/local network address |
| 502 `site_unreachable` | The start page could not be loaded as a web page (error status, timeout, not HTML) |
| 404 | `GET /api/audits/{id}` for an unknown id |

## Architecture

```
URL ──► audit.py: validate URL (scheme, domain, DNS, block private IPs)
          │
          ▼
        crawler.py: fetch start page ─► robots.txt ─► breadth-first crawl, main language first
                    (≤50 HTML pages, same domain) ─► status-check other internal links (HEAD, then GET)
          │
          ▼
        metrics.py: 5 metric functions ─► scores 0–100 ─► overall = equal-weight average
          │
          ▼
        actions.py: findings summary ─► Gemini ─► validate every action ─► (fallback: rules)
          │
          ▼
        db.py: save report in SQLite ─► main.py returns JSON  (web page: static/index.html)
```

| File | Responsibility |
|---|---|
| `app/config.py` | All settings from `.env` (limits, timeouts, LLM key) |
| `app/crawler.py` | Async crawler (httpx): same-domain links, robots.txt, redirects, timeouts |
| `app/metrics.py` | The five metrics and the overall score: pure functions over the crawled HTML (BeautifulSoup) |
| `app/actions.py` | LLM prompt, validation of the LLM's answer, rule-based fallback |
| `app/llm.py` | Gemini call (key sent in a header, not the URL) |
| `app/audit.py` | URL validation and the audit pipeline |
| `app/db.py` | SQLite storage of finished audits |
| `app/main.py` | FastAPI routes and error responses |
| `app/cli.py` | Command-line interface |
| `tests/` | 36 tests against a fake website with known answers |

## The five metrics

The pass rules for the two mandatory metrics come from the brief. The other three are the ones I chose.

| Metric | Why it matters to the business | How it is measured | Good / bad |
|---|---|---|---|
| **Title and meta description** (mandatory) | They are the headline and text people see in search results; they decide whether someone clicks | For each page: text of `<title>` and `<meta name="description">`, whitespace collapsed, HTML entities decoded (as a browser displays it), length in characters | Pass: title 30–60, meta 70–160 characters. Score = average of % of titles passing and % of metas passing |
| **Broken internal links** (mandatory) | A broken link is a dead end for a visitor and wastes search engines' crawl time | Every same-domain link found on crawled pages is requested (redirects followed); final status 4xx/5xx = broken, reported with the pages that link to it | Pass: zero broken. Score: −10 per broken link. Timeouts listed as "could not check"; known crawler-only failures listed as "likely false positive" |
| **Structured data (JSON-LD)** | Machine-readable product facts help Google rich results and AI assistants (ChatGPT, Perplexity, AI Overviews) describe the product correctly | Each page's `<script type="application/ld+json">` blocks are parsed; invalid JSON counted; `@type` values collected (including inside `@graph`) | Good: ≥80% of pages have valid JSON-LD **and** the homepage declares Organization, WebSite, Product, SoftwareApplication or WebApplication. Score = coverage/2 + 50 if the homepage qualifies |
| **AI crawler access** | If robots.txt blocks the crawlers of AI answer engines, the product cannot be cited in their answers | robots.txt is parsed and checked for the homepage for Googlebot (Search and AI Overviews), OAI-SearchBot (ChatGPT search) and PerplexityBot. GPTBot and Google-Extended (training only) are reported but not scored | Pass: all three search crawlers allowed. Score = % allowed. No robots.txt = allowed |
| **One H1 per page** | The H1 tells visitors and search engines what a page is about; missing or multiple H1s blur the topic | Count of `<h1>` elements per page, with their text | Pass: every page has exactly one non-empty H1. Score = % of pages passing |

**Overall score** = average of the five metric scores, with equal weight (20% each).

## Known limitations

- Pages are read as raw HTML; content created only by JavaScript is not seen (e.g. single-page apps).
- At most 50 pages and 300 extra link checks per audit. On large sites some links stay unchecked, and the report says how many.
- Subdomains (e.g. `help.obsidian.md`) count as other sites.
- The private-network check runs on the URL the user enters, not on every redirect the crawler follows.
- Python's robots.txt parser does not support `*` and `$` wildcards inside paths.
- Results can depend on where the crawler runs (some sites redirect by country).
