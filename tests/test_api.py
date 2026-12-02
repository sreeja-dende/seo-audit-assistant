"""The HTTP API end to end, with the crawler pointed at the fake site."""

import pytest
from fastapi.testclient import TestClient

from app import audit
from app.config import settings
from app.crawler import crawl
from app.main import app
from tests.conftest import make_site


@pytest.fixture()
def client(monkeypatch):
    def use_site(**options):
        transport, _ = make_site(**options)

        async def crawl_fake_site(url, max_pages=None, **_ignored):
            return await crawl(url, max_pages=max_pages, transport=transport)
        monkeypatch.setattr(audit, "crawl", crawl_fake_site)
    use_site()
    c = TestClient(app)
    c.use_site = use_site
    return c


def test_valid_audit_returns_structured_report(client):
    r = client.post("/api/audit", json={"url": "acme.test"})          # scheme added automatically
    assert r.status_code == 200
    report = r.json()
    assert report["url"] == "https://acme.test"
    assert set(report["metrics"]) == {"title_meta", "broken_links", "structured_data", "ai_crawler_access", "single_h1"}
    assert 0 <= report["overall_score"] <= 100 and report["pages_crawled"] == 3
    assert report["action_plan"]["source"] == "rules"                  # no LLM configured in tests
    saved = client.get(f"/api/audits/{report['id']}").json()
    assert saved["overall_score"] == report["overall_score"]


@pytest.mark.parametrize("body, code", [
    ({"url": "ftp://acme.test"}, "invalid_url"),
    ({"url": "localhost"}, "invalid_url"),
    ({"url": "https://user:pass@acme.test"}, "invalid_url"),
    ({}, "invalid_request"),
    ({"url": "https://acme.test", "max_pages": 0}, "invalid_request"),
    ({"url": "https://acme.test", "max_pages": 51}, "invalid_request"),
    ({"url": 12345}, "invalid_request"),
])
def test_invalid_requests_get_clear_errors(client, body, code):
    r = client.post("/api/audit", json=body)
    assert r.status_code == 422
    assert r.json()["error"] == code and r.json()["message"]


def test_private_network_addresses_are_refused(client, monkeypatch):
    monkeypatch.setattr(settings, "BLOCK_PRIVATE_HOSTS", True)
    for url in ("http://127.0.0.1", "http://192.168.1.10/admin", "http://169.254.169.254/latest"):
        r = client.post("/api/audit", json={"url": url})
        assert r.status_code == 422 and "private or local" in r.json()["message"]


@pytest.mark.parametrize("status", [404, 503])
def test_start_page_error_returns_502(client, status):
    client.use_site(start_status=status)
    r = client.post("/api/audit", json={"url": "https://acme.test"})
    assert r.status_code == 502 and r.json()["error"] == "site_unreachable"
    assert f"HTTP {status}" in r.json()["message"]


def test_empty_homepage_is_still_audited(client):
    """Edge case: a 200 page with no content is a (very bad) page, not an error."""
    client.use_site(pages={"/": (200, "")})
    r = client.post("/api/audit", json={"url": "https://acme.test"})
    assert r.status_code == 200
    assert r.json()["metrics"]["title_meta"]["summary"]["titles_missing"] == 1


def test_unknown_audit_id_is_404(client):
    assert client.get("/api/audits/999999").status_code == 404


def test_web_page_is_served(client):
    assert "SEO Audit Assistant" in client.get("/").text
