# ReturnGuard

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.143.2-009688?logo=fastapi&logoColor=white)
![Tests](https://img.shields.io/badge/tests-8%20passed-2EA44F)

ReturnGuard is an AI-assisted refund decision system prototype. It combines deterministic Python rules, semantic retrieval of refund policies, LangGraph workflow orchestration, and a locally hosted Qwen model to produce explainable decisions through a FastAPI API.

The decision rules control the outcome. The language model only explains that outcome and never authorizes a refund or transfers money.

## The Problem

Refund operations often need consistent rule application, relevant policy context, and an audit trail that a human reviewer can understand. ReturnGuard demonstrates those pieces in a small local-first system without connecting to payment providers or external customer data.

## Key Features

- Evaluates requests against a 30-day window, refund history, amount thresholds, and reason-based review rules.
- Retrieves the three most relevant synthetic policy passages with Sentence Transformers.
- Orchestrates order lookup, rule evaluation, policy retrieval, and explanation generation with LangGraph.
- Uses Ollama and `qwen3:4b-q4_K_M` for local natural-language explanations.
- Stores synthetic orders, refund evaluations, and audit events in SQLite.
- Exposes health, order, refund, audit, and AI explanation endpoints.
- Includes focused pytest coverage for the deterministic decision rules.

## Architecture

```mermaid
flowchart TD
    Client --> API[FastAPI]
    API --> Rules[Deterministic refund rules]
    Rules --> SQLite[(SQLite orders and audit data)]
    API --> Graph[LangGraph workflow]
    Graph --> Lookup[Fetch order]
    Lookup --> Evaluate[Evaluate rules]
    Evaluate --> Retrieve[Retrieve policy context]
    Retrieve --> Embed[Sentence Transformers]
    Retrieve --> Explain[Generate explanation]
    Explain --> Ollama[Ollama: qwen3:4b-q4_K_M]
    Explain --> Response[Decision and explanation response]
```

The `POST /refunds` path evaluates and stores a refund decision. The `POST /ai/explain` path runs the LangGraph workflow and returns the decision, retrieved policies, and local-model explanation; it does not process a payment.

## Technology Stack

| Component | Role |
|---|---|
| Python | Application and rule implementation |
| FastAPI | HTTP API and interactive OpenAPI documentation |
| Uvicorn | Local ASGI server |
| SQLite | Demonstration orders, refund records, and audit events |
| LangGraph | Explicit multi-step explanation workflow |
| Sentence Transformers | Semantic policy retrieval using `all-MiniLM-L6-v2` |
| Ollama | Local model runtime |
| Qwen | Natural-language explanation model: `qwen3:4b-q4_K_M` |
| pytest | Automated tests for decision rules |

## Linux Setup

### Prerequisites

- Python 3.12 (the current development environment uses Python 3.12.3)
- Git
- Ollama for the AI explanation endpoint
- Enough memory and disk space for the local models

### Install

```bash
git clone https://github.com/<your-github-username>/returnguard.git
cd returnguard
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Install Ollama using its official Linux instructions at <https://ollama.com/download>, ensure the Ollama service is running, and pull the exact model used by the application:

```bash
ollama pull qwen3:4b-q4_K_M
```

Ollama must be available at `http://localhost:11434`. The Sentence Transformers model may download automatically on the first AI explanation request, so initial setup requires network access.

### Start the API

```bash
source .venv/bin/activate
python -m uvicorn app.main:app --reload
```

Then open <http://127.0.0.1:8000/docs> for the interactive API documentation.

## API

The request schema for both POST endpoints is:

```json
{
  "order_id": "ORD-1001",
  "reason": "I changed my mind about this purchase"
}
```

`order_id` must be non-empty. `reason` must contain 5 to 1000 characters.

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/` | Return a welcome message and docs path |
| GET | `/health` | Return service and database health information |
| GET | `/orders` | List the seeded demonstration orders |
| POST | `/refunds` | Evaluate and persist a deterministic refund decision; returns `201` |
| GET | `/refunds` | List persisted refund evaluations |
| GET | `/refunds/{refund_id}/audit` | Return audit events for a saved evaluation |
| POST | `/ai/explain` | Run the LangGraph workflow and generate a local Qwen explanation |

Example deterministic evaluation:

```bash
curl -X POST http://127.0.0.1:8000/refunds \
  -H 'Content-Type: application/json' \
  -d '{"order_id":"ORD-1001","reason":"I changed my mind about this purchase"}'
```

Example AI explanation request:

```bash
curl -X POST http://127.0.0.1:8000/ai/explain \
  -H 'Content-Type: application/json' \
  -d '{"order_id":"ORD-1001","reason":"The parcel says delivered but I never received it"}'
```

The AI endpoint requires both Ollama and the embedding model to be available. For exact response fields and generated OpenAPI schemas, use `/docs` or `/openapi.json` while the API is running.

## Tests

```bash
source .venv/bin/activate
python -m pytest -v
```

The current suite contains eight tests covering the deterministic rules, including the return window, high-value requests, refund history, reason-based review, and ordinary eligible requests. It does not provide API integration tests or an evaluation of generated model explanations.

## Limitations and Future Work

- This is an educational portfolio prototype, not a production refund platform.
- Sample orders and policies are synthetic demonstrations, not merchant terms or legal advice.
- No real refunds are processed, no money is transferred, and no payment provider is connected.
- Authentication, authorization, persistent policy versioning, production monitoring, and deployment hardening are not implemented.
- The local model can produce inaccurate wording; the deterministic decision and retrieved policy context should be reviewed.
- Useful next steps include API integration tests, a reviewer dashboard, stronger audit controls, retrieval and explanation evaluation, and containerized deployment.

## Author

**Pawan**

ReturnGuard is an AI engineering portfolio project exploring explainable decision systems, local LLMs, semantic retrieval, and workflow orchestration.
