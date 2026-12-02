"""Turn the audit findings into a short, prioritised action list.

The LLM only WRITES the advice. It receives the crawler's findings and must
not introduce facts of its own, so every action is checked before it is shown:
- it must name one of our five metrics;
- every number it mentions must appear in the findings (or in our pass rules).
An action that fails a check is dropped and the reason is reported.
If the LLM is unavailable, a rule-based list is used and labelled as such.
"""
import json
import logging
import re

from app.llm import LLMError, generate_json
from app.metrics import META_MAX, META_MIN, TITLE_MAX, TITLE_MIN

log = logging.getLogger("actions")

MAX_ACTIONS = 5
NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")

SYSTEM_PROMPT = f"""You are an SEO adviser writing for a marketing manager (not a developer).
You receive the findings of an automated SEO audit as JSON.
Write at most {MAX_ACTIONS} actions they could start THIS WEEK, most impactful first.

Rules:
- Use ONLY facts and numbers present in the findings. Never invent counts, scores, URLs or percentages.
- Each action must be about one metric key: title_meta, broken_links, structured_data, ai_crawler_access, single_h1.
- Skip metrics that already pass.
- Plain language, one or two sentences per field.

Return JSON only, in this shape:
{{"actions": [{{"priority": 1, "metric": "<metric key>", "action": "<what to do>",
  "why": "<business reason>", "effort": "low|medium|high"}}]}}"""


def summarise_findings(metrics: dict, overall: float) -> dict:
    """A compact view of the audit for the prompt: summaries plus a few failing examples."""
    out = {"overall_score": overall, "metrics": {}}
    for key, m in metrics.items():
        examples = []
        if key == "title_meta":
            examples = [{"url": r["url"], "title_length": r["title_length"], "meta_length": r["meta_length"]}
                        for r in m["details"] if not (r["title_ok"] and r["meta_ok"])][:5]
        elif key == "broken_links":
            examples = m["details"]["broken"][:5]
        elif key == "single_h1":
            examples = [{"url": r["url"], "h1_count": r["h1_count"]} for r in m["details"] if not r["ok"]][:5]
        elif key == "structured_data":
            examples = [r["url"] for r in m["details"] if not r["valid_blocks"]][:5]
        elif key == "ai_crawler_access":
            examples = [b for b in m["details"]["search_bots"] if not b["allowed"]]
        out["metrics"][key] = {"name": m["name"], "score": m["score"], "passed": m["passed"],
                               "rule": m["rule"], "summary": m["summary"], "failing_examples": examples}
    return out


def allowed_numbers(findings: dict) -> set[str]:
    allowed = set()
    for n in NUMBER_RE.findall(json.dumps(findings)):
        allowed.add(n)
        if float(n).is_integer():
            allowed.add(str(int(float(n))))  # findings say 38.0, prose says 38
    allowed |= {str(n) for n in (TITLE_MIN, TITLE_MAX, META_MIN, META_MAX)}
    allowed |= {str(n) for n in range(1, MAX_ACTIONS + 1)}  # "one H1", priorities, small counts in prose
    return allowed


def validate_actions(raw: str, findings: dict) -> tuple[list[dict], list[str]]:
    """Parse the LLM's JSON and keep only actions that pass every check."""
    data = json.loads(raw)
    items = data.get("actions", []) if isinstance(data, dict) else []
    allowed = allowed_numbers(findings)
    kept, dropped = [], []
    for item in items:
        if not isinstance(item, dict):
            continue
        metric = item.get("metric")
        if metric not in findings["metrics"]:
            dropped.append(f"unknown metric '{metric}'")
            continue
        text = f"{item.get('action', '')} {item.get('why', '')}"
        invented = [n for n in NUMBER_RE.findall(text) if n not in allowed]
        if invented:
            dropped.append(f"action about {metric} mentioned numbers not in the audit: {', '.join(invented)}")
            continue
        kept.append({
            "priority": len(kept) + 1,
            "metric": metric,
            "action": str(item.get("action", "")).strip(),
            "why": str(item.get("why", "")).strip(),
            "effort": item.get("effort") if item.get("effort") in ("low", "medium", "high") else "medium",
        })
        if len(kept) == MAX_ACTIONS:
            break
    return kept, dropped


def rule_based_actions(findings: dict) -> list[dict]:
    """Fallback when no LLM is available: fixed advice for each failing metric, worst first."""
    advice = {
        "broken_links": ("Fix or remove the internal links that return errors.",
                         "Broken links frustrate visitors and waste search engines' crawl time.", "low"),
        "title_meta": (f"Rewrite titles to {TITLE_MIN}-{TITLE_MAX} characters and meta descriptions "
                       f"to {META_MIN}-{META_MAX} characters on the failing pages.",
                       "Titles and descriptions are what people see in search results.", "medium"),
        "structured_data": ("Add JSON-LD describing the product (e.g. SoftwareApplication) to the homepage "
                            "and key pages.", "Helps Google and AI assistants understand what the product is.",
                            "medium"),
        "ai_crawler_access": ("Allow AI search crawlers in robots.txt.",
                              "Blocked crawlers mean the site cannot appear in AI answers.", "low"),
        "single_h1": ("Give every page exactly one clear H1 heading.",
                      "The H1 tells readers and search engines what the page is about.", "low"),
    }
    failing = sorted((m["score"], key) for key, m in findings["metrics"].items() if not m["passed"])
    return [{"priority": i + 1, "metric": key, "action": advice[key][0], "why": advice[key][1],
             "effort": advice[key][2]} for i, (_, key) in enumerate(failing[:MAX_ACTIONS])]


def build_action_list(metrics: dict, overall: float) -> dict:
    findings = summarise_findings(metrics, overall)
    try:
        raw = generate_json(SYSTEM_PROMPT, json.dumps(findings, indent=1))
        actions, dropped = validate_actions(raw, findings)
        if dropped:
            log.warning("Dropped AI actions: %s", dropped)
        if actions:
            return {"source": "llm", "actions": actions, "dropped": dropped}
        reason = "the AI's suggestions all failed validation"
    except (LLMError, json.JSONDecodeError, AttributeError) as e:
        log.warning("Action list falling back to rules: %s", e)
        reason = f"AI unavailable: {e}"
        dropped = []
    return {"source": "rules", "actions": rule_based_actions(findings), "dropped": dropped,
            "note": f"Generated without AI ({reason})."}
