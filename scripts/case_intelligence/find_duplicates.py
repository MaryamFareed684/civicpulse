"""
CivicPulse - Member 2, Week 1
Turn report text into embeddings and find near-duplicate reports.

Two reports are called duplicates when BOTH are true:
  1. their text meaning is close   (cosine similarity >= --threshold)
  2. they are close on the map     (distance <= --radius-m metres)
Duplicates are then chained into clusters, and the clusters are compared with the
planted `duplicate_group` labels in the fixture file (see contracts.md section 11).

Examples
    python find_duplicates.py --backend gemini            # real test (needs LLM_API_KEY)
    python find_duplicates.py --backend gemini --sweep    # try many thresholds
    python find_duplicates.py --backend local             # free, runs on your laptop
    python find_duplicates.py --backend tfidf             # no AI, only to check the script itself
"""
import argparse, json, math, os, sys
from itertools import combinations
from pathlib import Path

import numpy as np

DEFAULT_FIXTURE = Path(__file__).resolve().parents[2] / "fixtures" / "complaints" / "m2_duplicates.json"
EMBED_DIM = 768  # must match vector(768) in supabase/schema.sql


# ---------- embeddings ----------
def embed_gemini(texts):
    from google import genai
    from google.genai import types
    key = os.environ.get("LLM_API_KEY") or os.environ.get("GEMINI_API_KEY")
    if not key:
        sys.exit("No Gemini key found. Put LLM_API_KEY=... in your local .env (never commit it).")
    client = genai.Client(api_key=key)
    out = []
    for i in range(0, len(texts), 50):                       # small batches
        res = client.models.embed_content(
            model="gemini-embedding-001",
            contents=texts[i:i + 50],
            config=types.EmbedContentConfig(task_type="SEMANTIC_SIMILARITY",
                                            output_dimensionality=EMBED_DIM),
        )
        out += [e.values for e in res.embeddings]
    return np.array(out, dtype=float)


def embed_local(texts):
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2")
    return model.encode(texts, normalize_embeddings=True)


def embed_tfidf(texts):
    from sklearn.feature_extraction.text import TfidfVectorizer
    return TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4)).fit_transform(texts).toarray()


BACKENDS = {"gemini": embed_gemini, "local": embed_local, "tfidf": embed_tfidf}


# ---------- helpers ----------
def haversine_m(lat1, lng1, lat2, lng2):
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def cluster(n, pairs):
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in pairs:
        parent[find(a)] = find(b)
    groups = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)
    return list(groups.values())


def predict(sim, dist, threshold, radius_m):
    n = len(sim)
    pairs = [(i, j) for i, j in combinations(range(n), 2)
             if sim[i][j] >= threshold and dist[i][j] <= radius_m]
    return pairs, cluster(n, pairs)


def evaluate(items, clusters):
    truth = {}
    for idx, it in enumerate(items):
        g = it["expected"]["duplicate_group"]
        if g:
            truth.setdefault(g, set()).add(idx)

    same_cluster = {}
    for c in clusters:
        for i, j in combinations(sorted(c), 2):
            same_cluster[(i, j)] = True
    true_pairs = {p for members in truth.values() for p in combinations(sorted(members), 2)}
    pred_pairs = set(same_cluster)
    tp, fp, fn = len(true_pairs & pred_pairs), len(pred_pairs - true_pairs), len(true_pairs - pred_pairs)
    precision = tp / (tp + fp) if tp + fp else 1.0
    recall = tp / (tp + fn) if tp + fn else 1.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0

    cluster_sets = [set(c) for c in clusters]
    found = [g for g, m in truth.items() if m in cluster_sets]
    return dict(precision=precision, recall=recall, f1=f1, found=found,
                missed=[g for g in truth if g not in found], total=len(truth),
                tp=tp, fp=fp, fn=fn)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fixtures", default=str(DEFAULT_FIXTURE))
    ap.add_argument("--backend", choices=BACKENDS, default="gemini")
    ap.add_argument("--threshold", type=float, default=0.75, help="min text similarity (0-1)")
    ap.add_argument("--radius-m", type=float, default=150, help="max distance between duplicates, metres")
    ap.add_argument("--sweep", action="store_true", help="try several thresholds and print a table")
    args = ap.parse_args()

    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass

    items = json.loads(Path(args.fixtures).read_text(encoding="utf-8"))
    texts = [it["report"]["text"] or "" for it in items]
    print(f"Loaded {len(items)} reports from {args.fixtures}")
    print(f"Embedding with backend: {args.backend} ...")
    vecs = BACKENDS[args.backend](texts)
    vecs = vecs / np.linalg.norm(vecs, axis=1, keepdims=True)
    sim = vecs @ vecs.T

    n = len(items)
    dist = [[haversine_m(items[i]["report"]["lat"], items[i]["report"]["lng"],
                         items[j]["report"]["lat"], items[j]["report"]["lng"]) for j in range(n)] for i in range(n)]

    if args.sweep:
        print(f"\nRadius {args.radius_m:.0f} m. Pick the threshold with the best F1.\n")
        print("threshold  groups_found  precision  recall   f1")
        for t in np.arange(0.40, 0.96, 0.05):
            _, cl = predict(sim, dist, t, args.radius_m)
            r = evaluate(items, cl)
            print(f"  {t:.2f}      {len(r['found']):>2}/{r['total']}        {r['precision']:.2f}      {r['recall']:.2f}    {r['f1']:.2f}")
        return

    pairs, cl = predict(sim, dist, args.threshold, args.radius_m)
    r = evaluate(items, cl)
    print(f"\nThreshold {args.threshold}, radius {args.radius_m:.0f} m")
    print(f"Duplicate pairs found: {len(pairs)}")
    print("\nClusters with 2 or more reports:")
    for c in sorted((c for c in cl if len(c) > 1), key=lambda c: -len(c)):
        labels = sorted({items[i]['expected']['duplicate_group'] or 'NO-GROUP' for i in c})
        print(f"  [{len(c)}] {', '.join(labels)}")
        for i in sorted(c):
            print(f"       - {texts[i][:70]}")
    print("\n=== RESULT ===")
    print(f"Planted groups recovered exactly: {len(r['found'])}/{r['total']}")
    print(f"Pair precision {r['precision']:.2f} | recall {r['recall']:.2f} | F1 {r['f1']:.2f}  (TP {r['tp']}, FP {r['fp']}, FN {r['fn']})")
    if r["missed"]:
        print("Not recovered exactly:", ", ".join(r["missed"]))


if __name__ == "__main__":
    main()
