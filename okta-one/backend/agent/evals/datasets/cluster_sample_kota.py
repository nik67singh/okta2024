"""
Cluster + MMR-sample N representative questions from a raw Kota Q&A export.

Pipeline (all numpy + the repo's local fastembed service — no sklearn, which
matters on this Python 3.14 venv):

  1. Load sheet 1; keep rows with a non-empty question.
  2. Dedup: exact (normalized text) then near-duplicate (cosine > threshold).
  3. Embed questions (fastembed all-MiniLM-L6-v2, 384-d) and L2-normalize.
  4. KMeans (k-means++ init, Lloyd iters, restarts, fixed seed) into K clusters.
  5. Allocate N picks across clusters proportional to size (floor 1, cap size).
  6. MMR within each cluster (relevance = cosine to centroid, diversity penalty
     = max cosine to already-selected) → representative-yet-diverse picks.
  7. c-TF-IDF-style top keywords per cluster for human inspection.

Output xlsx with two sheets: `Sampled_500` (the picks + cluster_id, keywords,
representativeness, mmr_rank) and `Cluster_Summary`.  Deterministic for a fixed
--seed.  The output feeds the existing country + agent-answer pipeline
(generate_semantic_from_xlsx --country-only, then run_semantic_through_agent).

Usage:
    python -m evals.datasets.cluster_sample_kota --input "/Users/.../Kota - Q_A (1).xlsx"
    python -m evals.datasets.cluster_sample_kota --input <xlsx> --n 50 --k 10   # quick sanity
"""
import argparse
import re
import sys
from collections import Counter
from pathlib import Path

# ── Resolve agent/ dir, load env, make package importable ───────────────────
_agent_dir = Path(__file__).resolve().parents[2]
_env_path = _agent_dir / ".env"
if _env_path.exists():
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=_env_path, override=False)
if str(_agent_dir) not in sys.path:
    sys.path.insert(0, str(_agent_dir))

import numpy as np
import openpyxl

QUESTION_COL = "question"
ANSWER_COL = "answer"

# Minimal stopword set for cluster keyword labelling (English filler + helpdesk
# boilerplate + interrogatives that aren't topical).
_STOP = set(
    "the a an and or of to in for on with my me i you it is are was were be been "
    "this that these those how do does did can could would should will what when "
    "where who why which there here have has had get got need want help please "
    "from at by as if not no yes any some all your our their his her its into out "
    "up down about over under again then than so just also like via using use "
    "able am pm s t re ve ll d m o "
    # boilerplate / non-topical noise specific to this support-chat corpus
    "com https http www description kota hi hello hey thanks thank good give "
    "details please tell let know able im ive id need".split()
)


def _is_id_token(t: str) -> bool:
    """True for pure-numeric or hex-like ID tokens (log dumps, ticket IDs)."""
    if t.isdigit():
        return True
    if t.startswith("0x"):
        return True
    # mostly-digits alphanumerics like '0x59d1' / '1412340619abc' → treat as IDs
    digits = sum(c.isdigit() for c in t)
    return len(t) >= 6 and digits / len(t) > 0.5


# ── IO ──────────────────────────────────────────────────────────────────────
def _read_xlsx(path: Path) -> tuple[list[str], list[dict]]:
    """Return (fieldnames, rows-as-dicts) from the first sheet."""
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    ws = wb.worksheets[0]
    rows_iter = ws.iter_rows(values_only=True)
    header = [str(h).strip() if h is not None else "" for h in next(rows_iter)]
    fieldnames = [h for h in header if h]
    out: list[dict] = []
    for raw in rows_iter:
        if raw is None or all(c is None for c in raw):
            continue
        row = {}
        for i, h in enumerate(header):
            if not h:
                continue
            v = raw[i] if i < len(raw) else None
            row[h] = "" if v is None else str(v).strip()
        out.append(row)
    return fieldnames, out


# ── Embeddings ───────────────────────────────────────────────────────────────
def _l2norm(X: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(X, axis=1, keepdims=True)
    n[n == 0] = 1.0
    return X / n


def _embed(texts: list[str], embedder: str) -> np.ndarray:
    """Return L2-normalized embeddings (n, d)."""
    capped = [t[:512] for t in texts]
    if embedder == "titan":
        from evals.evaluators.semantic import _embed_batch
        X = np.array(_embed_batch(capped), dtype=np.float32)
    else:
        from agent_core.core.embeddings import get_embedding_service
        svc = get_embedding_service()
        X = np.asarray(svc.encode_batch(capped), dtype=np.float32)
    return _l2norm(X)


# ── Dedup ─────────────────────────────────────────────────────────────────────
def _norm_text(s: str) -> str:
    return re.sub(r"\s+", " ", s.lower()).strip()


def _exact_dedup(rows: list[dict]) -> list[dict]:
    seen: set[str] = set()
    out = []
    for r in rows:
        key = _norm_text(r.get(QUESTION_COL, ""))
        if key and key not in seen:
            seen.add(key)
            out.append(r)
    return out


def _near_dup_mask(X: np.ndarray, threshold: float) -> np.ndarray:
    """Greedy: keep a row unless its max cosine to an already-kept row > threshold."""
    n = X.shape[0]
    keep = np.ones(n, dtype=bool)
    kept_idx: list[int] = []
    block = 1024
    kept_mat = np.empty((0, X.shape[1]), dtype=X.dtype)
    for i in range(n):
        if kept_mat.shape[0]:
            sims = kept_mat @ X[i]
            if sims.max() > threshold:
                keep[i] = False
                continue
        kept_idx.append(i)
        kept_mat = X[kept_idx]
    return keep


# ── KMeans (pure numpy) ───────────────────────────────────────────────────────
def _assign(X: np.ndarray, C: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    # squared euclidean dist via -2 X·Cᵀ + ‖C‖²  (‖X‖²=1 constant, drop it)
    d = -2.0 * (X @ C.T) + np.sum(C * C, axis=1)[None, :]
    labels = np.argmin(d, axis=1)
    return labels, d


def _kmeanspp_init(X: np.ndarray, k: int, rng: np.random.Generator) -> np.ndarray:
    n = X.shape[0]
    first = rng.integers(n)
    centers = [X[first]]
    closest = 1.0 - (X @ centers[0])  # 1 - cosine ≈ proportional to dist²
    closest = np.maximum(closest, 0)
    for _ in range(1, k):
        probs = closest / closest.sum() if closest.sum() > 0 else None
        idx = rng.choice(n, p=probs)
        centers.append(X[idx])
        d = 1.0 - (X @ centers[-1])
        closest = np.minimum(closest, np.maximum(d, 0))
    return np.array(centers)


def _kmeans(X: np.ndarray, k: int, rng: np.random.Generator,
            iters: int = 60, restarts: int = 4):
    best = None
    n = X.shape[0]
    for _ in range(restarts):
        C = _kmeanspp_init(X, k, rng)
        labels = np.zeros(n, dtype=int)
        for _ in range(iters):
            new_labels, _d = _assign(X, C)
            if np.array_equal(new_labels, labels):
                labels = new_labels
                break
            labels = new_labels
            for c in range(k):
                members = X[labels == c]
                if len(members):
                    C[c] = members.mean(axis=0)
                else:  # reseed empty cluster to a random point
                    C[c] = X[rng.integers(n)]
        C = _l2norm(C)
        _, d = _assign(X, C)
        inertia = float(d[np.arange(n), labels].sum())
        if best is None or inertia < best[0]:
            best = (inertia, labels.copy(), C.copy())
    return best[1], best[2]


# ── Allocation ────────────────────────────────────────────────────────────────
def _allocate(sizes: np.ndarray, n: int) -> np.ndarray:
    """Proportional-with-floor allocation of n picks across clusters, cap ≤ size.

    Largest-remainder method: floor(raw) with a floor of 1 per non-empty cluster
    and a cap of the cluster's size, then distribute the leftover ±deficit one at
    a time across clusters in remainder order (cycling, skipping clusters with no
    room), so no single cluster absorbs the whole rounding adjustment.
    """
    if n >= int(sizes.sum()):
        return sizes.copy()
    raw = n * sizes / sizes.sum()
    rem = raw - np.floor(raw)
    alloc = np.clip(np.floor(raw).astype(int), 1, sizes)

    diff = n - int(alloc.sum())
    if diff > 0:  # need to add: clusters with most room/highest remainder first
        order = sorted(range(len(sizes)), key=lambda c: -rem[c])
        while diff > 0:
            progressed = False
            for c in order:
                if diff == 0:
                    break
                if alloc[c] < sizes[c]:
                    alloc[c] += 1; diff -= 1; progressed = True
            if not progressed:
                break  # no capacity anywhere
    elif diff < 0:  # over-allocated by the floor-of-1 bumps: remove from smallest remainder
        order = sorted(range(len(sizes)), key=lambda c: rem[c])
        while diff < 0:
            progressed = False
            for c in order:
                if diff == 0:
                    break
                if alloc[c] > 1:
                    alloc[c] -= 1; diff += 1; progressed = True
            if not progressed:
                break
    return alloc


# ── MMR within a cluster ──────────────────────────────────────────────────────
def _mmr(members: np.ndarray, X: np.ndarray, centroid: np.ndarray,
         pick: int, lam: float) -> list[int]:
    """Return selected global indices (ordered) for one cluster."""
    if pick >= len(members):
        # take all, ordered by representativeness
        rel_all = X[members] @ centroid
        return list(members[np.argsort(-rel_all)])
    rel = X[members] @ centroid                      # (m,) cosine to centroid
    S = X[members] @ X[members].T                     # (m, m) pairwise cosine
    selected_local = [int(np.argmax(rel))]
    while len(selected_local) < pick:
        max_sim = S[:, selected_local].max(axis=1)    # diversity penalty
        score = lam * rel - (1.0 - lam) * max_sim
        score[selected_local] = -np.inf
        selected_local.append(int(np.argmax(score)))
    return [int(members[i]) for i in selected_local]


# ── Cluster keyword labels (c-TF-IDF-ish) ─────────────────────────────────────
def _tokenize(s: str) -> list[str]:
    toks = re.findall(r"[a-z0-9]+", s.lower())
    return [t for t in toks if len(t) >= 3 and t not in _STOP and not _is_id_token(t)]


def _cluster_keywords(questions: list[str], labels: np.ndarray, k: int,
                      topn: int = 5) -> dict[int, list[str]]:
    toks_per_doc = [_tokenize(q) for q in questions]
    df = Counter()                                    # docs containing term
    for toks in toks_per_doc:
        df.update(set(toks))
    n_docs = len(questions)
    out: dict[int, list[str]] = {}
    for c in range(k):
        tf = Counter()
        for i in np.where(labels == c)[0]:
            tf.update(toks_per_doc[i])
        scored = {
            t: cnt * np.log(n_docs / (1 + df[t]))
            for t, cnt in tf.items()
        }
        top = sorted(scored.items(), key=lambda kv: -kv[1])[:topn]
        out[c] = [t for t, _ in top]
    return out


# ── Silhouette (sampled, cosine) ──────────────────────────────────────────────
def _silhouette(X: np.ndarray, labels: np.ndarray, k: int,
                rng: np.random.Generator, sample: int = 1500) -> float:
    n = X.shape[0]
    idx = np.arange(n) if n <= sample else rng.choice(n, size=sample, replace=False)
    sims = X[idx] @ X.T                                # (m, n) cosine
    dist = 1.0 - sims
    scores = []
    for r, i in enumerate(idx):
        ci = labels[i]
        a = b = None
        for c in range(k):
            mask = labels == c
            if c == ci:
                mask = mask.copy(); mask[i] = False
                if mask.sum() == 0:
                    continue
                a = dist[r, mask].mean()
            else:
                if mask.sum() == 0:
                    continue
                m = dist[r, mask].mean()
                b = m if b is None else min(b, m)
        if a is None or b is None:
            continue
        scores.append((b - a) / max(a, b))
    return float(np.mean(scores)) if scores else 0.0


# ── Orchestration ─────────────────────────────────────────────────────────────
def run(input_path: Path, output_path: Path, n: int, k: int,
        dedup_threshold: float, mmr_lambda: float, seed: int, embedder: str):
    if not input_path.exists():
        print(f"Input not found: {input_path}"); sys.exit(1)

    rng = np.random.default_rng(seed)
    fieldnames, rows = _read_xlsx(input_path)
    if QUESTION_COL not in fieldnames:
        print(f"'{QUESTION_COL}' not in columns: {fieldnames}"); sys.exit(1)
    rows = [r for r in rows if (r.get(QUESTION_COL) or "").strip()]
    print(f"Loaded {len(rows)} rows with a non-empty question.", flush=True)

    rows = _exact_dedup(rows)
    print(f"After exact dedup: {len(rows)}", flush=True)

    questions = [r[QUESTION_COL] for r in rows]
    print(f"Embedding {len(questions)} questions via {embedder}...", flush=True)
    X = _embed(questions, embedder)

    keep = _near_dup_mask(X, dedup_threshold)
    rows = [r for r, kp in zip(rows, keep) if kp]
    X = X[keep]
    questions = [r[QUESTION_COL] for r in rows]
    N = len(rows)
    print(f"After near-dup (cos>{dedup_threshold}): {N}", flush=True)

    k = min(k, N)
    print(f"KMeans k={k} (seed={seed})...", flush=True)
    labels, centroids = _kmeans(X, k, rng)
    sizes = np.array([int((labels == c).sum()) for c in range(k)])

    sil = _silhouette(X, labels, k, rng)
    print(f"Mean silhouette (sampled): {sil:.4f}", flush=True)

    alloc = _allocate(sizes, min(n, N))
    print(f"Allocating {int(alloc.sum())} picks across {k} clusters "
          f"(sizes min/med/max = {sizes.min()}/{int(np.median(sizes))}/{sizes.max()}).",
          flush=True)

    keywords = _cluster_keywords(questions, labels, k)

    # MMR pick per cluster; record rank + representativeness.
    selected: list[dict] = []
    for c in range(k):
        members = np.where(labels == c)[0]
        picks = _mmr(members, X, centroids[c], int(alloc[c]), mmr_lambda)
        rel = (X[picks] @ centroids[c])
        for rank, (gi, rep) in enumerate(zip(picks, rel)):
            row = dict(rows[gi])
            row["cluster_id"] = c
            row["cluster_keywords"] = ", ".join(keywords[c])
            row["representativeness"] = round(float(rep), 4)
            row["mmr_rank"] = rank
            selected.append(row)

    selected.sort(key=lambda r: (r["cluster_id"], r["mmr_rank"]))
    print(f"Selected {len(selected)} rows total.", flush=True)

    _write_xlsx(output_path, fieldnames, selected, labels, sizes, alloc, keywords,
                questions, X, centroids, rows, k)
    print(f"\nDone! Wrote {len(selected)} rows to {output_path}", flush=True)

    # Cluster quality table to stdout.
    print("\ncluster  size  picks  keywords", flush=True)
    for c in sorted(range(k), key=lambda c: -sizes[c]):
        print(f"  {c:>3}  {sizes[c]:>5}  {int(alloc[c]):>4}   {', '.join(keywords[c])}",
              flush=True)


def _write_xlsx(output_path, fieldnames, selected, labels, sizes, alloc,
                keywords, questions, X, centroids, rows, k):
    out_cols = list(fieldnames) + [
        "cluster_id", "cluster_keywords", "representativeness", "mmr_rank"
    ]
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Sampled_500"
    ws.append(out_cols)
    for r in selected:
        ws.append([r.get(col, "") for col in out_cols])

    ws2 = wb.create_sheet("Cluster_Summary")
    ws2.append(["cluster_id", "size", "n_selected", "top_keywords", "exemplar_question"])
    for c in range(k):
        members = np.where(labels == c)[0]
        rel = X[members] @ centroids[c]
        exemplar = questions[int(members[int(np.argmax(rel))])] if len(members) else ""
        ws2.append([c, int(sizes[c]), int(alloc[c]),
                    ", ".join(keywords[c]), exemplar[:300]])
    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output_path)


def main():
    p = argparse.ArgumentParser(description="Cluster + MMR-sample representative Kota questions.")
    p.add_argument("--input", required=True, help="Input .xlsx path (raw Kota Q&A export)")
    p.add_argument("--output", default="", help="Output .xlsx (default: docs/Kota_Clustered_<n>.xlsx)")
    p.add_argument("--n", type=int, default=500, help="Number of questions to select (default 500)")
    p.add_argument("--k", type=int, default=50, help="Number of clusters (default 50)")
    p.add_argument("--dedup-threshold", type=float, default=0.97, help="Near-dup cosine cutoff")
    p.add_argument("--mmr-lambda", type=float, default=0.5, help="MMR relevance/diversity tradeoff")
    p.add_argument("--seed", type=int, default=42, help="Random seed (reproducibility)")
    p.add_argument("--embedder", choices=["fastembed", "titan"], default="fastembed")
    args = p.parse_args()

    input_path = Path(args.input).resolve()
    if args.output:
        output_path = Path(args.output).resolve()
    else:
        output_path = _agent_dir / "docs" / f"Kota_Clustered_{args.n}.xlsx"

    run(input_path, output_path, args.n, args.k, args.dedup_threshold,
        args.mmr_lambda, args.seed, args.embedder)


if __name__ == "__main__":
    main()
