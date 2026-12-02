# Decisions

## Assumptions

| Area | What I assumed | Why |
|---|---|---|
| How much to crawl | Up to **50 HTML pages** on the same domain, breadth-first from the homepage | Covers a product site's main pages in under a minute without overloading the server |
| Translated pages | **Main-language pages first**; translated copies (`/de/`, `/ja/`, `/pt-BR/`…) only use leftover budget | My first crawl of obsidian.md spent 28 of 50 pages on translations, and English product pages were never checked |
| What "internal" means | Same host; `www.` and no-`www.` are the same site; **subdomains (help.obsidian.md) are separate sites** | Docs on a subdomain are a different site with their own SEO, and would use up the page budget |
| Politeness | The crawler **obeys robots.txt** for its own visits and checks 5 URLs at a time | Real crawlers do this; skipped pages are counted in the report |
| Title / meta length | Characters **as a browser displays them**: spaces collapsed, `&amp;` counted as one character. Missing = fail | That is what a searcher sees in the results page |
| Broken link | Final status **4xx/5xx after following redirects**. **Timeouts are listed separately** as "could not check" | The brief says 4xx/5xx. A timeout may be a slow server, not a broken page |
| Cloudflare email links | `/cdn-cgi/l/email-protection` is reported as a **likely false positive**, not broken | It works for visitors (JavaScript restores the email) but returns 404 to any crawler |
| Broken-link score | **−10 points per broken link** (floor 0) | Even 1 or 2 broken links show clearly; a %-of-links score would hide them |
| Overall score | **Equal weight, 20% per metric** | The brief gives no formula; equal weights are the easiest for a marketer to understand |
| AI crawlers | Scored: Googlebot, OAI-SearchBot, PerplexityBot (they decide whether the site **appears** in AI answers). Shown but **not scored**: GPTBot, Google-Extended (training only) | Blocking AI training is a fair business choice and should not lower an SEO score |
| LLM numbers | Every number in an AI action must exist in the audit, or the action is dropped | The brief says values must come from the crawler, never the LLM |

## Unclear or missing in the brief, and how I resolved it

- **No page limit, no definition of "internal", no rule for redirects or timeouts:** resolved as in the table.
- **"Top 5 SEO metrics", but the mandatory ones are per page:** each metric's score is the share of pages that pass, so page results become one site-level number.
- **No formula for the overall score, and "lengths" has no unit:** equal weights; characters as displayed.
- **Translated copies and location-dependent sites are not mentioned:** main language first; some sites redirect by country (razorpay.com sent my crawler to its USA site), so RESULTS.md says where the audit ran.

## Three choices I would most want to revisit

1. **The 300-link check limit.** On obsidian.md, 225 internal links were never status-checked, so there may be more broken links than reported. Next time I would check every link on main-language pages first.
2. **Equal weights and −10 per broken link.** Both are reasonable guesses, not tested against real search performance. A marketer might weigh titles and broken links more.
3. **Ignoring JavaScript-rendered content.** A single-page app (like my own SolveX project) shows the crawler an empty page. Rendering pages with a headless browser would fix this, but is slower.
