# AI Usage

## Tools and what they were used for

| Tool | Used for |
|---|---|
| **Claude** (Anthropic) | Coding assistant. It wrote the code and tests from my decisions, ran trial crawls, and drafted documentation. When the brief was unclear, I asked it to show me the options with trade-offs, and I chose (see DECISIONS.md) |
| **Gemini** (`gemini-3.5-flash-lite`) | Inside the app: turns the crawler's findings into the weekly action list. Its output is validated before it is shown |

## Cases where the AI was wrong, and how I noticed

1. **The crawl spent half its budget on translations.** Claude's first crawler followed links in page order. The list of crawled pages showed that 28 of 50 were translated copies (`/de/`, `/ja/`, `/pt-BR/`…), and English product pages were never checked. I changed the rule to main-language pages first. Afterwards the crawl reached `/roadmap/` and found 2 real broken links that the first version missed.
2. **A working link was reported as broken.** Applying the brief's rule literally, Claude's first version flagged `/cdn-cgi/l/email-protection`, linked from 5 pages, as broken. That is Cloudflare's email protection: it works for visitors because JavaScript restores the email address, but every crawler gets a 404. I decided to report it as a "likely false positive" instead of counting it.
3. **Wrong test data.** A test fixture was meant to contain a 100-character meta description, but it had 99. The test's own length check failed, which caught it before any result depended on it.
4. **A page counted twice.** In the first crawler, a link that redirects to a page already crawled (e.g. `/old` → `/good`) added that page a second time, which would distort every percentage. It was caught while writing the fake-website tests, and fixed by tracking pages by their final URL.

Inside the app, the number check exists for the same reason: an LLM can mention a figure that is not in the audit, so any action containing an unknown number is dropped, and the report shows what was dropped.

## A part I checked without AI

**The two broken links.** The audit reported `/changelog/2022-09-29-desktop-v0.16.0` and `/roadmap/changelog/2020-05-18-desktop-v0.6.0` as broken. Before trusting this, I opened both in my phone browser without using AI. Both show Obsidian's custom 404 page with the message "You found an unresolved link", so I agree they are genuinely broken. I checked these by hand because a false "broken link" is the easiest way for an audit tool to lose a marketer's trust, as case 2 above showed.

## With one more day

- Status-check every internal link on main-language pages (225 were skipped on obsidian.md).
- Render JavaScript pages with a headless browser, so single-page apps can be audited.
- Re-check the private-network rule on every redirect, not only on the URL entered.
- Save audits over time and show whether each metric improved after the marketer's fixes.
