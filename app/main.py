from app.retrieval import retrieve_policies
import requests
import json
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "returnguard.db"


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def initialize_db():
    with get_db() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS orders (
                order_id TEXT PRIMARY KEY,
                amount REAL NOT NULL,
                days_since_purchase INTEGER NOT NULL,
                previous_refunds INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS refund_requests (
                refund_id TEXT PRIMARY KEY,
                order_id TEXT NOT NULL,
                reason TEXT NOT NULL,
                amount REAL NOT NULL,
                status TEXT NOT NULL,
                risk_flags TEXT NOT NULL,
                decision_reason TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(order_id) REFERENCES orders(order_id)
            );

            CREATE TABLE IF NOT EXISTS audit_events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                refund_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                details TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(refund_id) REFERENCES refund_requests(refund_id)
            );
        """)

        count = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]

        if count == 0:
            conn.executemany(
                """INSERT INTO orders
                   (order_id, amount, days_since_purchase, previous_refunds)
                   VALUES (?, ?, ?, ?)""",
                [
                    ("ORD-1001", 899.0, 5, 0),
                    ("ORD-1002", 6499.0, 8, 0),
                    ("ORD-1003", 1299.0, 42, 0),
                    ("ORD-1004", 2499.0, 12, 3),
                    ("ORD-1005", 1799.0, 10, 1),
                ],
            )


@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize_db()
    yield


app = FastAPI(
    title="ReturnGuard API",
    description="Local-first, policy-governed refund operations system",
    version="0.1.0",
    lifespan=lifespan,
)


class RefundRequest(BaseModel):
    order_id: str = Field(min_length=1)
    reason: str = Field(min_length=5, max_length=1000)


def evaluate_refund(order, reason):
    """Apply deterministic demo rules; this does not authorize payment."""
    flags = []
    reason_text = reason.strip().lower()

    if order["days_since_purchase"] > 30:
        return {
            "status": "ineligible",
            "risk_flags": ["outside_refund_window"],
            "decision_reason": "Purchase is outside the 30-day demo refund window.",
        }

    if order["previous_refunds"] >= 3:
        flags.append("high_refund_history")

    if order["amount"] >= 5000:
        flags.append("high_value_refund")

    if not reason_text:
        flags.append("missing_reason")
    elif any(term in reason_text for term in (
        "never received", "not received", "missing delivery",
        "never arrived", "not delivered", "says delivered",
        "didn't arrive", "did not arrive",
    )):
        flags.append("missing_delivery_verification")
    elif any(term in reason_text for term in (
        "damaged", "defective", "broken", "faulty",
        "wrong item", "incorrect item",
    )):
        flags.append("product_issue_review")

    if flags:
        return {
            "status": "manual_review",
            "risk_flags": flags,
            "decision_reason": (
                "One or more review rules were triggered. "
                "A human must verify the claim before any final decision."
            ),
        }

    return {
        "status": "eligible",
        "risk_flags": [],
        "decision_reason": (
            "The configured demo rules passed. "
            "This is not an actual refund approval."
        ),
    }


@app.get("/")
def root():
    return {"message": "Welcome to ReturnGuard API", "docs": "/docs"}


@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "ReturnGuard",
        "database": "SQLite",
    }


@app.get("/orders")
def list_orders():
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM orders ORDER BY order_id").fetchall()
    return {"orders": [dict(row) for row in rows]}


@app.post("/refunds", status_code=201)
def create_refund(request: RefundRequest):
    with get_db() as conn:
        order = conn.execute(
            "SELECT * FROM orders WHERE order_id = ?",
            (request.order_id.strip(),),
        ).fetchone()

        if order is None:
            raise HTTPException(status_code=404, detail="Order not found")

        decision = evaluate_refund(order, request.reason)
        refund_id = "REF-" + uuid4().hex[:10].upper()
        created_at = datetime.now(timezone.utc).isoformat()

        conn.execute(
            """INSERT INTO refund_requests
               (refund_id, order_id, reason, amount, status,
                risk_flags, decision_reason, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                refund_id,
                order["order_id"],
                request.reason.strip(),
                order["amount"],
                decision["status"],
                json.dumps(decision["risk_flags"]),
                decision["decision_reason"],
                created_at,
            ),
        )

        conn.execute(
            """INSERT INTO audit_events
               (refund_id, event_type, details, created_at)
               VALUES (?, ?, ?, ?)""",
            (refund_id, "refund_evaluated", json.dumps(decision), created_at),
        )

    return {
        "refund_id": refund_id,
        "order_id": order["order_id"],
        "amount": order["amount"],
        **decision,
        "money_transferred": False,
    }


@app.get("/refunds")
def list_refunds():
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM refund_requests ORDER BY created_at DESC"
        ).fetchall()

    results = []
    for row in rows:
        item = dict(row)
        item["risk_flags"] = json.loads(item["risk_flags"])
        results.append(item)

    return {"refunds": results}


@app.get("/refunds/{refund_id}/audit")
def refund_audit(refund_id: str):
    with get_db() as conn:
        exists = conn.execute(
            "SELECT 1 FROM refund_requests WHERE refund_id = ?",
            (refund_id,),
        ).fetchone()

        if exists is None:
            raise HTTPException(status_code=404, detail="Refund not found")

        rows = conn.execute(
            """SELECT event_id, event_type, details, created_at
               FROM audit_events WHERE refund_id = ?
               ORDER BY event_id""",
            (refund_id,),
        ).fetchall()

    return {
        "refund_id": refund_id,
        "events": [
            {
                **dict(row),
                "details": json.loads(row["details"]),
            }
            for row in rows
        ],
    }




@app.post("/ai/explain")
def explain_refund(request: RefundRequest):
    from app.refund_graph import refund_graph
    try:
        result = refund_graph.invoke({
            "order_id": request.order_id,
            "reason": request.reason,
        })
    except ValueError as exc:
        if str(exc) == "Order not found":
            raise HTTPException(status_code=404, detail="Order not found") from exc
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except requests.RequestException as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Local Ollama request failed: {exc}",
        ) from exc

    return {
        "order_id": result["order"]["order_id"],
        "decision": result["decision"],
        "ai_explanation": result["ai_explanation"],
        "retrieved_policies": result["retrieved_policies"],
        "decision_source": "deterministic_demo_rules",
        "llm_model": "qwen3:4b-q4_K_M",
        "money_transferred": False,
    }
