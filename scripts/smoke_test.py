"""End-to-end check that the web app, the API and the database work together.

    python scripts/smoke_test.py [--api http://localhost:8000] [--web http://localhost:5173]

Waits for both servers, then checks: database counts, the web app is served and points at
this API, CORS allows the web origin, Arabic + English search, cross-language search when
vectors are present, previous-check matching, and text intake through a temporary
investigation (deleted afterwards). Exits non-zero on the first failure."""
from __future__ import annotations

import argparse
import sys
import time

import httpx

sys.stdout.reconfigure(encoding="utf-8")
OK, FAIL = "  ok  ", "  FAIL"


def wait_for(url: str, seconds: int = 120) -> None:
    end = time.time() + seconds
    while time.time() < end:
        try:
            if httpx.get(url, timeout=5).status_code < 500:
                return
        except httpx.HTTPError:
            pass
        time.sleep(1)
    sys.exit(f"{FAIL} {url} did not respond within {seconds}s")


def check(label: str, cond: bool, detail: str = "") -> None:
    print(f"{OK if cond else FAIL} {label}{(' — ' + detail) if detail else ''}")
    if not cond:
        sys.exit(1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://localhost:8000")
    ap.add_argument("--web", default="http://localhost:5173")
    a = ap.parse_args()
    wait_for(f"{a.api}/health")
    wait_for(a.web)
    api = httpx.Client(base_url=a.api, timeout=120)

    s = api.get("/stats").json()
    check("database loaded", s["passages"] > 0 and sum(s["factChecks"].values()) > 0,
          f"{s['passages']:,} passages, {sum(s['factChecks'].values()):,} fact-checks")
    dense = s["semanticIndex"]["ready"]
    check("semantic index", True, "ready" if dense else "not built — keyword search only")

    page = httpx.get(a.web, timeout=10)
    check("web app served", page.status_code == 200 and "<div id=\"root\">" in page.text)
    # In dev mode Vite inlines import.meta.env into the served module, so the configured API URL is visible.
    client_js = httpx.get(f"{a.web}/src/api/client.ts", timeout=10).text
    check("web app points at this API", f'"VITE_API_URL": "{a.api}"' in client_js or f'"VITE_API_URL":"{a.api}"' in client_js,
          f"VITE_API_URL={a.api}" if a.api in client_js else "VITE_API_URL differs — set it in apps/web/.env.development or the environment")
    pre = api.options("/investigations", headers={"Origin": a.web, "Access-Control-Request-Method": "POST"})
    check("CORS allows the web origin", pre.headers.get("access-control-allow-origin") == a.web, pre.headers.get("access-control-allow-origin", "missing"))

    inv = api.post("/investigations", json={"title": "smoke test (safe to delete)"}).json()
    try:
        r = api.post("/search", json={"investigationId": inv["id"], "query": "ظهور نبع مياه وتصاعد نار من نفس المكان في مكة المكرمة"}).json()
        check("Arabic search", bool(r["results"]), r["results"][0]["document"]["title"][:60] if r["results"] else "no results")
        r = api.post("/search", json={"investigationId": inv["id"], "query": "Hunter Biden Burisma energy sector experience", "filters": {"languages": ["en"]}}).json()
        check("English search", bool(r["results"]))
        if dense:
            r = api.post("/search", json={"investigationId": inv["id"], "query": "water and fire coming out of a spring in Mecca", "filters": {"languages": ["ar"]}}).json()
            check("cross-language search (EN query → AR results)", bool(r["results"]) and r["results"][0]["document"]["language"] == "ar",
                  r["results"][0]["document"]["title"][:60] if r["results"] else "no results")
        m = api.post("/fact-checks/search", json={"claim": "الشركة المالكة للعبة ببجي أعلنت أن اللعبة ستُحذف بعد 24 ساعة بسبب دعوى قضائية من 36 دولة"}).json()
        check("previous fact-checks", bool(m) and m[0]["kind"] == "same_claim", f"{len(m)} match(es), top: {m[0]['kind'] if m else '-'}")
        job = api.post(f"/investigations/{inv['id']}/documents", json={"kind": "text", "text": "Smoke test: gasoline prices rise by 25 percent in December 2026."}).json()
        for _ in range(60):
            j = {x["id"]: x for x in api.get(f"/investigations/{inv['id']}/jobs").json()}[job["id"]]
            if j["state"] not in ("queued", "running"):
                break
            time.sleep(0.5)
        check("text intake job", j["state"] == "succeeded" and j["outcome"] == "ok", j["messageKey"])
    finally:
        api.delete(f"/investigations/{inv['id']}")
    print("\nAll checks passed.")


if __name__ == "__main__":
    main()
