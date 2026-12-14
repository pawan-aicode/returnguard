"""Semantic retrieval for ReturnGuard demo policies.

Primary path: Sentence Transformers all-MiniLM-L6-v2 on CPU, top-3.
Fallback path: keyword overlap scoring, used when RETRIEVAL_MODE=keyword
or when the embedding model cannot be loaded (for example no network on
first run). The fallback keeps the demo working and is labelled in the
result so it is never presented as semantic search.
"""

import logging
import os
import re
from functools import lru_cache

from app.policies import DEMO_POLICIES

logger = logging.getLogger("returnguard.retrieval")

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"


@lru_cache(maxsize=1)
def _load_model():
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(MODEL_NAME, device="cpu")


@lru_cache(maxsize=1)
def _load_policy_embeddings():
    model = _load_model()
    texts = [policy["text"] for policy in DEMO_POLICIES]
    return model.encode(texts, convert_to_tensor=True, normalize_embeddings=True)


def _semantic_retrieve(question, top_k):
    from sentence_transformers import util
    model = _load_model()
    policy_embeddings = _load_policy_embeddings()
    question_embedding = model.encode(question, convert_to_tensor=True, normalize_embeddings=True)
    scores = util.cos_sim(question_embedding, policy_embeddings)[0]
    count = min(max(top_k, 1), len(DEMO_POLICIES))
    top_results = scores.topk(k=count)
    results = []
    for score, index in zip(top_results.values.tolist(), top_results.indices.tolist()):
        policy = DEMO_POLICIES[index]
        results.append({"id": policy["id"], "topic": policy["topic"], "text": policy["text"],
                        "similarity": round(float(score), 4), "retrieval": "semantic_minilm"})
    return results


def _keyword_retrieve(question, top_k):
    words = set(re.findall(r"[a-z]+", question.lower()))
    scored = []
    for policy in DEMO_POLICIES:
        topic_words = set(re.findall(r"[a-z]+", policy["topic"].lower()))
        text_words = set(re.findall(r"[a-z]+", policy["text"].lower()))
        # Topic matches count triple so generic words cannot bury the
        # policy that actually matches the claim type.
        scored.append((3 * len(words & topic_words) + len(words & text_words), policy))
    scored.sort(key=lambda item: item[0], reverse=True)
    count = min(max(top_k, 1), len(DEMO_POLICIES))
    return [{"id": p["id"], "topic": p["topic"], "text": p["text"], "similarity": None,
             "retrieval": "keyword_fallback"} for _, p in scored[:count]]


def retrieve_policies(question: str, top_k: int = 3):
    """Return the most relevant demo policy passages, top-3 by default."""
    question = question.strip()
    if not question:
        return []
    if os.environ.get("RETRIEVAL_MODE", "auto").strip().lower() == "keyword":
        return _keyword_retrieve(question, top_k)
    try:
        return _semantic_retrieve(question, top_k)
    except Exception as exc:
        logger.warning("Semantic retrieval unavailable (%s: %s), using keyword fallback",
                       type(exc).__name__, exc)
        return _keyword_retrieve(question, top_k)
