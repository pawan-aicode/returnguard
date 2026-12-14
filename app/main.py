import json
import logging
import os
import sqlite3
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.explanation import configured_mode

logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("returnguard.api")

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.environ.get("RETURNGUARD_DB_PATH", BASE_DIR / "returnguard.db"))
STATIC_DIR = Path(__file__).resolve().parent / "static"
EVAL_REPORT_PATH = BASE_DIR / "eval" / "report.json"

DEMO_ORDERS = [
    ("ORD-1001", 899.0, 5, 0),
    ("ORD-1002", 6499.0, 8, 0),
    ("ORD-1003", 1299.0, 42, 0),
    ("ORD-1004", 2499.0, 12, 3),
    ("ORD-1005", 1799.0, 10, 1),
]

# Synthetic demo cases seeded only into an empty database so a fresh
# deployment shows a working queue. No real customer data.
DEMO_CASES = [
    ("ORD-1001", "I changed my mind and want to return this product."),
    ("ORD-1002", "I changed my mind about this purchase."),
    ("ORD-1003", "I want to return this product."),
    ("ORD-1004", "The product arrived damaged and does not work."),
    ("ORD-1005", "My parcel says delivered but I never received it."),
]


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

        # Idempotent demo seed. Safe on every start, resets cleanly on a
        # fresh database file, never touches existing refund records.
        conn.executemany(
            """INSERT INTO orders
               (order_id, amount, days_since_purchase, previous_refunds)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(order_id) DO UPDATE SET
                 amount = excluded.amount,
                 days_since_purchase = excluded.days_since_purchase,
                 previous_refunds = excluded.previous_refunds""",
            DEMO_ORDERS,
        )

        if os.environ.get("SEED_DEMO_CASES", "1") != "0":
            case_count = conn.execute(
                "SELECT COUNT(*) FROM refund_requests"
            ).fetchone()[0]
            if case_count == 0:
                for order_id, reason in DEMO_CASES:
                    order = conn.execute(
                        "SELECT * FROM orders WHERE order_id = ?", (order_id,)
                    ).fetchone()
                    decision = evaluate_refund(order, reason)
                    refund_id = "REF-" + uuid4().hex[:10].upper()
                    created_at = datetime.now(timezone.utc).isoformat()
                    conn.execute(
                        """INSERT INTO refund_requests
                           (refund_id, order_id, reason, amount, status,
                            risk_flags, decision_reason, created_at)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                        (refund_id, order_id, reason, order["amount"],
                         decision["status"], json.dumps(decision["risk_flags"]),
                         decision["decision_reason"], created_at),
                    )
                    conn.execute(
                        """INSERT INTO audit_events
                           (refund_id, event_type, details, created_at)
                           VALUES (?, ?, ?, ?)""",
                        (refund_id, "refund_evaluated",
                         json.dumps(decision), created_at),
                    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize_db()
    yield


app = FastAPI(
    title="ReturnGuard API",
    description="Policy-governed refund operations demo. Rules decide, "
                "the model only explains, no money moves.",
    version="0.2.0",
    lifespan=lifespan,
)


class RequestLoggingMiddleware:
    """Pure ASGI logging middleware.

    BaseHTTPMiddleware breaks FileResponse streaming in this stack,
    so logging wraps the ASGI app directly instead.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = dict(scope.get("headers") or [])
        request_id = headers.get(b"x-request-id", b"").decode() or uuid4().hex[:12]
        started = time.perf_counter()
        status = {"code": 500}

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                status["code"] = message["status"]
                message = dict(message)
                message["headers"] = list(message.get("headers") or []) + [
                    (b"x-request-id", request_id.encode())
                ]
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception:
            latency_ms = round((time.perf_counter() - started) * 1000, 1)
            logger.exception(
                "request_id=%s method=%s path=%s status=500 latency_ms=%s "
                "error_category=unhandled",
                request_id, scope.get("method"), scope.get("path"), latency_ms,
            )
            raise
        latency_ms = round((time.perf_counter() - started) * 1000, 1)
        logger.info(
            "request_id=%s method=%s path=%s status=%s latency_ms=%s",
            request_id, scope.get("method"), scope.get("path"),
            status["code"], latency_ms,
        )


app.add_middleware(RequestLoggingMiddleware)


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
        "item is missing", "missing item", "missing from",
        "not in the package",
    )):
        flags.append("missing_delivery_verification")
    elif any(term in reason_text for term in (
        "damaged", "defective", "broken", "faulty", "expired",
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


@app.get("/", include_in_schema=False)
def root():
    """Serve the case-review workspace at the root for demo hosting."""
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api")
def api_info():
    return {"message": "ReturnGuard API", "docs": "/docs", "ui": "/ui",
            "health": "/health"}


@app.get("/ui", include_in_schema=False)
def dashboard():
    """Serve the ReturnGuard operations dashboard."""
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/health")
def health():
    try:
        with get_db() as conn:
            conn.execute("SELECT 1").fetchone()
        db_status = "ok"
    except Exception as exc:
        logger.error("Health check database failure: %s", type(exc).__name__)
        return JSONResponse(
            status_code=503,
            content={"status": "degraded", "service": "ReturnGuard",
                     "database": "error"},
        )
    return {
        "status": "ok",
        "service": "ReturnGuard",
        "database": db_status,
        "explanation_mode": configured_mode(),
        "money_transferred": False,
    }


@app.get("/evaluation")
def evaluation():
    """Return the latest local evaluation report summary, if present."""
    if not EVAL_REPORT_PATH.exists():
        return {"status": "not_run",
                "detail": "Run python eval/run_eval.py to generate a report."}
    report = json.loads(EVAL_REPORT_PATH.read_text())
    return {"status": "ok", **report}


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

    logger.info(
        "decision refund_id=%s order_id=%s outcome=%s flags=%s",
        refund_id, order["order_id"], decision["status"],
        ",".join(decision["risk_flags"]) or "none",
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
        logger.exception("Explain workflow failed error_category=workflow")
        raise HTTPException(status_code=500, detail="Explanation workflow failed") from exc

    logger.info(
        "explain order_id=%s outcome=%s explanation_mode=%s llm_model=%s",
        result["order"]["order_id"], result["decision"]["status"],
        result.get("explanation_mode", "template"), result.get("llm_model"),
    )
    return {
        "order_id": result["order"]["order_id"],
        "decision": result["decision"],
        "ai_explanation": result["ai_explanation"],
        "retrieved_policies": result["retrieved_policies"],
        "decision_source": "deterministic_demo_rules",
        "explanation_mode": result.get("explanation_mode", "template"),
        "llm_model": result.get("llm_model"),
        "money_transferred": False,
    }
