"""Extract only our products from the full Kaggle archive (no full unzip).

Reads datasets/raw/kaggle_full/*.zip and copies styles/<id>.json and
images/<id>.jpg for every catalogue + evaluation-query product into
datasets/raw/kaggle/{styles,images}/ (the same layout fetch_kaggle_assets.py uses).

Run from backend/:  ../.venv/bin/python scripts/extract_kaggle_subset.py [--delete-zip]
"""
import argparse
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fetch_kaggle_assets import OUT, ROOT, wanted_ids  # noqa: E402

MEMBER = re.compile(r"(?:^|/)(styles|images)/(\d+)\.(json|jpg)$")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--delete-zip", action="store_true", help="Delete the archive after a successful extract.")
    args = ap.parse_args()

    zips = sorted((ROOT / "datasets/raw/kaggle_full").glob("*.zip"))
    if not zips:
        sys.exit("No archive found in datasets/raw/kaggle_full/")
    archive = zips[0]
    want = set(wanted_ids())
    print(f"Archive: {archive.name} ({archive.stat().st_size / 1e9:.1f} GB); want {len(want)} products")

    found = {"styles": set(), "images": set()}
    with zipfile.ZipFile(archive) as zf:
        for info in zf.infolist():
            m = MEMBER.search(info.filename)
            if not m or int(m.group(2)) not in want:
                continue
            kind, pid = m.group(1), int(m.group(2))
            if pid in found[kind]:
                continue  # the archive contains a duplicated nested folder; take the first copy
            dest = OUT / kind / f"{pid}.{m.group(3)}"
            dest.parent.mkdir(parents=True, exist_ok=True)
            if not dest.exists():
                with zf.open(info) as src, open(dest, "wb") as out:
                    while chunk := src.read(1 << 20):
                        out.write(chunk)
            found[kind].add(pid)

    for kind in ("styles", "images"):
        missing = want - found[kind]
        print(f"{kind}: {len(found[kind])}/{len(want)} extracted, {len(missing)} missing in archive")
    if args.delete_zip:
        archive.unlink()
        print(f"Deleted {archive.name}")


if __name__ == "__main__":
    main()
