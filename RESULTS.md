# Results: obsidian.md

## Website and why I chose it

**https://obsidian.md**, the website of the Obsidian note-taking app.

I chose Obsidian because it's a real product website with a relatively clean structure, making it suitable for testing SEO crawling and identifying practical issues like missing metadata, structured data, and heading problems.

The audit was run on 2 December 2026 from India with `python -m app.cli https://obsidian.md`. The full JSON report is in [results/obsidian.md.json](results/obsidian.md.json).

## Report

**Overall SEO score: 56.6 / 100.** 50 pages crawled (14 of them translated copies such as `/de/` and `/ja/`), 354 internal links checked.

| Metric | Score | Result | Key numbers |
|---|---|---|---|
| Title and meta description | 34.0 | ❌ Fail | 19 of 50 titles and 15 of 50 meta descriptions within the length rules |
| Broken internal links | 80 | ❌ Fail | 2 broken (404), 1 likely false positive, 225 links over the check limit |
| Structured data (JSON-LD) | 1.0 | ❌ Fail | 1 of 50 pages has JSON-LD (`/download`); the homepage has none |
| AI crawler access | 100 | ✅ Pass | Googlebot, OAI-SearchBot and PerplexityBot all allowed (GPTBot and Google-Extended allowed too) |
| One H1 per page | 68.0 | ❌ Fail | 34 of 50 pages pass; 16 have no H1 |

### Details worth a marketer's attention

**Broken links.** Both are on `/roadmap/`, and I confirmed both by hand. They show Obsidian's 404 page, "You found an unresolved link".

| Broken link | Status | Found on |
|---|---|---|
| `/changelog/2022-09-29-desktop-v0.16.0` | 404 | `/roadmap/` |
| `/roadmap/changelog/2020-05-18-desktop-v0.6.0` | 404 | `/roadmap/` (the HTML has `href="changelog/…"` without the leading `/`, so it resolves under `/roadmap/`) |

`/cdn-cgi/l/email-protection` (linked from 7 pages) also returns 404, but it is Cloudflare's email protection, which works for real visitors. It is reported as a likely false positive and does not lower the score.

**Titles.** The main product pages have very short, brand-only titles: `/sync` "Obsidian Sync" (13 characters), `/cli` 12, `/pricing` 18, `/download` 19, `/publish` 16. These are the pages people search for, and the titles waste space that could describe what the product does.

**Meta descriptions.** On 9 help pages (e.g. `/help/refunds`, `/help/credit`), the meta description is just a copy of the title. On the homepage it is 52 characters, too short to sell the product in search results.

**Missing H1.** `/download` and `/pricing`, the two pages where people decide to install or pay, have no H1. So do the `/buy/…` pages and the `/help/…` pages that were crawled.

**Structured data.** Only `/download` declares `SoftwareApplication`. The homepage declares nothing, so search engines and AI assistants get no machine-readable description of the product or the company.

## AI action list (Gemini, from the crawler's findings)

All four actions passed the app's checks: they name a real metric and use only numbers from the audit.

1. **Structured data** (effort: high): Add valid JSON-LD structured data to your pages, including an appropriate type on the homepage. *Only 1 out of 50 checked pages currently has valid JSON-LD, giving this metric a score of 1.0.*
2. **Title and meta** (effort: medium): Update titles and meta descriptions so they meet the length rules across your checked pages. *Only 19 titles and 15 meta descriptions pass the requirements out of 50 pages checked.*
3. **One H1** (effort: low): Add a single non-empty H1 heading to the 16 pages that are missing one. *Only 34 out of 50 pages currently have the correct number of H1 headings.*
4. **Broken links** (effort: low): Fix or remove the 2 broken internal links returning a 404 status found on your roadmap page. *Resolving these broken links improves user experience and crawl efficiency out of 354 links checked.*

**My review of this list.** The facts are correct, but actions 1–3 are generic: they could apply to almost any site. They miss the specific, quick wins in the details above, such as the 9 help pages whose meta description copies the title, the 13–19 character titles on the main product pages, and the missing H1 on `/download` and `/pricing`. The order is also debatable. I would put the two broken links first (a few minutes to fix), then the titles and H1s on `/pricing`, `/download` and `/sync`, and leave site-wide JSON-LD last because it needs a developer. Part of the cause is my prompt: it sends summary counts and only five failing example pages per metric, so the help-page pattern never reached the LLM. But `/download`, `/pricing` and `/sync` were in its examples, and it still did not name them. A better prompt would ask for page-specific actions. See AI_USAGE.md.
