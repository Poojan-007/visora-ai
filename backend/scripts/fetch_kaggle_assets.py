"""Download full-resolution images + real metadata for our catalogue from Kaggle.

Source: "Fashion Product Images Dataset" (Param Aggarwal, MIT licence)
https://www.kaggle.com/datasets/paramaggarwal/fashion-product-images-dataset

Only the files we need are fetched (catalogue products + evaluation query
products), not the 25 GB archive. Each product has:
  styles/<id>.json  real Myntra price, brand, fabric, fit, sizes, description
  images/<id>.jpg   1800x2400 photo (resized to 600x800 at ingestion)

Requires a Kaggle API token in ~/.kaggle/ (access_token or kaggle.json).

Run from backend/:  ../.venv/bin/python scripts/fetch_kaggle_assets.py [--limit N] [--workers 12]
Safe to re-run: files already downloaded are skipped.
"""
import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATASET = "paramaggarwal/fashion-product-images-dataset"
PREFIX = "fashion-dataset/fashion-dataset"
OUT = ROOT / "datasets/raw/kaggle"


def wanted_ids() -> list[int]:
    ids = set(json.loads((ROOT / "evaluation/catalogue_ids.json").read_text()))
    q = ROOT / "evaluation/queries.json"
    if q.exists():
        ids |= {x["source_product_id"] for x in json.loads(q.read_text()) if x.get("source_product_id")}
    return sorted(ids)


def local_path(kind: str, pid: int) -> Path:
    return OUT / kind / f"{pid}.{'json' if kind == 'styles' else 'jpg'}"


def fetch(api, kind: str, pid: int, retries: int = 3) -> tuple[str, int, str | None]:
    dest = local_path(kind, pid)
    if dest.exists() and dest.stat().st_size > 0:
        return kind, pid, None
    remote = f"{PREFIX}/{kind}/{dest.name}"
    tmp_dir = OUT / "_tmp" / f"{kind}_{pid}"
    for attempt in range(retries):
        try:
            api.dataset_download_file(DATASET, remote, path=str(tmp_dir), quiet=True)
            got = next((p for p in tmp_dir.rglob(dest.name) if p.is_file()), None)
            if got is None:
                raise FileNotFoundError(remote)
            dest.parent.mkdir(parents=True, exist_ok=True)
            got.replace(dest)
            return kind, pid, None
        except Exception as exc:  # network / rate limit / missing file
            err = str(exc)
            if "404" in err or "not found" in err.lower():
                return kind, pid, "missing on Kaggle"
            time.sleep(2 * (attempt + 1))
    return kind, pid, err[:120]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="Only the first N products (for a speed test).")
    ap.add_argument("--workers", type=int, default=12)
    args = ap.parse_args()

    from kaggle.api.kaggle_api_extended import KaggleApi

    api = KaggleApi()
    api.authenticate()

    ids = wanted_ids()
    if args.limit:
        ids = ids[: args.limit]
    jobs = [(k, pid) for pid in ids for k in ("styles", "images")]
    todo = [(k, p) for k, p in jobs if not local_path(k, p).exists()]
    print(f"{len(ids)} products -> {len(jobs)} files, {len(todo)} still to download, {args.workers} workers", flush=True)

    t0, done, failures = time.time(), 0, []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(fetch, api, k, p) for k, p in todo]
        for fut in as_completed(futures):
            kind, pid, err = fut.result()
            done += 1
            if err:
                failures.append({"kind": kind, "id": pid, "error": err})
            if done % 200 == 0 or done == len(todo):
                rate = done / max(1e-6, time.time() - t0)
                eta = (len(todo) - done) / max(rate, 1e-6)
                print(f"  {done}/{len(todo)}  {rate:.1f} files/s  ETA {eta / 60:.0f} min  failures {len(failures)}", flush=True)

    (OUT / "download_failures.json").write_text(json.dumps(failures, indent=2))
    print(f"Finished in {(time.time() - t0) / 60:.1f} min. Failures: {len(failures)} (see download_failures.json)")
    sys.exit(0)


if __name__ == "__main__":
    main()
