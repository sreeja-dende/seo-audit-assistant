"""A fake website for tests, served by httpx.MockTransport: no network is used.

Pages are built so every metric has a known, hand-checked answer:

  /                    good title (40) + meta (100), one H1, Organization JSON-LD
  /good                good title + meta, one H1, INVALID JSON-LD
  /no-meta             title too short (10), no meta description, TWO H1s
  /broken              404
  /server-error        500
  /old-good            301 -> /good           (same page reached twice: count once)
  /old-missing         301 -> /gone -> 404    (redirect that ends broken)
  /slow                times out              (could not check, not broken)
  /brochure.pdf        200 PDF                (a link, not an HTML page)
  /private             disallowed by robots.txt (never fetched)
  external + mailto + #fragment links         (ignored)
"""
import os
import tempfile

os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["LLM_PROVIDER"] = "none"
os.environ["BLOCK_PRIVATE_HOSTS"] = "false"   # fake domains have no DNS

import httpx  # noqa: E402
import pytest  # noqa: E402

TITLE_40 = "Acme Notes - private note taking for you"
META_100 = "Acme Notes keeps your ideas in plain text files on your own devices, synced securely across devices."
assert len(TITLE_40) == 40 and len(META_100) == 100

HOME = f"""<html><head><title>{TITLE_40}</title>
<meta name="description" content="{META_100}">
<script type="application/ld+json">{{"@context": "https://schema.org", "@type": "Organization", "name": "Acme"}}</script>
</head><body><h1>Acme Notes</h1>
<a href="/good">Good</a> <a href="/no-meta">No meta</a> <a href="/broken">Broken</a>
<a href="/server-error">Error</a> <a href="/old-good">Old</a> <a href="/old-missing">Old missing</a>
<a href="/slow">Slow</a> <a href="/brochure.pdf">PDF</a> <a href="/private">Private</a>
<a href="https://external.example.org/page">External</a> <a href="mailto:hi@acme.test">Mail</a>
<a href="#top">Top</a></body></html>"""

GOOD = f"""<html><head><title>{TITLE_40}</title><meta name="description" content="{META_100}">
<script type="application/ld+json">{{ this is not valid json </script></head>
<body><h1>Good page</h1><a href="/">Home</a> <a href="/broken">Broken again</a></body></html>"""

NO_META = """<html><head><title>Short page</title></head>
<body><h1>First</h1><h1>Second</h1><a href="/">Home</a></body></html>"""

ROBOTS = "User-agent: *\nDisallow: /private\n\nUser-agent: GPTBot\nDisallow: /\n"

PAGES = {
    "/": (200, HOME), "/good": (200, GOOD), "/no-meta": (200, NO_META),
    "/broken": (404, "not found"), "/server-error": (500, "oops"), "/gone": (404, "gone"),
    "/private": (200, "<html><head><title>Private</title></head></html>"),
}
REDIRECTS = {"/old-good": "/good", "/old-missing": "/gone"}


def make_site(pages=None, robots=ROBOTS, start_status=None):
    """Return (transport, requested_urls). Options let a test change the site."""
    pages = {**PAGES, **(pages or {})}
    requested = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(str(request.url))
        if request.url.host != "acme.test":
            return httpx.Response(200, text="external")
        path = request.url.path
        if path == "/" and start_status:
            return httpx.Response(start_status, text="down")
        if path == "/robots.txt":
            return httpx.Response(200, text=robots) if robots is not None else httpx.Response(404)
        if path == "/slow":
            raise httpx.ReadTimeout("too slow", request=request)
        if path == "/brochure.pdf":
            return httpx.Response(200, content=b"%PDF-1.4", headers={"content-type": "application/pdf"})
        if path in REDIRECTS:
            return httpx.Response(301, headers={"location": REDIRECTS[path]})
        if path in pages:
            status, body = pages[path]
            return httpx.Response(status, text=body, headers={"content-type": "text/html; charset=utf-8"})
        return httpx.Response(404, text="missing")

    return httpx.MockTransport(handler), requested


@pytest.fixture()
def site():
    return make_site()
