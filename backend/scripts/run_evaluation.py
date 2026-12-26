"""Run the Recall@10 evaluation from the command line and print a summary table.

Run from backend/:  ../.venv/bin/python scripts/run_evaluation.py
"""
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
logging.basicConfig(level=logging.WARNING)

from app.database.db import init_db  # noqa: E402
from app.evaluation.runner import results_path, run_evaluation  # noqa: E402


def fmt(v, pct=True):
    if v is None:
        return "n/a"
    return f"{v * 100:5.1f}%" if pct else f"{v:7.0f}"


def main() -> None:
    init_db()
    res = run_evaluation()
    print(f"\nRecall@{res['k']} results ({res['generated_at']})")
    print(f"{'method/type':<22}{'queries':<9}{'valid':<7}{'Recall@10':>10}{'Hit@10':>9}{'MRR':>8}{'latency ms':>12}")
    for s in res["summary"]:
        name = s['approach'] + '/' + s['type'] + (' (baseline)' if s.get('baseline') else '')
        print(f"{name:<22}{s['num_queries']:<9}{s['num_valid']:<7}"
              f"{fmt(s['mean_recall_at_10']):>10}{fmt(s['mean_hit_at_10']):>9}{fmt(s['mrr']):>8}"
              f"{fmt(s['mean_latency_ms'], pct=False):>12}")
        if s["invalid_query_ids"]:
            print(f"   invalid (no labels / errors): {s['invalid_query_ids']}")
    print(f"\nFull per-query results: {results_path()}")


if __name__ == "__main__":
    main()
