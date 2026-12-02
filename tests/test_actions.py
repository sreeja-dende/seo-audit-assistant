"""The AI action list: the LLM is replaced by a fake so we control exactly what it says."""
import json

import pytest

from app import actions
from app.llm import LLMError

FINDINGS_METRICS = {
    "title_meta": {"name": "Title and meta description", "score": 38.0, "passed": False, "rule": "r",
                   "summary": {"pages_checked": 50, "titles_passing": 12}, "details": []},
    "broken_links": {"name": "Broken internal links", "score": 90, "passed": False, "rule": "r",
                     "summary": {"broken": 1}, "details": {"broken": [], "could_not_check": []}},
    "structured_data": {"name": "Structured data (JSON-LD)", "score": 15.0, "passed": False, "rule": "r",
                        "summary": {"pages_with_valid_jsonld": 15}, "details": []},
    "ai_crawler_access": {"name": "AI crawler access", "score": 100.0, "passed": True, "rule": "r",
                          "summary": {}, "details": {"search_bots": [], "training_bots_info_only": []}},
    "single_h1": {"name": "One H1 per page", "score": 64.0, "passed": False, "rule": "r",
                  "summary": {"pages_without_h1": 18}, "details": []},
}


def fake_llm(monkeypatch, reply):
    def generate_json(system, prompt):
        if isinstance(reply, Exception):
            raise reply
        return reply if isinstance(reply, str) else json.dumps(reply)
    monkeypatch.setattr(actions, "generate_json", generate_json)


def test_valid_ai_actions_are_kept(monkeypatch):
    fake_llm(monkeypatch, {"actions": [
        {"priority": 1, "metric": "structured_data", "action": "Add product JSON-LD.",
         "why": "Only 15 of 50 pages have it.", "effort": "medium"},
        {"priority": 2, "metric": "single_h1", "action": "Add an H1 to the 18 pages missing one.",
         "why": "Clear topic for readers.", "effort": "low"},
    ]})
    plan = actions.build_action_list(FINDINGS_METRICS, 61.4)
    assert plan["source"] == "llm" and [a["metric"] for a in plan["actions"]] == ["structured_data", "single_h1"]
    assert plan["dropped"] == []


def test_action_with_invented_number_is_dropped(monkeypatch):
    fake_llm(monkeypatch, {"actions": [
        {"metric": "title_meta", "action": "Fix the 27 pages with long titles.", "why": "x", "effort": "low"},
        {"metric": "single_h1", "action": "Add H1s to 18 pages.", "why": "x", "effort": "low"},
    ]})
    plan = actions.build_action_list(FINDINGS_METRICS, 61.4)
    assert [a["metric"] for a in plan["actions"]] == ["single_h1"]
    assert "27" in plan["dropped"][0]                       # 27 never appears in the audit


def test_number_written_without_decimal_is_accepted(monkeypatch):
    fake_llm(monkeypatch, {"actions": [{"metric": "title_meta", "action": "Your title score is 38.",
                                        "why": "x", "effort": "low"}]})
    assert actions.build_action_list(FINDINGS_METRICS, 61.4)["source"] == "llm"


def test_action_for_unknown_metric_is_dropped(monkeypatch):
    fake_llm(monkeypatch, {"actions": [{"metric": "page_speed", "action": "Speed up pages.", "why": "x"}]})
    plan = actions.build_action_list(FINDINGS_METRICS, 61.4)
    assert plan["source"] == "rules"                         # nothing valid left -> fallback
    assert "unknown metric 'page_speed'" in plan["dropped"]


@pytest.mark.parametrize("reply", [LLMError("Gemini HTTP 503"), "not json at all", '["a", "list"]'])
def test_llm_failure_falls_back_to_rules(monkeypatch, reply):
    fake_llm(monkeypatch, reply)
    plan = actions.build_action_list(FINDINGS_METRICS, 61.4)
    assert plan["source"] == "rules" and "Generated without AI" in plan["note"]
    # rules cover failing metrics only, worst score first; passing ai_crawler_access is skipped
    assert [a["metric"] for a in plan["actions"]] == ["structured_data", "title_meta", "single_h1", "broken_links"]
