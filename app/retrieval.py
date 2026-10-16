
"""Local semantic retrieval for ReturnGuard demo policies."""

from functools import lru_cache

from sentence_transformers import SentenceTransformer, util

from app.policies import DEMO_POLICIES

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"


@lru_cache(maxsize=1)
def load_model():
    """Load the embedding model once and reuse it."""
    return SentenceTransformer(MODEL_NAME, device="cpu")


@lru_cache(maxsize=1)
def load_policy_embeddings():
    """Embed all policy passages once per process."""
    model = load_model()
    texts = [policy["text"] for policy in DEMO_POLICIES]
    return model.encode(
        texts,
        convert_to_tensor=True,
        normalize_embeddings=True,
    )


def retrieve_policies(question: str, top_k: int = 3):
    """Return the most relevant demo policy passages."""
    question = question.strip()
    if not question:
        return []

    model = load_model()
    policy_embeddings = load_policy_embeddings()

    question_embedding = model.encode(
        question,
        convert_to_tensor=True,
        normalize_embeddings=True,
    )

    scores = util.cos_sim(question_embedding, policy_embeddings)[0]
    count = min(max(top_k, 1), len(DEMO_POLICIES))
    top_results = scores.topk(k=count)

    results = []
    for score, index in zip(
        top_results.values.tolist(),
        top_results.indices.tolist(),
    ):
        policy = DEMO_POLICIES[index]
        results.append(
            {
                "id": policy["id"],
                "topic": policy["topic"],
                "text": policy["text"],
                "similarity": round(float(score), 4),
            }
        )

    return results
