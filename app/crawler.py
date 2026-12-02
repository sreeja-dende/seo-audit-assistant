"""Crawl one website: fetch up to MAX_PAGES internal HTML pages, then
status-check every other internal link found on them.

Rules (see DECISIONS.md):
- "Internal" = same host as the start page, ignoring a leading "www.".
- Pages blocked by the site's robots.txt for our crawler are not fetched.
- Redirects are followed; a link is judged by its final status code.
- A link that times out or cannot connect is "unchecked", not "broken".
"""
import asyncio
import re
import time
from dataclasses import dataclass, field
from urllib.parse import urldefrag, urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

from app.config import settings

SKIP_SCHEMES = ("mailto:", "tel:", "javascript:", "data:", "sms:")
# A first path segment like /de/, /ja/ or /pt-BR/ usually means a translated copy of the site
LANGUAGE_FOLDER = re.compile(r"^[a-z]{2}(-[a-zA-Z]{2,4})?$")


@dataclass
class Page:
    url: str                # URL we requested
    final_url: str          # URL after redirects
    status: int | None      # HTTP status, None if the request failed
    content_type: str = ""
    html: str = ""
    error: str | None = None
    elapsed_ms: int = 0

    @property
    def is_html(self) -> bool:
        return self.status == 200 and "html" in self.content_type


@dataclass
class CrawlResult:
    start_url: str
    site_host: str
    pages: list[Page] = field(default_factory=list)              # fetched + analysed pages
    link_status: dict[str, Page] = field(default_factory=dict)  # every checked internal URL
    found_on: dict[str, set[str]] = field(default_factory=dict) # link -> pages linking to it
    robots_txt: str | None = None
    robots_status: int | None = None
    blocked_by_robots: list[str] = field(default_factory=list)
    translated_pages: int = 0                                    # analysed pages in a language folder
    links_not_checked: int = 0                                   # skipped because of MAX_LINK_CHECKS


def bare_host(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def normalise(url: str) -> str:
    """Drop the #fragment; give an empty path a '/' so /about and /about# are one URL."""
    url, _ = urldefrag(url)
    parts = urlparse(url)
    if not parts.path:
        url = parts._replace(path="/").geturl()
    return url


def language_folder(url: str) -> str | None:
    """'https://x.com/de/pricing' -> 'de'; None for main-language URLs."""
    first = urlparse(url).path.strip("/").split("/")[0]
    return first if LANGUAGE_FOLDER.match(first) else None


def extract_links(page_url: str, html: str) -> list[str]:
    soup = BeautifulSoup(html, "html.parser")
    base = soup.find("base", href=True)
    base_url = urljoin(page_url, base["href"]) if base else page_url
    links = []
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if not href or href.startswith("#") or href.lower().startswith(SKIP_SCHEMES):
            continue
        absolute = normalise(urljoin(base_url, href))
        if urlparse(absolute).scheme in ("http", "https"):
            links.append(absolute)
    return links


async def fetch(client: httpx.AsyncClient, url: str, method: str = "GET") -> Page:
    started = time.perf_counter()
    try:
        r = await client.request(method, url)
        # Some servers reject HEAD; retry those with GET before judging the link
        if method == "HEAD" and r.status_code in (403, 405, 501):
            r = await client.get(url)
        ctype = r.headers.get("content-type", "").lower()
        html = r.text if (method == "GET" and "html" in ctype) else ""
        return Page(url=url, final_url=str(r.url), status=r.status_code, content_type=ctype,
                    html=html, elapsed_ms=int((time.perf_counter() - started) * 1000))
    except httpx.TimeoutException:
        return Page(url=url, final_url=url, status=None, error="timeout")
    except httpx.HTTPError as e:
        return Page(url=url, final_url=url, status=None, error=f"connection error: {type(e).__name__}")


async def crawl(start_url: str, max_pages: int | None = None,
                transport: httpx.AsyncBaseTransport | None = None) -> CrawlResult:
    """Breadth-first crawl from start_url. `transport` lets tests plug in a fake website."""
    max_pages = max_pages or settings.MAX_PAGES
    limits = asyncio.Semaphore(settings.CONCURRENCY)
    async with httpx.AsyncClient(
        follow_redirects=True, timeout=settings.REQUEST_TIMEOUT, transport=transport,
        headers={"User-Agent": settings.USER_AGENT},
    ) as client:

        async def limited(url, method="GET"):
            async with limits:
                return await fetch(client, url, method)

        # 1. Start page decides the site host (e.g. a redirect from www.x.com to x.com)
        first = await limited(normalise(start_url))
        result = CrawlResult(start_url=start_url, site_host=bare_host(first.final_url))
        if not first.is_html:
            result.pages.append(first)
            return result

        # 2. robots.txt
        root = f"{urlparse(first.final_url).scheme}://{urlparse(first.final_url).netloc}"
        robots = RobotFileParser()
        try:
            robots_resp = await client.get(root + "/robots.txt")
            result.robots_status = robots_resp.status_code
            if robots_resp.status_code == 200:
                result.robots_txt = robots_resp.text
        except httpx.HTTPError:
            result.robots_status = None
        # No robots.txt (or unreadable) -> treat everything as allowed
        robots.parse((result.robots_txt or "").splitlines())

        def is_internal(url: str) -> bool:
            return bare_host(url) == result.site_host

        # 3. Breadth-first crawl of HTML pages.
        # Two queues: pages in the start page's language are crawled first; translated
        # copies (/de/, /ja/ ...) only use whatever page budget is left (see DECISIONS.md).
        seen = {normalise(start_url), normalise(first.final_url)}
        main_language = language_folder(first.final_url)
        main_queue: list[str] = []
        other_queue: list[str] = []

        def take_links(page: Page):
            for link in extract_links(page.final_url, page.html):
                if not is_internal(link):
                    continue
                result.found_on.setdefault(link, set()).add(page.final_url)
                if link not in seen:
                    seen.add(link)
                    same_language = language_folder(link) == main_language
                    (main_queue if same_language else other_queue).append(link)

        analysed = {normalise(first.final_url)}
        result.pages.append(first)
        result.link_status[normalise(start_url)] = first
        take_links(first)

        def next_url() -> str:
            return main_queue.pop(0) if main_queue else other_queue.pop(0)

        while (main_queue or other_queue) and len(result.pages) < max_pages:
            batch = []
            while (main_queue or other_queue) and len(result.pages) + len(batch) < max_pages:
                url = next_url()
                if not robots.can_fetch(settings.USER_AGENT, url):
                    result.blocked_by_robots.append(url)
                    continue
                batch.append(url)
            for page in await asyncio.gather(*(limited(u) for u in batch)):
                result.link_status[page.url] = page
                final = normalise(page.final_url)
                # A redirect can land on a page we already analysed: count it once
                if page.is_html and is_internal(final) and final not in analysed:
                    analysed.add(final)
                    result.pages.append(page)
                    if language_folder(final) != main_language:
                        result.translated_pages += 1
                    take_links(page)

        # 4. Status-check internal links we found but did not crawl
        unchecked = [u for u in result.found_on if u not in result.link_status
                     and u not in result.blocked_by_robots]
        to_check = unchecked[: settings.MAX_LINK_CHECKS]
        result.links_not_checked = len(unchecked) - len(to_check)
        for page in await asyncio.gather(*(limited(u, "HEAD") for u in to_check)):
            result.link_status[page.url] = page

    return result
