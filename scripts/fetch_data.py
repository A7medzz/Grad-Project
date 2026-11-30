"""Download and install the prebuilt dataset database on a new machine.

    python scripts/fetch_data.py                       # default release URL (see DATA_URL below)
    python scripts/fetch_data.py --url <zip-url>        # another location (Drive, OneDrive, release mirror)
    python scripts/fetch_data.py --file platform-data-YYYY-MM-DD.zip   # a zip you already copied

Verifies the bundle's SHA-256 (from <url>.sha256 or --sha256) and every file in its manifest,
then installs data/db/platform.sqlite and data/db/vectors/*.npz, and pre-downloads the embedding
model so the API can run offline. An existing database is backed up, never silently overwritten.
Alternative without downloading: extract the raw datasets and run scripts/load_datasets.py all."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
DB_DIR = ROOT / "data" / "db"
# GitHub Release asset on the fork until the upstream repo hosts it; override with --url.
DATA_URL = "https://github.com/abdelhady1000/Grad-Project/releases/download/data-2026-11-30/platform-data-2026-11-30.zip"
MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url: str, dest: Path) -> None:
    req = Request(url, headers={"User-Agent": "platform-data-fetch"})
    with urlopen(req, timeout=60) as r, open(dest, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while chunk := r.read(1 << 20):
            f.write(chunk)
            done += len(chunk)
            if total:
                print(f"\r  {done / 1e6:,.0f} / {total / 1e6:,.0f} MB", end="", flush=True)
    print()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", default=DATA_URL)
    ap.add_argument("--file", type=Path, help="use a local bundle instead of downloading")
    ap.add_argument("--sha256", help="expected SHA-256 of the zip (otherwise read from <url>.sha256)")
    ap.add_argument("--skip-model", action="store_true", help="don't pre-download the embedding model")
    ap.add_argument("--dest", type=Path, default=DB_DIR, help="install folder (default data/db)")
    args = ap.parse_args()
    db_dir = args.dest.resolve()

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        if args.file:
            bundle = args.file.resolve()
        else:
            bundle = tmp / Path(args.url).name
            print(f"Downloading {args.url}")
            download(args.url, bundle)
        expected = args.sha256
        if not expected and not args.file:
            try:
                with urlopen(Request(args.url + ".sha256", headers={"User-Agent": "platform-data-fetch"}), timeout=30) as r:
                    expected = r.read().decode().split()[0]
            except Exception:
                print("  (no .sha256 published next to the bundle; skipping the archive checksum)")
        if expected:
            actual = sha256(bundle)
            if actual != expected:
                sys.exit(f"checksum mismatch: expected {expected}, got {actual}")
            print("  archive checksum OK")

        out = tmp / "unpacked"
        with zipfile.ZipFile(bundle) as z:
            for name in z.namelist():  # refuse paths that escape the target folder
                if name.startswith("/") or ".." in Path(name).parts:
                    sys.exit(f"unsafe path in bundle: {name}")
            z.extractall(out)
        manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
        for rel, info in manifest["files"].items():
            if sha256(out / rel) != info["sha256"]:
                sys.exit(f"file checksum mismatch: {rel}")
        print(f"  manifest OK: {manifest['counts']}")

        if (db_dir / "platform.sqlite").exists():
            backup = db_dir.with_name(f"db-backup-{datetime.now():%Y%m%d-%H%M%S}")
            shutil.move(str(db_dir), backup)
            print(f"  existing database moved to {backup}")
        (db_dir / "vectors").mkdir(parents=True, exist_ok=True)
        shutil.copy2(out / "platform.sqlite", db_dir / "platform.sqlite")
        for f in (out / "vectors").glob("*.npz"):
            shutil.copy2(f, db_dir / "vectors" / f.name)
        print(f"Installed database into {db_dir}")

    if not args.skip_model:
        from huggingface_hub import snapshot_download
        print(f"Fetching embedding model {MODEL_NAME} (cached after the first run)")
        snapshot_download(MODEL_NAME)
    print("Done. Start the API with: python -m uvicorn apps.api.main:app --port 8000")


if __name__ == "__main__":
    main()
