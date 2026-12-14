---
title: ReturnGuard
emoji: 🛡️
colorFrom: gray
colorTo: green
sdk: gradio
app_file: app.py
pinned: false
license: mit
short_description: Rules decide refunds. Gemini only explains.
---

# ReturnGuard

**Live demo:** <https://impawan10-returnguard.hf.space>
**Hugging Face Space:** <https://huggingface.co/spaces/impawan10/returnguard>

Try the simple customer refund flow in the live demo. Choose an order,
choose what went wrong, choose refund, replacement or wallet credit,
check and submit, then track the result. The reviewer workspace is
behind the Reviewer view toggle.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.143.2-009688?logo=fastapi&logoColor=white)
![Tests](https://img.shields.io/badge/tests-11%20passed-2EA44F)
![Eval](https://img.shields.io/badge/rule%20eval-50%2F50-2EA44F)

ReturnGuard is an explainable refund decision demo. Deterministic Python
rules decide the outcome. A language model, when configured, only explains
that outcome in plain words. It never approves a refund and never moves
money.

The live demo uses Gemini only to explain the decision in plain words,
with a deterministic template fallback if the hosted call fails or the
free quota ends. Locally it can also run with no LLM at all, or with
Ollama `qwen3:4b-q4_K_M`. The rules, retrieval and audit log are
identical in every mode.

## Screenshots

Customer flow, step 1, choose your order:

![Choose your order](screenshots/customer-step1-choose-order.png)

Customer flow, step 2, what went wrong:

![What went wrong](screenshots/customer-step2-what-went-wrong.png)

Refund result with tracking timeline:

![Refund approved result](screenshots/customer-result-approved.png)

Reviewer view with case queue, decision checks and policy evidence:

![Reviewer view](screenshots/reviewer-view-queue.png)

## What it does

- Evaluates refund requests against a 30-day window, refund history,
  a 5000 high-value threshold, and reason-based review rules.
- Retrieves the three most relevant synthetic policy passages with
  Sentence Transformers `all-MiniLM-L6-v2` on CPU, with a labelled
  keyword fallback if the embedding model cannot load.
- Orchestrates order lookup, rule evaluation, policy retrieval and
  explanation with LangGraph.
- Stores synthetic orders, refund evaluations and audit events in SQLite.
  Demo orders and five demo cases seed automatically into an empty
  database and reset cleanly on a fresh database file.
- Serves a simple customer refund flow first, modelled on Blinkit,
  Amazon and Swiggy/Zomato help flows: choose an order, choose what
  went wrong, add a note or photo preview, choose refund, replacement
  or wallet credit, check and submit, then track the result. The
  case-review workspace (queue, case detail, policy evidence, audit
  trail, decision checks) lives behind the Reviewer view toggle.
  Approve and Reject there are preview only and do not write to the
  database. Customer photos are previewed on device only in this demo
  and are not uploaded or stored.
- Structured logs with request IDs, latency, decision outcome and
  explanation mode. No secrets are logged.

## Architecture

```mermaid
flowchart TD
    UI[Customer refund flow and reviewer workspace] --> API[FastAPI]
    API --> Rules[Deterministic refund rules]
    Rules --> SQLite[(SQLite orders, refunds, audit)]
    API --> Graph[LangGraph workflow]
    Graph --> Lookup[Fetch order]
    Lookup --> Evaluate[Evaluate rules]
    Evaluate --> Retrieve[Retrieve top-3 policies]
    Retrieve --> Embed[MiniLM embeddings, CPU]
    Retrieve --> Explain[Explain decision]
    Explain --> Template[Template fallback, default]
    Explain -.optional.-> Hosted[Hosted LLM API via env vars]
    Explain -.optional.-> Ollama[Local Ollama qwen3:4b]
```

`POST /refunds` evaluates and stores a decision. `POST /ai/explain` runs
the LangGraph workflow and returns the decision, retrieved policies,
explanation, and the explanation mode actually used. Neither endpoint
processes a payment.

## Run with Docker (recommended for the demo)

No Ollama and no API key are needed. The container is CPU only and
defaults to template explanations.

```bash
docker build -t returnguard .
docker run --rm -p 8000:7860 returnguard
```

Or with Compose:

```bash
docker compose up --build
```

Open <http://127.0.0.1:8000> for the workspace and
<http://127.0.0.1:8000/docs> for the API documentation.

## Live demo on Hugging Face Spaces

Live demo: <https://impawan10-returnguard.hf.space>
Space: <https://huggingface.co/spaces/impawan10/returnguard>

The Space runs free on Hugging Face. Docker and CPU Basic Spaces
required a paid plan at deploy time, so the live Space uses the free
Gradio ZeroGPU route. The root `app.py` registers the required GPU
probe and serves the same FastAPI customer flow at `/` on port 7860.
The `Dockerfile` is still included for local and Docker deployments.

Gemini explanation is configured through Space secrets and variables
only. No key is stored in this repository. If the hosted call fails,
the template fallback answers instead.

The SQLite database resets when the Space restarts. That is intentional
for a public demo with synthetic orders.

## Run locally without Docker

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8000
```

Optional local LLM explanations:

```bash
ollama pull qwen3:4b-q4_K_M
EXPLANATION_MODE=ollama python -m uvicorn app.main:app --port 8000
```

## Explanation modes

Set with `EXPLANATION_MODE`. See `.env.example`.

| Mode | Behaviour |
|---|---|
| `template` | Default. Deterministic template text. No LLM, no network. |
| `hosted` | OpenAI-compatible chat API using `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` from the environment. |
| `ollama` | Local Ollama using `OLLAMA_BASE_URL` and `OLLAMA_MODEL`. |
| `auto` | Hosted if a key is set, else Ollama if configured, else template. |

Any LLM failure falls back to the template. The response reports
`explanation_mode` and `llm_model` actually used, so a template answer is
never presented as model output. The local Ollama model and any hosted
model only word the explanation; the decision comes from the rules in
every mode, so benchmark claims about the rules do not depend on which
explanation mode a demo uses.

## API

```json
{
  "order_id": "ORD-1001",
  "reason": "I changed my mind about this purchase"
}
```

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/` | Customer refund flow, reviewer workspace behind toggle |
| GET | `/health` | Service, database and explanation-mode health |
| GET | `/orders` | Seeded demonstration orders |
| POST | `/refunds` | Evaluate and persist a deterministic decision, returns 201 |
| GET | `/refunds` | Persisted refund evaluations |
| GET | `/refunds/{refund_id}/audit` | Audit events for one evaluation |
| POST | `/ai/explain` | Decision, top-3 retrieved policies and explanation |
| GET | `/evaluation` | Latest rule evaluation report summary |
| GET | `/docs` | Interactive OpenAPI documentation |

Demo flow: open the customer flow, choose a demo order, choose what
went wrong, choose refund, replacement or wallet credit, check and
submit, then read the result and tracking timeline. Use **Reviewer
view** to see the same case in the queue with decision checks, policy
evidence and audit trail.

## Tests and evaluation

```bash
python -m pytest -v
python eval/run_eval.py
```

13 tests pass: 10 deterministic rule tests and 3 explanation-mode tests,
including hosted-failure fallback to template.

The evaluation set in `eval/scenarios.json` has 50 labelled scenarios
across eligible, outside-window, high-value, refund-history,
product-issue, missing-delivery, combined-flag and injection categories.
Latest local run: **50/50 passed, 100% rule accuracy**
(see `eval/report.md`). This evaluates the deterministic rules only.
LLM explanation quality is not evaluated, and no such score is claimed.

CI in `.github/workflows/ci.yml` runs pytest, the evaluation script,
and a Docker build on every push and pull request. It does not push
images anywhere.

## Security notes

- No real refunds, no payment provider, no real customer data. Orders
  and policies are synthetic.
- The LLM cannot change the decision, approve money, or call tools.
  Its output is display text only.
- API keys come from environment variables only and are never logged
  or committed. `.env` is gitignored.
- Customer reason text is treated as data. Injection attempts in the
  reason cannot change rule outcomes, and the eval set covers this.
- There is no authentication. Do not expose this demo with real data.

## Limitations

- Educational portfolio prototype, not a production refund platform.
- Synthetic policies are not merchant terms or legal advice.
- Approve and Reject in the UI are preview only.
- SQLite in `/tmp` resets on restart in container deployments.
- Hosted or local LLM wording can be inaccurate. The deterministic
  decision, flags and retrieved policy are the source of truth.
- No persistent policy versioning, reviewer accounts, or production
  monitoring.

## Author

**Pawan**

ReturnGuard is an AI engineering portfolio project exploring explainable
decision systems, semantic retrieval, and safe LLM boundaries.
