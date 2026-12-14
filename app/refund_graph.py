
from typing import TypedDict, Any

from langgraph.graph import StateGraph, START, END

from app.explanation import explain
from app.main import evaluate_refund, get_db
from app.retrieval import retrieve_policies


class RefundState(TypedDict, total=False):
    order_id: str
    reason: str
    order: dict
    decision: dict
    retrieved_policies: list
    ai_explanation: str
    explanation_mode: str
    llm_model: Any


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
    flag_terms = {
        "outside_refund_window": "return window 30 days",
        "high_value_refund": "high-value refunds manual review threshold",
        "high_refund_history": "previous refund history",
        "missing_delivery_verification": "missing deliveries not received",
        "product_issue_review": "damaged defective products evidence",
    }
    flags = state["decision"].get("risk_flags", [])
    query = state["reason"] + " " + " ".join(
        flag_terms.get(flag, "") for flag in flags
    )
    policies = retrieve_policies(query, top_k=3)
    return {"retrieved_policies": policies}


def generate_explanation(state: RefundState) -> dict:
    """Explain, never change, the decision.

    Mode comes from EXPLANATION_MODE: template by default, optional
    hosted LLM API or local Ollama, always with template fallback.
    """
    result = explain(
        order=state["order"],
        decision=state["decision"],
        policies=state["retrieved_policies"],
        reason=state["reason"],
    )
    return {
        "ai_explanation": result["text"],
        "explanation_mode": result["mode"],
        "llm_model": result["model"],
    }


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
