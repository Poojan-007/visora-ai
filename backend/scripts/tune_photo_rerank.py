"""Grid-search the photo re-ranking boosts on the evaluation photo queries.

For each (colour_boost, category_boost) we report, over the 40 image queries:
  * Recall@10 (same labels as the main evaluation)
  * colour precision@10: share of the top 10 in the query's colour family
  * category precision@10: share of the top 10 in the query's category

Candidates are retrieved once per query and re-ranked in memory, so the grid is fast.
Run from backend/:  ../.venv/bin/python scripts/tune_photo_rerank.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PIL import Image  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.database.db import SessionLocal  # noqa: E402
from app.evaluation.metrics import mean, recall_at_k  # noqa: E402
from app.models.schemas import Filters  # noqa: E402
from app.retrieval.attributes import colour_match, family_of  # noqa: E402
from app.retrieval.vector_store import IMAGE_COLLECTION  # noqa: E402
from app.services.search_service import SearchService  # noqa: E402

COLOUR_GRID = [0.0, 0.10, 0.15, 0.20, 0.25, 0.30, 0.40, 0.60]
CATEGORY_GRID = [0.0, 0.04, 0.08, 0.12]


def main() -> None:
    eval_dir = get_settings().evaluation_dir
    queries = [q for q in json.loads((eval_dir / "queries.json").read_text()) if q["type"] == "image"]
    with SessionLocal() as db:
        svc = SearchService(db)
        prepared = []
        for q in queries:
            vec, img_vec = svc._direct_vector(Image.open(eval_dir / q["image"]).convert("RGB"), None, None)
            det = svc._detect(img_vec)
            hits = svc.store.query(IMAGE_COLLECTION, vec, 150, Filters())
            prods = svc._load([pid for pid, _ in hits])
            prepared.append((q, det, hits, prods))

        rows = []
        for a in COLOUR_GRID:
            for b in CATEGORY_GRID:
                rec, cprec, kprec = [], [], []
                for q, det, hits, prods in prepared:
                    scored = sorted(
                        ((pid, sim + a * colour_match(det["colour_probs"], prods[pid].colour)
                          + b * det["category_probs"].get(prods[pid].category, 0.0)) for pid, sim in hits),
                        key=lambda x: -x[1])
                    top = [pid for pid, _ in scored[:10]]
                    rec.append(recall_at_k(top, set(q["relevant_ids"])))
                    fam = family_of(q["group"]["colour"])
                    cprec.append(sum(family_of(prods[p].colour) == fam for p in top) / 10)
                    kprec.append(sum(prods[p].category == q["group"]["category"] for p in top) / 10)
                rows.append((a, b, mean(rec), mean(cprec), mean(kprec)))

    print(f"{'colour':>7}{'category':>9}{'Recall@10':>11}{'colourP@10':>12}{'categoryP@10':>14}")
    for a, b, r, c, k in rows:
        print(f"{a:>7.2f}{b:>9.2f}{r * 100:>10.1f}%{c * 100:>11.1f}%{k * 100:>13.1f}%")
    best = max(rows, key=lambda x: (x[2], x[3]))
    print(f"\nBest by Recall@10 (tie-break colour precision): colour={best[0]}, category={best[1]}")


if __name__ == "__main__":
    main()
