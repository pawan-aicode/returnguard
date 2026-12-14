"""Explanation generation for ReturnGuard.

The deterministic rules in app.main decide the outcome. This module only
turns that decision into readable text. It can never change the decision,
approve a refund, or move money.

Modes, selected with the EXPLANATION_MODE environment variable:
  template  Default. Deterministic template text, no LLM, no network.
  hosted    OpenAI-compatible chat API using LLM_API_KEY, LLM_BASE_URL
            and LLM_MODEL from the environment. No keys in code.
  ollama    Local Ollama using OLLAMA_BASE_URL and OLLAMA_MODEL.
  auto      Hosted if LLM_API_KEY is set, else Ollama if OLLAMA_BASE_URL
            is set, else template.

Any LLM failure falls back to the template so the demo never breaks.
"""

import logging
import os

import requests

logger = logging.getLogger("returnguard.explanation")

FLAG_TEXT = {
    "outside_refund_window": "the purchase is outside the 30-day demo return window",
    "high_refund_history": "the account has three or more previous refunds",
    "high_value_refund": "the amount is at or above the 5000 review threshold",
    "missing_reason": "no reason was provided",
    "missing_delivery_verification": "the delivery must be verified first",
    "product_issue_review": "the reported product issue may need supporting evidence",
}


def configured_mode() -> str:
    mode = os.environ.get("EXPLANATION_MODE", "template").strip().lower()
    if mode == "auto":
        if os.environ.get("LLM_API_KEY"):
            return "hosted"
        if os.environ.get("OLLAMA_BASE_URL"):
            return "ollama"
        return "template"
    if mode in ("template", "hosted", "ollama"):
        return mode
    logger.warning("Unknown EXPLANATION_MODE=%r, using template", mode)
    return "template"


def template_explanation(order, decision, policies) -> str:
    status = decision["status"]
    flags = decision.get("risk_flags", [])
    reasons = [FLAG_TEXT[f] for f in flags if f in FLAG_TEXT]
    policy_ref = ""
    if policies:
        top = policies[0]
        policy_ref = f" Relevant demo policy: {top['id']} ({top['topic']})."

    if status == "eligible":
        text = (
            f"Order {order['order_id']} passed the demo refund rules. "
            "It is inside the 30-day window, below the high-value threshold, "
            "and has no review flags. This is not an actual refund approval "
            "and no money has moved."
        )
    elif status == "ineligible":
        detail = reasons[0] if reasons else "a hard rule was not met"
        text = (
            f"Order {order['order_id']} is not eligible under the demo rules "
            f"because {detail}. Any exception would need an authorised human "
            "decision. No money has moved."
        )
    else:
        detail = "; ".join(reasons) if reasons else "a review rule was triggered"
        text = (
            f"Order {order['order_id']} needs manual review because {detail}. "
            "A human must verify the claim before any final decision. "
            "No money has moved."
        )
    return text + policy_ref


def _prompt(order, decision, policies, reason) -> str:
    policy_context = "\n\n".join(
        f"[{p['id']}] {p['topic']}: {p['text']}" for p in policies
    )
    return (
        "You are ReturnGuard, an assistant explaining refund decisions.\n"
        "These are synthetic demonstration policies, not real company terms.\n"
        "Do not invent policies. The deterministic decision is authoritative.\n"
        "Never claim that a refund has been processed or money transferred.\n\n"
        f"ORDER FACTS\nOrder ID: {order['order_id']}\nAmount: {order['amount']}\n"
        f"Days since purchase: {order['days_since_purchase']}\n"
        f"Previous refunds: {order['previous_refunds']}\n"
        f"Customer reason: {reason}\n\n"
        f"DETERMINISTIC DECISION\nStatus: {decision['status']}\n"
        f"Risk flags: {decision['risk_flags']}\n"
        f"Decision reason: {decision['decision_reason']}\n\n"
        f"RETRIEVED POLICY CONTEXT\n{policy_context}\n\n"
        "Explain the decision in 2-3 simple sentences. Mention relevant "
        "policy information without allowing it to override the "
        "deterministic decision. If manual review is required, say a "
        "human must review the case."
    )


SYSTEM = (
    "Explain the supplied decision accurately. "
    "Never change or authorize a refund decision."
)


def _hosted_explanation(order, decision, policies, reason) -> tuple[str, str]:
    api_key = os.environ.get("LLM_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("LLM_API_KEY is not set")
    base_url = os.environ.get(
        "LLM_BASE_URL", "https://api.groq.com/openai/v1"
    ).rstrip("/")
    model = os.environ.get("LLM_MODEL", "llama-3.1-8b-instant")
    timeout = float(os.environ.get("LLM_TIMEOUT_SECONDS", "30"))
    response = requests.post(
        f"{base_url}/chat/completions",
        headers={"Authorization": f"Bearer {api_key}"},
        json={
            "model": model,
            "messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": _prompt(order, decision, policies, reason)},
            ],
            "temperature": 0.2,
        },
        timeout=timeout,
    )
    response.raise_for_status()
    text = response.json()["choices"][0]["message"]["content"].strip()
    if not text:
        raise RuntimeError("Hosted LLM returned empty explanation")
    return text, model


def _ollama_explanation(order, decision, policies, reason) -> tuple[str, str]:
    base_url = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
    model = os.environ.get("OLLAMA_MODEL", "qwen3:4b-q4_K_M")
    timeout = float(os.environ.get("LLM_TIMEOUT_SECONDS", "120"))
    response = requests.post(
        f"{base_url}/api/chat",
        json={
            "model": model,
            "messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": _prompt(order, decision, policies, reason)},
            ],
            "stream": False,
            "think": False,
            "options": {"temperature": 0.2},
        },
        timeout=timeout,
    )
    response.raise_for_status()
    text = response.json()["message"]["content"].strip()
    if not text:
        raise RuntimeError("Ollama returned empty explanation")
    return text, model


def explain(order, decision, policies, reason) -> dict:
    """Return explanation text plus the mode actually used.

    Never raises for LLM problems. Falls back to the template.
    """
    mode = configured_mode()
    if mode in ("hosted", "ollama"):
        try:
            if mode == "hosted":
                text, model = _hosted_explanation(order, decision, policies, reason)
            else:
                text, model = _ollama_explanation(order, decision, policies, reason)
            return {"text": text, "mode": mode, "model": model}
        except Exception as exc:  # noqa: BLE001 - fallback is the point
            logger.warning(
                "Explanation mode %s failed (%s: %s), using template fallback",
                mode, type(exc).__name__, exc,
            )
    return {
        "text": template_explanation(order, decision, policies),
        "mode": "template",
        "model": None,
    }
