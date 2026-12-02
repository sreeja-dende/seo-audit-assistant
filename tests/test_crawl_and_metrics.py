"""Crawler and metric results on the fake site, checked against hand-counted answers."""
import asyncio

import pytest

from app.crawler import crawl
from app.metrics import ai_crawler_access, run_all
from tests.conftest import NO_META, make_site


def run(transport, max_pages=50):
    result = asyncio.run(crawl("https://acme.test/", max_pages=max_pages, transport=transport))
    metrics, overall = run_all(result)
    return result, metrics, overall


def test_crawl_scope(site):
    transport, requested = site
    result, _, _ = run(transport)
    pages = sorted(p.final_url for p in result.pages)
    # /old-good redirects to /good: analysed once; PDF is a link, not a page
    assert pages == ["https://acme.test/", "https://acme.test/good", "https://acme.test/no-meta"]
    assert not any("external.example.org" in u for u in requested)      # external links never fetched
    assert not any(u.endswith("/private") for u in requested)          # robots.txt respected
    assert result.blocked_by_robots == ["https://acme.test/private"]


def test_page_limit_is_respected(site):
    transport, _ = site
    result, _, _ = run(transport, max_pages=2)
    assert len(result.pages) == 2


def test_title_and_meta(site):
    transport, _ = site
    _, metrics, _ = run(transport)
    m = metrics["title_meta"]
    rows = {r["url"]: r for r in m["details"]}
    assert rows["https://acme.test/"]["title_length"] == 40 and rows["https://acme.test/"]["meta_length"] == 100
    short = rows["https://acme.test/no-meta"]
    assert (short["title_length"], short["title_ok"], short["meta_description"], short["meta_ok"]) == (10, False, None, False)
    assert m["summary"]["titles_passing"] == 2 and m["summary"]["meta_missing"] == 1
    assert m["score"] == pytest.approx(66.7) and m["passed"] is False


def test_title_length_counts_displayed_characters():
    """Entities and line breaks are measured as a browser shows them: '&amp;' is 1 character."""
    html = "<html><head><title>\n  Tom &amp; Jerry\n   Store  </title></head><body></body></html>"
    transport, _ = make_site(pages={"/": (200, html)})
    _, metrics, _ = run(transport)
    row = metrics["title_meta"]["details"][0]
    assert row["title"] == "Tom & Jerry Store" and row["title_length"] == 17


def test_broken_links_with_source_pages(site):
    transport, _ = site
    _, metrics, _ = run(transport)
    m = metrics["broken_links"]
    broken = {b["url"]: b for b in m["details"]["broken"]}
    assert set(broken) == {"https://acme.test/broken", "https://acme.test/server-error", "https://acme.test/old-missing"}
    assert broken["https://acme.test/broken"]["status"] == 404
    assert broken["https://acme.test/broken"]["found_on"] == ["https://acme.test/", "https://acme.test/good"]
    assert broken["https://acme.test/old-missing"]["status"] == 404         # redirect that ends in 404
    # a timeout is reported separately, not counted as broken (see DECISIONS.md)
    assert [u["url"] for u in m["details"]["could_not_check"]] == ["https://acme.test/slow"]
    assert m["score"] == 70 and m["passed"] is False


def test_structured_data(site):
    transport, _ = site
    _, metrics, _ = run(transport)
    m = metrics["structured_data"]
    assert m["summary"]["pages_with_valid_jsonld"] == 1
    assert m["summary"]["pages_with_invalid_jsonld"] == 1                  # broken JSON on /good
    assert m["summary"]["homepage_types"] == ["Organization"]
    assert m["score"] == pytest.approx(66.7, abs=0.1)


def test_single_h1(site):
    transport, _ = site
    _, metrics, _ = run(transport)
    m = metrics["single_h1"]
    assert m["summary"] == {"pages_checked": 3, "pages_ok": 2, "pages_without_h1": 0, "pages_with_multiple_h1": 1}


def test_ai_crawlers_training_block_is_not_penalised(site):
    transport, _ = site
    _, metrics, _ = run(transport)
    m = metrics["ai_crawler_access"]
    assert m["score"] == 100 and m["passed"]                              # search bots allowed
    gpt = next(b for b in m["details"]["training_bots_info_only"] if b["bot"] == "GPTBot")
    assert gpt["allowed"] is False                                         # blocked, reported only


def test_ai_crawlers_blocked_for_everyone():
    transport, _ = make_site(robots="User-agent: *\nDisallow: /\n")
    result = asyncio.run(crawl("https://acme.test/", transport=transport))
    m = ai_crawler_access(result)
    assert m["score"] == 0 and m["passed"] is False
    assert result.pages[0].final_url == "https://acme.test/" and len(result.pages) == 1


def test_no_robots_txt_means_allowed():
    transport, _ = make_site(robots=None)
    result = asyncio.run(crawl("https://acme.test/", transport=transport))
    m = ai_crawler_access(result)
    assert m["score"] == 100 and "no robots.txt" in m["summary"]["robots_txt"]


def test_overall_score_is_average_of_metrics(site):
    transport, _ = site
    _, metrics, overall = run(transport)
    assert overall == pytest.approx(sum(m["score"] for m in metrics.values()) / 5, abs=0.1)


def test_page_with_no_title_or_meta():
    transport, _ = make_site(pages={"/": (200, "<html><body><h1>Hi</h1></body></html>")})
    _, metrics, _ = run(transport)
    m = metrics["title_meta"]
    assert m["summary"]["titles_missing"] == 1 and m["summary"]["meta_missing"] == 1
    assert m["score"] == 0


def test_no_meta_page_fixture_is_what_it_claims():
    assert NO_META.count("<h1>") == 2


def test_main_language_pages_are_crawled_before_translations():
    """Decision: with a page limit, /de/ and /ja/ copies must not crowd out main-language pages."""
    home = ('<html><head><title>Home</title></head><body><h1>Home</h1>'
            '<a href="/de/">Deutsch</a> <a href="/ja/">Japanese</a> <a href="/pricing">Pricing</a></body></html>')
    page = "<html><head><title>x</title></head><body><h1>x</h1></body></html>"
    transport, _ = make_site(pages={"/": (200, home), "/de/": (200, page), "/ja/": (200, page),
                                    "/pricing": (200, page)})
    result = asyncio.run(crawl("https://acme.test/", max_pages=2, transport=transport))
    assert [p.final_url for p in result.pages] == ["https://acme.test/", "https://acme.test/pricing"]
    # with room to spare, translations are still crawled afterwards
    result = asyncio.run(crawl("https://acme.test/", max_pages=10, transport=transport))
    assert len(result.pages) == 4 and result.translated_pages == 2


def test_cloudflare_email_link_is_a_likely_false_positive_not_broken():
    home = ('<html><head><title>Home</title></head><body><h1>Home</h1>'
            '<a href="/cdn-cgi/l/email-protection#a1b2c3">Email us</a></body></html>')
    transport, _ = make_site(pages={"/": (200, home)})
    _, metrics, _ = run(transport)
    m = metrics["broken_links"]
    assert m["summary"]["broken"] == 0 and m["summary"]["likely_false_positives"] == 1
    assert m["score"] == 100
    assert "Cloudflare" in m["details"]["likely_false_positives"][0]["reason"]
