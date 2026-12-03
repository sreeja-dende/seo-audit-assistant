# AI Usage

## Tools and what they were used for

| Tool | Used for |
|---|---|
| **Claude** (Anthropic) | Coding assistant. It wrote the code and tests from my decisions, ran trial crawls, and drafted documentation. When the brief was unclear, I asked it to show me the options with trade-offs, and I chose (see DECISIONS.md) |
| **Gemini** (`gemini-3.5-flash-lite`) | Inside the app: turns the crawler's findings into the weekly action list. Its output is validated before it is shown |

## Cases where the AI was wrong, and how I noticed

1. **The code crashed on my Windows laptop.** The first time I ran `python -m app.cli https://obsidian.md`, the crawl finished but saving the report failed with `UnicodeEncodeError: 'charmap' codec can't encode characters ... character maps to <undefined>`. The traceback pointed at `out.write_text(...)` in `app/cli.py` and at `cp1252.py`. Windows writes files in its old cp1252 encoding by default, which cannot store the Arabic, Japanese and Chinese page titles that obsidian.md's translated pages have. The AI-written code had only been run on Linux, where UTF-8 is the default, so it never failed there. I added `encoding="utf-8"` to the call (my first edit caused an `IndentationError`, which I then fixed), re-ran the audit, and committed the fix myself.
2. **Gemini's action list was correct but generic.** All four actions passed the app's checks (real metrics, real numbers), but when I compared the list with the report, it said things like "update titles and meta descriptions across your pages". It missed the specific quick wins: 9 help pages copy the title into the meta description, and `/pricing` and `/download` have no H1. It also put site-wide JSON-LD first, though fixing the 2 broken links takes minutes. My review is in RESULTS.md.
3. **The crawl spent half its budget on translations.** Claude's first crawler followed links in page order, and 28 of 50 crawled pages were translated copies (`/de/`, `/ja/`, `/pt-BR/`…). I chose main-language pages first. Afterwards the crawl reached `/roadmap/` and found the 2 real broken links.
4. **A working link was reported as broken.** Applying the brief's rule literally, the first version counted `/cdn-cgi/l/email-protection` as broken. It is Cloudflare's email protection, which works for visitors but returns 404 to crawlers. I chose to report it as a "likely false positive".

Smaller mistakes were caught by tests: a fixture claimed a 100-character meta description but had 99, and a page reached through a redirect was counted twice. In the app, every number in an AI action is checked against the audit, and any action with an unknown number is dropped.

## A part I checked without AI

**The two broken links.** The audit reported `/changelog/2022-09-29-desktop-v0.16.0` and `/roadmap/changelog/2020-05-18-desktop-v0.6.0` as broken. Before trusting this, I opened both in my laptop browser without using AI. Both show Obsidian's custom 404 page with the message "You found an unresolved link", so I agree they are genuinely broken. I checked these by hand because a false "broken link" is the easiest way for an audit tool to lose a marketer's trust, as case 4 above showed.

## With one more day

- Status-check every internal link on main-language pages (225 were skipped on obsidian.md).
- Render JavaScript pages with a headless browser, so single-page apps can be audited.
- Re-check the private-network rule on every redirect, not only on the URL entered.
- Save audits over time and show whether each metric improved after the marketer's fixes.
