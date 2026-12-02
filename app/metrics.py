"""The five SEO metrics. Each function takes the crawl result and returns a dict:

    {"name", "score" (0-100), "passed" (bool), "rule", "summary", "details"}

Only pages that returned HTTP 200 with HTML are analysed for page-level metrics.
Every number here is computed from the crawled HTML; nothing comes from the LLM.
"""
import json
import re
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

from bs4 import BeautifulSoup

from app.crawler import CrawlResult

TITLE_MIN, TITLE_MAX = 30, 60
META_MIN, META_MAX = 70, 160

# Crawlers that decide whether the site can APPEAR in AI answers (scored)
AI_SEARCH_BOTS = {
    "Googlebot": "Google Search and AI Overviews",
    "OAI-SearchBot": "ChatGPT search",
    "PerplexityBot": "Perplexity",
}
# Crawlers that only collect training data (reported, not scored: blocking them is a fair business choice)
AI_TRAINING_BOTS = {
    "GPTBot": "OpenAI model training",
    "Google-Extended": "Gemini training and grounding",
}
# Links that fail for a crawler but work for real visitors. Reported, not counted as broken.
LIKELY_FALSE_POSITIVES = {
    "/cdn-cgi/l/email-protection": "Cloudflare email protection: the email address is restored by "
                                   "JavaScript in a visitor's browser, so this works for people but returns 404 to crawlers",
}
GOOD_HOMEPAGE_TYPES = {"Organization", "WebSite", "SoftwareApplication", "Product", "WebApplication"}


def clean(text: str | None) -> str:
    """Collapse whitespace so a title split over lines is measured as it displays."""
    return re.sub(r"\s+", " ", text or "").strip()


def _soup(page):
    return BeautifulSoup(page.html, "html.parser")


def _html_pages(crawl: CrawlResult):
    return [p for p in crawl.pages if p.is_html]


def pct(part: int, whole: int) -> float:
    return round(100 * part / whole, 1) if whole else 0.0


# ---------- 1. Title and meta description (mandatory) ----------

def title_and_meta(crawl: CrawlResult) -> dict:
    rows = []
    for page in _html_pages(crawl):
        soup = _soup(page)
        title_tag = soup.find("title")
        title = clean(title_tag.get_text()) if title_tag else ""
        meta_tag = soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
        meta = clean(meta_tag.get("content")) if meta_tag else ""
        rows.append({
            "url": page.final_url,
            "title": title or None,
            "title_length": len(title),
            "title_ok": TITLE_MIN <= len(title) <= TITLE_MAX,
            "meta_description": meta or None,
            "meta_length": len(meta),
            "meta_ok": META_MIN <= len(meta) <= META_MAX,
        })
    n = len(rows)
    title_pass = sum(r["title_ok"] for r in rows)
    meta_pass = sum(r["meta_ok"] for r in rows)
    return {
        "name": "Title and meta description",
        "score": round((pct(title_pass, n) + pct(meta_pass, n)) / 2, 1),
        "passed": n > 0 and title_pass == n and meta_pass == n,
        "rule": f"Title {TITLE_MIN}-{TITLE_MAX} characters; meta description {META_MIN}-{META_MAX} characters",
        "summary": {
            "pages_checked": n,
            "titles_passing": title_pass,
            "titles_missing": sum(r["title"] is None for r in rows),
            "meta_passing": meta_pass,
            "meta_missing": sum(r["meta_description"] is None for r in rows),
        },
        "details": rows,
    }


# ---------- 2. Broken internal links (mandatory) ----------

def broken_links(crawl: CrawlResult) -> dict:
    broken, unchecked, false_positives = [], [], []
    for url, page in sorted(crawl.link_status.items()):
        sources = sorted(crawl.found_on.get(url, []))
        known = next((why for prefix, why in LIKELY_FALSE_POSITIVES.items()
                      if urlparse(url).path.startswith(prefix)), None)
        if known and page.status is not None and page.status >= 400:
            false_positives.append({"url": url, "status": page.status, "reason": known, "found_on": sources})
        elif page.status is not None and page.status >= 400:
            broken.append({"url": url, "status": page.status, "found_on": sources})
        elif page.status is None:
            unchecked.append({"url": url, "reason": page.error, "found_on": sources})
    return {
        "name": "Broken internal links",
        # Zero broken links is the pass rule; each broken link costs 10 points
        "score": max(0, 100 - 10 * len(broken)),
        "passed": not broken,
        "rule": "Zero internal links returning HTTP 4xx or 5xx",
        "summary": {
            "links_checked": len(crawl.link_status) - len(unchecked),
            "broken": len(broken),
            "could_not_check": len(unchecked),
            "likely_false_positives": len(false_positives),
            "skipped_over_limit": crawl.links_not_checked,
        },
        "details": {"broken": broken, "could_not_check": unchecked, "likely_false_positives": false_positives},
    }


# ---------- 3. Structured data (JSON-LD) ----------

def _jsonld_types(data) -> set[str]:
    """Collect every @type in a JSON-LD block, including inside @graph and lists."""
    types = set()
    if isinstance(data, list):
        for item in data:
            types |= _jsonld_types(item)
    elif isinstance(data, dict):
        t = data.get("@type")
        if isinstance(t, str):
            types.add(t)
        elif isinstance(t, list):
            types |= {x for x in t if isinstance(x, str)}
        if "@graph" in data:
            types |= _jsonld_types(data["@graph"])
    return types


def structured_data(crawl: CrawlResult) -> dict:
    rows = []
    for page in _html_pages(crawl):
        valid, invalid, types = 0, 0, set()
        for script in _soup(page).find_all("script", attrs={"type": re.compile(r"ld\+json", re.I)}):
            try:
                data = json.loads(script.string or "")
                valid += 1
                types |= _jsonld_types(data)
            except json.JSONDecodeError:
                invalid += 1
        rows.append({"url": page.final_url, "valid_blocks": valid, "invalid_blocks": invalid,
                     "types": sorted(types)})
    n = len(rows)
    with_data = sum(r["valid_blocks"] > 0 for r in rows)
    homepage_types = set(rows[0]["types"]) if rows else set()
    homepage_ok = bool(homepage_types & GOOD_HOMEPAGE_TYPES)
    coverage = pct(with_data, n)
    return {
        "name": "Structured data (JSON-LD)",
        # Half for coverage across pages, half for describing the business on the homepage
        "score": round(coverage / 2 + (50 if homepage_ok else 0), 1),
        "passed": coverage >= 80 and homepage_ok,
        "rule": "At least 80% of pages have valid JSON-LD, and the homepage declares one of "
                + ", ".join(sorted(GOOD_HOMEPAGE_TYPES)),
        "summary": {
            "pages_checked": n,
            "pages_with_valid_jsonld": with_data,
            "pages_with_invalid_jsonld": sum(r["invalid_blocks"] > 0 for r in rows),
            "homepage_types": sorted(homepage_types),
        },
        "details": rows,
    }


# ---------- 4. AI crawler access (robots.txt) ----------

def ai_crawler_access(crawl: CrawlResult) -> dict:
    homepage = crawl.pages[0].final_url if crawl.pages else crawl.start_url
    parser = RobotFileParser()
    parser.parse((crawl.robots_txt or "").splitlines())

    def check(bots):
        return [{"bot": bot, "used_for": purpose, "allowed": parser.can_fetch(bot, homepage)}
                for bot, purpose in bots.items()]

    search, training = check(AI_SEARCH_BOTS), check(AI_TRAINING_BOTS)
    allowed = sum(b["allowed"] for b in search)
    if crawl.robots_status == 200:
        robots_note = "robots.txt found"
    elif crawl.robots_status == 404:
        robots_note = "no robots.txt (everything allowed)"
    else:
        robots_note = f"robots.txt could not be read (HTTP {crawl.robots_status}); treated as allowing everything"
    return {
        "name": "AI crawler access",
        "score": pct(allowed, len(search)),
        "passed": allowed == len(search),
        "rule": "robots.txt lets Googlebot, OAI-SearchBot and PerplexityBot fetch the homepage",
        "summary": {"search_bots_allowed": allowed, "search_bots_checked": len(search),
                    "robots_txt": robots_note},
        "details": {"search_bots": search, "training_bots_info_only": training},
    }


# ---------- 5. One H1 per page ----------

def single_h1(crawl: CrawlResult) -> dict:
    rows = []
    for page in _html_pages(crawl):
        h1s = [clean(h.get_text()) for h in _soup(page).find_all("h1")]
        rows.append({"url": page.final_url, "h1_count": len(h1s), "h1_text": h1s[:3],
                     "ok": len(h1s) == 1 and bool(h1s[0])})
    n = len(rows)
    ok = sum(r["ok"] for r in rows)
    return {
        "name": "One H1 per page",
        "score": pct(ok, n),
        "passed": n > 0 and ok == n,
        "rule": "Every page has exactly one non-empty <h1>",
        "summary": {"pages_checked": n, "pages_ok": ok,
                    "pages_without_h1": sum(r["h1_count"] == 0 for r in rows),
                    "pages_with_multiple_h1": sum(r["h1_count"] > 1 for r in rows)},
        "details": rows,
    }


ALL_METRICS = {
    "title_meta": title_and_meta,
    "broken_links": broken_links,
    "structured_data": structured_data,
    "ai_crawler_access": ai_crawler_access,
    "single_h1": single_h1,
}

# Overall score = weighted average of the metric scores (see DECISIONS.md)
WEIGHTS = {"title_meta": 0.2, "broken_links": 0.2, "structured_data": 0.2,
           "ai_crawler_access": 0.2, "single_h1": 0.2}


def run_all(crawl: CrawlResult) -> tuple[dict, float]:
    results = {key: fn(crawl) for key, fn in ALL_METRICS.items()}
    overall = round(sum(results[k]["score"] * w for k, w in WEIGHTS.items()), 1)
    return results, overall
