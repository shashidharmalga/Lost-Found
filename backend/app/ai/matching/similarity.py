import numpy as np


def cosine_similarity(vec_a: list[float] | np.ndarray, vec_b: list[float] | np.ndarray) -> float:
    a = np.asarray(vec_a, dtype=np.float32)
    b = np.asarray(vec_b, dtype=np.float32)
    norm_a = float(np.linalg.norm(a))
    norm_b = float(np.linalg.norm(b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    sim = float(np.dot(a, b) / (norm_a * norm_b))
    return max(-1.0, min(1.0, sim))


def similarity_to_percent(sim: float) -> float:
    """Convert cosine similarity to a 0-100 score (clamping negative cosine to 0)."""
    return round(max(0.0, min(1.0, sim)) * 100.0, 2)


def max_pairwise_image_similarity_score(
    embeddings_a: list[list[float]],
    embeddings_b: list[list[float]],
) -> float | None:
    if not embeddings_a or not embeddings_b:
        return None
    best = 0.0
    for ea in embeddings_a:
        for eb in embeddings_b:
            best = max(best, similarity_to_percent(cosine_similarity(ea, eb)))
    return best
