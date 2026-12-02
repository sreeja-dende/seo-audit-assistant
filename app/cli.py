"""Command-line audit:  python -m app.cli https://obsidian.md [--pages 50]

Prints a summary and saves the full JSON report to results/<site>.json
"""
import argparse
import asyncio
import json
from pathlib import Path

from app.audit import InvalidURL, SiteUnreachable, run_audit
from app.config import ROOT


def main():
    parser = argparse.ArgumentParser(description="SEO audit of a website")
    parser.add_argument("url")
    parser.add_argument("--pages", type=int, default=50, help="max pages to crawl (1-50)")
    args = parser.parse_args()
    if not 1 <= args.pages <= 50:
        parser.error("--pages must be between 1 and 50")

    try:
        report = asyncio.run(run_audit(args.url, args.pages))
    except (InvalidURL, SiteUnreachable) as e:
        raise SystemExit(f"Error: {e}")

    out = ROOT / "results" / f"{report['site']}.json"
    Path(out).parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False),encoding="utf-8")

    print(f"\n{report['site']}: overall score {report['overall_score']}/100 "
          f"({report['pages_crawled']} pages, {report['pages_in_other_languages']} in other languages)\n")
    for m in report["metrics"].values():
        print(f"  {'PASS' if m['passed'] else 'FAIL'}  {m['score']:>5}  {m['name']}")
    plan = report["action_plan"]
    print(f"\nActions ({'AI' if plan['source'] == 'llm' else 'rules'}):")
    for a in plan["actions"]:
        print(f"  {a['priority']}. [{a['metric']}] {a['action']}")
    if plan.get("dropped"):
        print(f"\nRemoved AI suggestions: {plan['dropped']}")
    print(f"\nFull report saved to {out}")


if __name__ == "__main__":
    main()
