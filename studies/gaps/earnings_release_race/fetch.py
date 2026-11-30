"""Fetch tapes (data-api) and EDGAR submissions for the family-A universe. Newest endDate first.
Usage: python3 fetch.py tapes|edgar
"""
from __future__ import annotations

import json
import sys
import time
import urllib.request
from pathlib import Path

D = Path("/home/user/polymarket-lab/data/gaps_earnings")
UA = "pmlab-research contact@example.org"


def universe() -> list[dict]:
    ev = json.load(open(D / "events_closed.json"))
    ev = [e for e in ev if "2026-08-01" <= e["endDate"][:10] <= "2026-11-29" and e.get("markets")]
    ev.sort(key=lambda e: e["endDate"], reverse=True)
    return ev


def tapes() -> None:
    from pmlab import dataapi
    out = D / "tapes"
    out.mkdir(exist_ok=True)
    for i, e in enumerate(universe()):
        m = e["markets"][0]
        c = m["conditionId"]
        f = out / f"{c}.json"
        if f.exists():
            continue
        try:
            rows = list(dataapi.iter_trades(condition=c, taker_only=True))
        except Exception as ex:  # noqa: BLE001
            print("ERR", e["slug"], ex, flush=True)
            continue
        json.dump(rows, open(f, "w"))
        if i % 25 == 0:
            print(i, e["slug"], len(rows), time.strftime("%H:%M:%S"), flush=True)


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def edgar() -> None:
    out = D / "edgar"
    out.mkdir(exist_ok=True)
    tk = out / "company_tickers.json"
    if not tk.exists():
        tk.write_bytes(get("https://www.sec.gov/files/company_tickers.json"))
    m = {v["ticker"].lower(): v["cik_str"] for v in json.load(open(tk)).values()}
    need = []
    for e in universe():
        t = e["slug"].split("-")[0].lower()
        if t in m:
            need.append(m[t])
    need = list(dict.fromkeys(need))
    print("ciks", len(need), flush=True)
    for i, cik in enumerate(need):
        f = out / f"CIK{cik:010d}.json"
        if f.exists():
            continue
        try:
            f.write_bytes(get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json"))
        except Exception as ex:  # noqa: BLE001
            print("ERR", cik, ex, flush=True)
        time.sleep(0.3)
        if i % 50 == 0:
            print(i, time.strftime("%H:%M:%S"), flush=True)


if __name__ == "__main__":
    {"tapes": tapes, "edgar": edgar}[sys.argv[1]]()
