# ReturnGuard — AI-Powered Refund Decision System

ReturnGuard is a local AI-assisted refund decision prototype built with Python, FastAPI, LangGraph, semantic search, and a locally hosted language model.

The project demonstrates how refund eligibility rules and company policy retrieval can work together to produce explainable refund decisions.

## Features

- **Rule-based decisions:** Evaluates refund requests using purchase age, order value, refund history, and the reason provided.
- **Policy retrieval:** Uses Sentence Transformers to retrieve relevant policy passages through semantic similarity.
- **LangGraph workflow:** Organizes order lookup, decision evaluation, policy retrieval, and explanation generation into a graph.
- **Local AI explanations:** Uses an Ollama-hosted Qwen model to generate natural-language explanations without a paid LLM API.
- **REST API:** Exposes functionality through FastAPI.
- **Audit information:** Provides refund decision records and audit endpoints.
- **Automated tests:** Includes pytest tests for the decision rules.

## Technology Stack

- Python
- FastAPI and Uvicorn
- LangGraph
- Sentence Transformers
- Ollama and Qwen
- SQLite
- pytest

## Architecture

```text
Client
  |
  v
FastAPI
  |
  v
LangGraph Workflow
  |
  +--> Fetch Order from SQLite
  |
  +--> Evaluate Deterministic Rules
  |
  +--> Retrieve Relevant Policies
  |
  +--> Generate Explanation with Local Qwen
  |
  v
Explainable API Response
```

The decision rules determine the outcome. The language model explains the result; it is not the authority for approving a refund.

## Prerequisites

- Python 3.11 or another Python version compatible with the listed dependencies
- Git
- Ollama
- Enough memory and disk space for the embedding model and local language model

## Installation

### 1. Clone the repository

```bash
git clone <YOUR_GITHUB_REPOSITORY_URL>
cd returnguard
```

Replace the placeholder with your repository URL after publishing the project.

### 2. Create and activate a virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
python -m pip install -r requirements.txt
```

### 4. Set up Ollama

Install Ollama using its official installation instructions:

https://ollama.com/download

Start Ollama if it is not already running, then download the model:

```bash
ollama pull qwen3:4b-q4_K_M
```

The application expects Ollama to be available locally at:

```text
http://localhost:11434
```

The embedding model used by Sentence Transformers may download automatically on its first run. An internet connection is required for initial model downloads.

### 5. Start the API

From the project directory, run:

```bash
python -m uvicorn app.main:app --reload
```

Open the interactive API documentation:

http://127.0.0.1:8000/docs

## API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/` | Root endpoint |
| GET | `/health` | Health check |
| GET | `/orders` | Retrieve orders |
| POST | `/refunds` | Submit a refund request |
| GET | `/refunds` | Retrieve refund records |
| GET | `/refunds/{refund_id}/audit` | Inspect a refund audit record |
| POST | `/ai/explain` | Generate an AI-assisted decision explanation |

Use `/docs` to inspect the exact request schemas and try the endpoints interactively.

## Example Workflow

1. Submit a refund request for an existing order.
2. The system evaluates the request using deterministic rules.
3. Relevant policy passages are retrieved semantically.
4. LangGraph coordinates the workflow.
5. Ollama generates a natural-language explanation.
6. The API returns the decision, explanation, and retrieved policy context.

The application includes synthetic demonstration orders and policies. Outcomes depend on the request details and configured rules.

## Running Tests

Activate the virtual environment and run:

```bash
python -m pytest -v
```

The current test suite contains eight tests for the refund decision rules.

## Limitations and Responsible Use

- This is an educational portfolio prototype, not a production refund platform.
- No money is transferred and no real refund is issued.
- The policy documents and sample orders are synthetic.
- Refund decisions use demonstration rules and are not legal, financial, or merchant-specific advice.
- The local language model may generate inaccurate explanations; verify them against the actual decision and retrieved policies.
- Authentication, authorization, production monitoring, and deployment hardening would be needed before real-world use.

## Future Improvements

- Add a frontend dashboard for refund review.
- Improve audit logging and policy versioning.
- Add role-based access control.
- Expand automated tests for API endpoints and edge cases.
- Add evaluation of retrieval quality and generated explanations.
- Containerize the application for reproducible deployment.

## Author

**Pawan**

Built as an AI engineering portfolio project to explore explainable decision systems, local LLMs, semantic retrieval, and workflow orchestration.
