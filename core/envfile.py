"""Load Project/.env into os.environ (no third-party dependency).

Rules: KEY=VALUE lines; blank lines and # comments ignored; optional surrounding quotes stripped.
A variable already set in the real environment wins over the file, and values are never printed or logged.
.env is git-ignored; .env.example lists the supported names without secrets."""
from __future__ import annotations

import os
from pathlib import Path

ENV_PATH = Path(__file__).resolve().parents[1] / ".env"


def load(path: Path = ENV_PATH) -> list[str]:
    """Returns the names (never the values) that were loaded from the file."""
    if not path.exists():
        return []
    loaded = []
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip().removeprefix("export ").strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if key and value and key not in os.environ:
            os.environ[key] = value
            loaded.append(key)
    return loaded
