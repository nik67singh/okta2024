"""
Deterministic, LLM-free IR metrics for kendra-mcp-v2 retrieval evaluation.

Each function accepts:
  - results: list of dicts from advanced_rag_query()["result"]
      Each has keys: uri, confidence (str), relevance_score (float), text, ...
  - relevant_uris: list[str] from the golden dataset entry
  - reference_passages: list[str] from the golden dataset entry (for chunk_coverage)

Confidence strings map to floats per DocumentUtils._get_score_confidence_value():
  VERY_HIGH=1.0, HIGH=0.75, MEDIUM=0.50, LOW=0.25, NOT_AVAILABLE=0.0
"""
import re
import math


_CONFIDENCE_VALUES = {
    "VERY_HIGH": 1.0,
    "HIGH": 0.75,
    "MEDIUM": 0.50,
    "LOW": 0.25,
    "NOT_AVAILABLE": 0.0,
}


def _tokenize(text: str) -> list[str]:
    return re.findall(r"\b[a-z0-9]+\b", text.lower())


def _uri_relevance(results: list[dict], relevant_uris: list[str]) -> list[int]:
    """Return binary relevance labels (1/0) for each result, in order."""
    rel_patterns = [(u or "").lower() for u in relevant_uris if u]
    return [
        1
        if any(pattern in (r.get("uri") or "").lower() for pattern in rel_patterns)
        else 0
        for r in results
    ]



def precision_at_k(results: list[dict], relevant_uris: list[str], k: int = 5) -> float:
    """Fraction of top-K results that are relevant."""
    if not results or k == 0:
        return 0.0
    labels = _uri_relevance(results[:k], relevant_uris)
    return sum(labels) / len(labels)


def recall_at_k(results: list[dict], relevant_uris: list[str], k: int = 5) -> float:
    """Fraction of all relevant docs that appear in the top K results."""
    if not relevant_uris:
        return 1.0
    labels = _uri_relevance(results[:k], relevant_uris)
    return sum(labels) / len(relevant_uris)


def ndcg_at_k(results: list[dict], relevant_uris: list[str], k: int = 5) -> float:
    """Normalised Discounted Cumulative Gain at K."""
    if not results or not relevant_uris:
        return 0.0
    labels = _uri_relevance(results[:k], relevant_uris)

    dcg = sum(rel / math.log2(i + 2) for i, rel in enumerate(labels))

    ideal_relevant = min(len(relevant_uris), k)
    ideal = [1] * ideal_relevant
    idcg = sum(rel / math.log2(i + 2) for i, rel in enumerate(ideal))

    return dcg / idcg if idcg > 0 else 0.0


def mrr(results: list[dict], relevant_uris: list[str]) -> float:
    """Mean Reciprocal Rank — reciprocal position of the first relevant result."""
    labels = _uri_relevance(results, relevant_uris)
    for i, rel in enumerate(labels):
        if rel:
            return 1.0 / (i + 1)
    return 0.0


def chunk_coverage(results: list[dict], reference_passages: list[str]) -> float:
    """
    Token-level recall of reference_passages against all returned chunk text.

    For each passage, compute the fraction of its tokens that appear in the
    union of returned chunk text. Return the mean across passages.
    """
    if not reference_passages:
        return 1.0
    if not results:
        return 0.0

    chunk_tokens = set(_tokenize(" ".join(r.get("text") or "" for r in results)))

    scores = []
    for passage in reference_passages:
        passage_tokens = _tokenize(passage)
        if not passage_tokens:
            continue
        hit = sum(1 for t in passage_tokens if t in chunk_tokens)
        scores.append(hit / len(passage_tokens))

    return sum(scores) / len(scores) if scores else 1.0


def spearman_confidence_calibration(
    results: list[dict], relevant_uris: list[str]
) -> float:
    """
    Spearman rank correlation between confidence_score and binary relevance.

    Returns a value in [-1, 1]. Positive means higher-confidence docs tend to
    be relevant; 0 means no correlation; negative means miscalibrated.
    Returns 0.0 when there is no variance in either variable.
    """
    if len(results) < 2:
        return 0.0

    rel_labels = _uri_relevance(results, relevant_uris)
    conf_scores = [_CONFIDENCE_VALUES.get(r.get("confidence", "NOT_AVAILABLE"), 0.0) for r in results]

    def _rank(values: list[float]) -> list[float]:
        indexed = sorted(enumerate(values), key=lambda x: x[1])
        ranks = [0.0] * len(values)
        i = 0
        while i < len(indexed):
            j = i
            while j < len(indexed) - 1 and indexed[j + 1][1] == indexed[j][1]:
                j += 1
            avg_rank = (i + j) / 2 + 1
            for k in range(i, j + 1):
                ranks[indexed[k][0]] = avg_rank
            i = j + 1
        return ranks

    rank_conf = _rank(conf_scores)
    rank_rel = _rank(rel_labels)

    n = len(rank_conf)
    mean_c = sum(rank_conf) / n
    mean_r = sum(rank_rel) / n

    num = sum((rank_conf[i] - mean_c) * (rank_rel[i] - mean_r) for i in range(n))
    denom_c = math.sqrt(sum((rank_conf[i] - mean_c) ** 2 for i in range(n)))
    denom_r = math.sqrt(sum((rank_rel[i] - mean_r) ** 2 for i in range(n)))

    if denom_c == 0 or denom_r == 0:
        return 0.0
    return num / (denom_c * denom_r)


def compute_all_metrics(
    results: list[dict],
    relevant_uris: list[str],
    reference_passages: list[str],
    k: int = 5,
) -> dict[str, float]:
    """Convenience wrapper — returns all metrics in a single dict."""
    return {
        "precision_at_k": precision_at_k(results, relevant_uris, k),
        "recall_at_k": recall_at_k(results, relevant_uris, k),
        "ndcg_at_k": ndcg_at_k(results, relevant_uris, k),
        "mrr": mrr(results, relevant_uris),
        "chunk_coverage": chunk_coverage(results, reference_passages),
        "confidence_calibration": spearman_confidence_calibration(results, relevant_uris),
        "k": k,
    }
