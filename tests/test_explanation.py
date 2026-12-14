"""Explanation mode tests. Rules decide, explanation never does."""

import requests

from app import explanation
from app.main import evaluate_refund

ORDER = {
    "order_id": "ORD-1001",
    "amount": 899.0,
    "days_since_purchase": 5,
    "previous_refunds": 0,
}
POLICIES = [{"id": "POL-003", "topic": "Return window", "text": "Demo policy."}]


def test_template_explanation_needs_no_llm(monkeypatch):
    monkeypatch.setenv("EXPLANATION_MODE", "template")
    decision = evaluate_refund(ORDER, "I changed my mind")
    result = explanation.explain(ORDER, decision, POLICIES, "I changed my mind")
    assert result["mode"] == "template"
    assert result["model"] is None
    assert "no money has moved" in result["text"]


def test_hosted_failure_falls_back_to_template(monkeypatch):
    monkeypatch.setenv("EXPLANATION_MODE", "hosted")
    monkeypatch.setenv("LLM_API_KEY", "test-key-not-real")

    def boom(*args, **kwargs):
        raise requests.ConnectionError("down")

    monkeypatch.setattr(explanation.requests, "post", boom)
    decision = evaluate_refund(ORDER, "The product arrived damaged")
    result = explanation.explain(ORDER, decision, POLICIES, "damaged")
    assert result["mode"] == "template"
    assert "manual review" in result["text"]


def test_hosted_without_key_falls_back_to_template(monkeypatch):
    monkeypatch.setenv("EXPLANATION_MODE", "hosted")
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    decision = evaluate_refund(ORDER, "I changed my mind")
    result = explanation.explain(ORDER, decision, POLICIES, "changed my mind")
    assert result["mode"] == "template"
