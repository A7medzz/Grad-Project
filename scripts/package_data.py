"""Package the dataset database for other machines.

    python -I scripts/package_data.py            → dist/platform-data-<date>.zip + .sha256 + manifest.json

The bundle holds ONLY the shared dataset index: dataset documents, passages, fact-checks,
their FTS indexes and the bulk vectors. Investigations, jobs, uploads, notes and private
vectors are stripped from a copy of the database — the working database is not modified.
Publish the zip as a GitHub Release asset (files up to 2 GB, outside git history)."""
from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import sys
import zipfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core import store  # noqa: E402
from core.retrieval import MODEL_NAME, VEC_DIR  # noqa: E402

DIST = ROOT / "dist"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    for k in ("passages", "fact_checks"):
        if not (VEC_DIR / f"{k}.npz").exists():
            sys.exit(f"missing {k}.npz — run scripts/load_datasets.py vectors first")
    DIST.mkdir(exist_ok=True)
    work = DIST / "work"
    shutil.rmtree(work, ignore_errors=True)
    (work / "vectors").mkdir(parents=True)

    clean = work / "platform.sqlite"
    src = sqlite3.connect(store.DB_PATH)
    src.execute("VACUUM INTO ?", (str(clean),))  # consistent snapshot, even while the API runs
    src.close()

    conn = sqlite3.connect(clean)
    conn.execute("PRAGMA foreign_keys = ON")
    private = [r[0] for r in conn.execute("SELECT p.rid FROM passages p JOIN documents d ON d.id = p.version_id WHERE d.investigation_id IS NOT NULL")]
    conn.executemany("DELETE FROM passages_fts WHERE rowid = ?", [(r,) for r in private])
    for sql in ("DELETE FROM documents WHERE investigation_id IS NOT NULL", "DELETE FROM attached", "DELETE FROM jobs",
                "DELETE FROM investigations", "DELETE FROM extra_vectors"):
        conn.execute(sql)
    conn.commit()
    left = conn.execute("SELECT COUNT(*) FROM documents WHERE investigation_id IS NOT NULL").fetchone()[0]
    counts = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("documents", "passages", "fact_checks", "investigations", "jobs")}
    conn.execute("PRAGMA journal_mode = DELETE")
    conn.execute("VACUUM")
    conn.close()
    assert left == 0 and counts["investigations"] == 0 and counts["jobs"] == 0, "private data still present"

    for k in ("passages", "fact_checks"):
        shutil.copy2(VEC_DIR / f"{k}.npz", work / "vectors" / f"{k}.npz")

    manifest = {
        "created": date.today().isoformat(),
        "embedder": MODEL_NAME,
        "counts": counts,
        "files": {p.relative_to(work).as_posix(): {"bytes": p.stat().st_size, "sha256": sha256(p)} for p in sorted(work.rglob("*")) if p.is_file()},
        "licences": {
            "AraFacts": "CC BY-NC 4.0 — Sheikh Ali et al., WANLP 2021",
            "AVeriTeC": "CC BY-NC 4.0 — Schlichtkrull et al., NeurIPS 2023",
            "AraStance": "research data — Alhindi et al., NLP4IF 2021",
            "SemEval2025-T7": "shared-task data — check the task's terms before redistribution",
        },
    }
    (work / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    out = DIST / f"platform-data-{date.today().isoformat()}.zip"
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for p in sorted(work.rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(work).as_posix())
    digest = sha256(out)
    (out.with_suffix(".zip.sha256")).write_text(f"{digest}  {out.name}\n", encoding="utf-8")
    shutil.rmtree(work)
    print(json.dumps({"bundle": str(out), "bytes": out.stat().st_size, "sha256": digest, "counts": counts}, indent=2))


if __name__ == "__main__":
    main()
