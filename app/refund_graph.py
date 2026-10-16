
from typing import TypedDict, Any

import requests
from fastapi import HTTPException
from langgraph.graph import StateGraph, START, END

from app.main import evaluate_refund, get_db
from app.retrieval import retrieve_policies


class RefundState(TypedDict, total=False):
    order_id: str
    reason: str
    order: dict
    decision: dict
    retrieved_policies: list
    ai_explanation: str


def fetch_order(state: RefundState) -> dict:
    """Load the order from SQLite."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM orders WHERE order_id = ?",
            (state["order_id"].strip(),),
        ).fetchone()

    if row is None:
        raise ValueError("Order not found")

    return {"order": dict(row)}


def evaluate_decision(state: RefundState) -> dict:
    """Apply deterministic demo refund rules."""
    decision = evaluate_refund(state["order"], state["reason"])
    return {"decision": decision}


def retrieve_policy_context(state: RefundState) -> dict:
    """Retrieve relevant synthetic policies."""
    policies = retrieve_policies(
        f"{state['reason']} refund eligibility return window delivery",
        top_k=3,
    )
    return {"retrieved_policies": policies}


def generate_explanation(state: RefundState) -> dict:
    """Use local Ollama to explain, never change, the decision."""
    order = state["order"]
    decision = state["decision"]
    policies = state["retrieved_policies"]

    policy_context = "\n\n".join(
        f"[{p['id']}] {p['topic']}: {p['text']}"
        for p in policies
    )

    prompt = f"""
You are ReturnGuard, an assistant explaining refund decisions.

These are synthetic demonstration policies, not real company terms.
Do not invent policies. The deterministic decision is authoritative.
Never claim that a refund has been processed or money transferred.

ORDER FACTS
Order ID: {order['order_id']}
Amount: {order['amount']}
Days since purchase: {order['days_since_purchase']}
Previous refunds: {order['previous_refunds']}
Customer reason: {state['reason']}

DETERMINISTIC DECISION
Status: {decision['status']}
Risk flags: {decision['risk_flags']}
Decision reason: {decision['decision_reason']}

RETRIEVED POLICY CONTEXT
{policy_context}

Explain the decision in 2-3 simple sentences. Mention relevant policy
information without allowing it to override the deterministic decision.
If manual review is required, say a human must review the case.
"""

    response = requests.post(
        "http://localhost:11434/api/chat",
        json={
            "model": "qwen3:4b-q4_K_M",
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "Explain the supplied decision accurately. "
                        "Never change or authorize a refund decision."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            "stream": False,
            "think": False,
            "options": {"temperature": 0.2},
        },
        timeout=120,
    )
    response.raise_for_status()

    explanation = response.json()["message"]["content"]
    return {"ai_explanation": explanation}


workflow = StateGraph(RefundState)

workflow.add_node("fetch_order", fetch_order)
workflow.add_node("evaluate_decision", evaluate_decision)
workflow.add_node("retrieve_policy_context", retrieve_policy_context)
workflow.add_node("generate_explanation", generate_explanation)

workflow.add_edge(START, "fetch_order")
workflow.add_edge("fetch_order", "evaluate_decision")
workflow.add_edge("evaluate_decision", "retrieve_policy_context")
workflow.add_edge("retrieve_policy_context", "generate_explanation")
workflow.add_edge("generate_explanation", END)

refund_graph = workflow.compile()
