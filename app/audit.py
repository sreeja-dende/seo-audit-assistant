"""One audit, start to finish: validate URL -> crawl -> metrics -> score -> actions -> save."""
import ipaddress
import socket
from datetime import datetime, timezone
from urllib.parse import urlparse

import httpx

from app import db
from app.actions import build_action_list
from app.config import settings
from app.crawler import crawl
from app.metrics import WEIGHTS, run_all


class InvalidURL(ValueError):
    """The URL is not something we can or should audit (-> HTTP 422)."""


class SiteUnreachable(RuntimeError):
    """The start page could not be fetched as HTML (-> HTTP 502)."""


def validate_url(raw: str) -> str:
    url = raw.strip()
    if "://" not in url:
        url = "https://" + url          # accept "obsidian.md" as typed by a marketer
    parts = urlparse(url)
    if parts.scheme not in ("http", "https"):
        raise InvalidURL("Only http and https URLs can be audited.")
    host = parts.hostname
    if not host or "." not in host:
        raise InvalidURL("URL must include a public domain name, e.g. https://example.com")
    if parts.username or parts.password:
        raise InvalidURL("URLs with a username or password are not allowed.")
    if settings.BLOCK_PRIVATE_HOSTS:
        try:
            addresses = {info[4][0] for info in socket.getaddrinfo(host, None)}
        except socket.gaierror:
            raise InvalidURL(f"The domain '{host}' does not exist (DNS lookup failed).")
        for addr in addresses:
            ip = ipaddress.ip_address(addr)
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                raise InvalidURL("This URL points to a private or local network address.")
    return url


async def run_audit(raw_url: str, max_pages: int | None = None,
                    transport: httpx.AsyncBaseTransport | None = None) -> dict:
    url = validate_url(raw_url)
    result = await crawl(url, max_pages=max_pages, transport=transport)
    start = result.pages[0]
    if not start.is_html:
        reason = start.error or f"HTTP {start.status}, content type '{start.content_type or 'unknown'}'"
        raise SiteUnreachable(f"Could not load {url} as a web page ({reason}).")

    metrics, overall = run_all(result)
    report = {
        "url": url,
        "site": result.site_host,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "pages_crawled": len(result.pages),
        "page_limit": max_pages or settings.MAX_PAGES,
        "pages_blocked_by_robots": len(result.blocked_by_robots),
        "pages_in_other_languages": result.translated_pages,
        "overall_score": overall,
        "score_weights": WEIGHTS,
        "metrics": metrics,
        "action_plan": build_action_list(metrics, overall),
    }
    report["id"] = db.save_audit(report)
    return report
