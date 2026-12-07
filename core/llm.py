"""Generation adapter (architecture §2: `generate_structured`). Local Ollama first (DEC-11: local model
processing initially), so private material never leaves the machine.

    PLATFORM_LLM          ollama (default) | off      — off forces the extractive baseline
    PLATFORM_OLLAMA_URL   http://localhost:11434
    PLATFORM_LLM_MODEL    qwen2.5:7b                  — strongest Arabic of the locally pulled models
    PLATFORM_LLM_CTX      8192                        — Ollama's default context (4096) is too small for a chunk + output

Output is schema-constrained JSON. Callers must still validate it against the source text: a model can
return well-formed JSON with a misquoted span or an invented word (observed with both local candidates)."""
from __future__ import annotations

import json
import os
import threading
import time

import httpx

BACKEND = os.environ.get("PLATFORM_LLM", "ollama").lower()
OLLAMA_URL = os.environ.get("PLATFORM_OLLAMA_URL", "http://localhost:11434").rstrip("/")
MODEL = os.environ.get("PLATFORM_LLM_MODEL", "qwen2.5:7b")
NUM_CTX = int(os.environ.get("PLATFORM_LLM_CTX", "8192"))
TIMEOUT_S = float(os.environ.get("PLATFORM_LLM_TIMEOUT", "240"))

_status: dict = {"checked": 0.0, "available": False, "reason": "not_checked"}
_lock = threading.Lock()
# One GPU: generation calls are serialised so two runs don't thrash VRAM.
GPU_LOCK = threading.Lock()


class LLMError(Exception):
    pass


def status(max_age: float = 30.0) -> dict:
    """{'available', 'backend', 'model', 'reason'} — cached for `max_age` seconds."""
    with _lock:
        if time.time() - _status["checked"] < max_age:
            return {"backend": BACKEND, "model": MODEL, "available": _status["available"], "reason": _status["reason"]}
        available, reason = False, "disabled"
        if BACKEND == "ollama":
            try:
                tags = httpx.get(f"{OLLAMA_URL}/api/tags", timeout=2.0).json()
                names = {m.get("name") for m in tags.get("models", [])} | {m.get("model") for m in tags.get("models", [])}
                available = MODEL in names
                reason = "ok" if available else "model_not_pulled"
            except Exception:
                reason = "unreachable"
        _status.update(checked=time.time(), available=available, reason=reason)
        return {"backend": BACKEND, "model": MODEL, "available": available, "reason": reason}


def generate_structured(system: str, user: str, schema: dict, max_tokens: int = 1500) -> tuple[dict, dict]:
    """Returns (parsed JSON, usage). One retry on malformed output; raises LLMError otherwise."""
    body = {
        "model": MODEL, "stream": False, "format": schema, "think": False,
        "options": {"temperature": 0, "num_ctx": NUM_CTX, "num_predict": max_tokens, "seed": 7},
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
    }
    last = "unknown"
    for _ in range(2):
        t0 = time.time()
        try:
            with GPU_LOCK:
                r = httpx.post(f"{OLLAMA_URL}/api/chat", json=body, timeout=TIMEOUT_S)
            r.raise_for_status()
            j = r.json()
        except Exception as e:  # timeout / connection / HTTP error = execution failure, not a domain outcome
            raise LLMError(f"request_failed: {type(e).__name__}") from e
        usage = {"model": MODEL, "promptTokens": j.get("prompt_eval_count"), "outputTokens": j.get("eval_count"),
                 "latencyMs": int((time.time() - t0) * 1000), "finish": j.get("done_reason")}
        try:
            data = json.loads(j["message"]["content"])
            if isinstance(data, dict):
                return data, usage
            last = "not_an_object"
        except (KeyError, json.JSONDecodeError):
            last = "invalid_json" if j.get("done_reason") != "length" else "truncated"
    raise LLMError(last)
