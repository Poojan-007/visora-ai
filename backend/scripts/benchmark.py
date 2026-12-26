"""Measure response time and cost per request for every kind of search.

For each scenario we run N real requests through the same code the API uses and
record: server processing time (median / p95) and Gemini tokens -> USD cost at the
list price in config (gemini_price_*). Photos for caption scenarios are mirrored
so they are NOT in the caption cache (we measure the real, uncached cost).

Output: evaluation/benchmark.json and evaluation/benchmark.md
Run from backend/:  ../.venv/bin/python scripts/benchmark.py [--n 10]
"""
import argparse
import json
import statistics
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import logging  # noqa: E402

logging.basicConfig(level=logging.WARNING)
for noisy in ("httpx", "huggingface_hub", "sentence_transformers", "chromadb"):
    logging.getLogger(noisy).setLevel(logging.ERROR)

import io  # noqa: E402

from PIL import Image, ImageOps  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.database.db import SessionLocal, init_db  # noqa: E402
from app.models.schemas import Approach  # noqa: E402
from app.services.llm_service import get_llm_service, llm_usage  # noqa: E402
from app.services.search_service import SearchService  # noqa: E402
from app.utils.images import load_upload  # noqa: E402


def pct(values, p):
    s = sorted(values)
    return s[min(len(s) - 1, int(round(p / 100 * (len(s) - 1))))]


def fresh_photo(path: Path) -> bytes:
    """Mirror + tiny random pixel so the bytes (and the caption-cache key) are new."""
    img = ImageOps.mirror(Image.open(path).convert("RGB"))
    img.putpixel((0, 0), tuple(uuid.uuid4().bytes[:3]))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=10)
    args = ap.parse_args()
    s = get_settings()
    init_db()
    queries = json.loads((s.evaluation_dir / "queries.json").read_text())
    texts = [q["text"] for q in queries if q["type"] == "natural"][: args.n]
    photos = [s.evaluation_dir / q["image"] for q in queries if q["type"] == "image"][: args.n]
    llm_ok = get_llm_service().available

    with SessionLocal() as db:
        svc = SearchService(db)
        svc.search(approach=Approach.auto, text="warm up", use_llm=False)  # load models first

        def text_search(i, ai):
            return svc.search(approach=Approach.auto, text=texts[i], use_llm=ai)

        def photo_search(i):
            img, mime = load_upload(photos[i].read_bytes(), 20)
            return svc.search(approach=Approach.auto, image=img, image_bytes=b"", use_llm=False)

        def explain_text(i):
            resp = svc.search(approach=Approach.auto, text=texts[i], use_llm=False)
            return svc.explain_products(f"“{texts[i]}”", [r.product.id for r in resp.results[:12]])

        def explain_photo(i):
            data = fresh_photo(photos[i])
            img, mime = load_upload(data, 20)
            resp = svc.search(approach=Approach.auto, image=img, image_bytes=data, use_llm=False)
            cap = svc.llm.caption_image(data, mime)
            return svc.explain_products(f"a photo of: {cap}", [r.product.id for r in resp.results[:12]])

        def caption_search(i):
            data = fresh_photo(photos[i])
            img, mime = load_upload(data, 20)
            return svc.search(approach=Approach.caption, image=img, image_bytes=data, mime_type=mime, use_llm=False)

        scenarios = [
            ("Text search, no AI (hybrid retrieval)", "every text search without Gemini", lambda i: text_search(i, False), False),
            ("Text search + AI query understanding", "default for typed searches", lambda i: text_search(i, True), True),
            ("Photo / camera-scan search", "CLIP + colour re-rank, no Gemini", photo_search, False),
            ("AI explanations, text search (12 results)", "loads after results appear", explain_text, True),
            ("AI explanations, photo search (caption + 12 results)", "loads after results appear", explain_photo, True),
            ("Caption-based photo search (Lab only)", "Approach 2, uncached", caption_search, True),
        ]
        rows = []
        for name, note, fn, needs_llm in scenarios:
            if needs_llm and not llm_ok:
                print(f"skip (no Gemini key): {name}")
                continue
            times, costs, toks_in, toks_out, calls = [], [], [], [], []
            for i in range(args.n):
                sink: list = []
                token = llm_usage.set(sink)
                t = time.perf_counter()
                try:
                    fn(i)
                finally:
                    llm_usage.reset(token)
                times.append((time.perf_counter() - t) * 1000)
                ti, to = sum(u["input"] for u in sink), sum(u["output"] for u in sink)
                toks_in.append(ti), toks_out.append(to), calls.append(len(sink))
                costs.append(ti / 1e6 * s.gemini_price_input_per_m + to / 1e6 * s.gemini_price_output_per_m)
            row = {"scenario": name, "note": note, "n": args.n,
                   "median_ms": round(statistics.median(times)), "p95_ms": round(pct(times, 95)),
                   "gemini_calls": round(statistics.mean(calls), 2),
                   "tokens_in": round(statistics.mean(toks_in)), "tokens_out": round(statistics.mean(toks_out)),
                   "usd_per_request": statistics.mean(costs)}
            rows.append(row)
            print(f"{name:<52} median {row['median_ms']:>6} ms  p95 {row['p95_ms']:>6} ms  "
                  f"Gemini {row['gemini_calls']} calls, {row['tokens_in']}/{row['tokens_out']} tok  "
                  f"${row['usd_per_request']:.6f}")

    by = {r["scenario"]: r for r in rows}

    def flow(*names):
        parts = [by[n] for n in names if n in by]
        return sum(p["usd_per_request"] for p in parts) if len(parts) == len(names) else None

    flows = {
        "Typed search (AI understanding + explanations)": flow("Text search + AI query understanding",
                                                              "AI explanations, text search (12 results)"),
        "Photo or camera search (+ explanations)": flow("Photo / camera-scan search",
                                                        "AI explanations, photo search (caption + 12 results)"),
    }
    result = {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "model": s.gemini_model, "price_per_m": [s.gemini_price_input_per_m, s.gemini_price_output_per_m],
              "machine": "Apple M5, 16 GB (CLIP/BGE on MPS); server processing time, excludes network",
              "scenarios": rows, "flows_usd": flows}
    (s.evaluation_dir / "benchmark.json").write_text(json.dumps(result, indent=2))

    md = ["# Cost per request and response time", "",
          f"Measured {result['generated_at']} · {args.n} requests per scenario · Gemini `{s.gemini_model}` at "
          f"${s.gemini_price_input_per_m}/1M input, ${s.gemini_price_output_per_m}/1M output tokens · {result['machine']}.", "",
          "| Scenario | Median | p95 | Gemini calls | Tokens in / out | Cost per request |", "|---|---|---|---|---|---|"]
    for r in rows:
        md.append(f"| {r['scenario']} <br><sub>{r['note']}</sub> | {r['median_ms']:,} ms | {r['p95_ms']:,} ms | "
                  f"{r['gemini_calls']} | {r['tokens_in']:,} / {r['tokens_out']:,} | ${r['usd_per_request']:.6f} |")
    md += ["", "| Full user flow | Cost per search | Per 1,000 searches |", "|---|---|---|"]
    for name, usd in flows.items():
        if usd is not None:
            md.append(f"| {name} | ${usd:.6f} | ${usd * 1000:.2f} |")
    (s.evaluation_dir / "benchmark.md").write_text("\n".join(md) + "\n")
    print(f"\nWrote {s.evaluation_dir / 'benchmark.md'}")
    for name, usd in flows.items():
        if usd is not None:
            print(f"  {name}: ${usd:.6f}/search  (${usd * 1000:.2f} per 1,000)")


if __name__ == "__main__":
    main()
