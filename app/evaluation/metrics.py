from collections import Counter
from math import log2
import re

_ARTICLES = frozenset({"a", "an", "the"})


def normalize_tokens(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    return [t for t in tokens if t not in _ARTICLES]


def compute_retrieval_metrics(retrieved_ids: list[str], expected_ids: list[str]) -> dict[str, float]:
    """Computes Recall@1/5/10, Precision@5, HitRate@5, MRR, and NDCG@10 for ranked unique IDs."""
    deduped = list(dict.fromkeys(x for x in retrieved_ids if x))
    expected_set = set(x for x in expected_ids if x)
    if not expected_set:
        return {}

    def recall_at(k: int) -> float:
        top = set(deduped[:k])
        return len(top & expected_set) / len(expected_set)

    top5 = deduped[:5]
    hits_5 = sum(1 for x in top5 if x in expected_set)
    prec_5 = hits_5 / 5.0
    hit_5 = 1.0 if hits_5 > 0 else 0.0

    mrr = 0.0
    for rank, doc_id in enumerate(deduped, start=1):
        if doc_id in expected_set:
            mrr = 1.0 / rank
            break

    dcg = 0.0
    for rank, doc_id in enumerate(deduped[:10], start=1):
        if doc_id in expected_set:
            dcg += 1.0 / log2(rank + 1)
    ideal_hits = min(len(expected_set), 10)
    idcg = sum(1.0 / log2(r + 1) for r in range(1, ideal_hits + 1))
    ndcg_10 = dcg / idcg if idcg > 0 else 0.0

    return {
        "recall_at_1": recall_at(1),
        "recall_at_5": recall_at(5),
        "recall_at_10": recall_at(10),
        "precision_at_5": prec_5,
        "hit_rate_at_5": hit_5,
        "mrr": mrr,
        "ndcg_at_10": ndcg_10,
    }


def rouge_1_f1(prediction: str, reference: str) -> float:
    pred_toks = normalize_tokens(prediction)
    ref_toks = normalize_tokens(reference)
    if not pred_toks or not ref_toks:
        return 0.0
    overlap = sum((Counter(pred_toks) & Counter(ref_toks)).values())
    if overlap == 0:
        return 0.0
    prec = overlap / len(pred_toks)
    rec = overlap / len(ref_toks)
    return (2 * prec * rec) / (prec + rec)


def rouge_l_f1(prediction: str, reference: str) -> float:
    a = normalize_tokens(prediction)[:400]
    b = normalize_tokens(reference)[:400]
    if not a or not b:
        return 0.0
    m, n = len(a), len(b)
    dp = [0] * (n + 1)
    for i in range(1, m + 1):
        prev = 0
        for j in range(1, n + 1):
            temp = dp[j]
            if a[i - 1] == b[j - 1]:
                dp[j] = prev + 1
            else:
                dp[j] = max(dp[j], dp[j - 1])
            prev = temp
    lcs = dp[n]
    if lcs == 0:
        return 0.0
    prec = lcs / m
    rec = lcs / n
    return (2 * prec * rec) / (prec + rec)


def fact_completeness(prediction: str, answer_facts: list[str], gold_answer: str = "") -> float:
    """Measures fraction of expected key facts covered in the predicted answer."""
    if not answer_facts:
        return rouge_1_f1(prediction, gold_answer) if gold_answer else 1.0
    pred_norm = prediction.lower()
    pred_toks = set(normalize_tokens(prediction))
    covered = 0.0
    for fact in answer_facts:
        f_clean = fact.strip().lower()
        if not f_clean:
            continue
        if f_clean in pred_norm:
            covered += 1.0
            continue
        f_toks = set(normalize_tokens(f_clean))
        if f_toks:
            ratio = len(f_toks & pred_toks) / len(f_toks)
            if ratio >= 0.65:
                covered += 1.0
            elif ratio >= 0.4:
                covered += 0.5
    return min(1.0, covered / len(answer_facts))


def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    na = sum(a * a for a in vec_a) ** 0.5
    nb = sum(b * b for b in vec_b) ** 0.5
    if na == 0.0 or nb == 0.0:
        return 0.0
    return max(0.0, min(1.0, dot / (na * nb)))
