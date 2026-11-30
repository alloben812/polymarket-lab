"""Post-hoc attack (not a variant): check the tape-fill rule against the L2 archive (PendulumFlow V3.1, CC BY-NC,
research use only).

For each market with T_edgar inside the archive (2026-08-18 06:00 .. 2026-11-26 20:00):
- exchange-time lag of the first book event and of the first trade after T_edgar;
- for every fill of the EDGAR-poller and d5 orders (S = 50): match the tape print to an L2 trade (same token, same
  price, exchange time within [match-3 s, match+6 s]) and count book events for that market between our start time and
  that trade. Zero events = the book did not change, so the offer the incumbent took was already resting when our
  order would have arrived ("verified"). Otherwise "unverified" (the offer may have been posted after we started).
Usage: python3 l2check.py L
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

import analyze as A

L2 = A.D / "l2"
LO = datetime(2026, 8, 18, 6, tzinfo=timezone.utc).timestamp()
HI = datetime(2026, 11, 26, 21, tzinfo=timezone.utc).timestamp()
_hcache: dict = {}


def hour_df(h: datetime):
    name = h.strftime("%Y-%m-%dT%H") + ".earnings.parquet"
    if name in _hcache:
        return _hcache[name]
    f = L2 / name
    if not f.exists():
        _hcache[name] = None
        return None
    t = pq.read_table(f, columns=["event_type", "timestamp", "market", "asset_id", "price", "side"])
    df = t.to_pandas()
    df["ts"] = df["timestamp"].astype("int64") / 1e3
    df["market"] = df["market"].astype(object)
    df["asset_id"] = df["asset_id"].astype(object)
    _hcache[name] = df
    return df


def window(cb: bytes, t1: float, t2: float):
    parts = []
    h = datetime.fromtimestamp(t1, timezone.utc).replace(minute=0, second=0, microsecond=0)
    missing = False
    while h.timestamp() <= t2:
        d = hour_df(h)
        if d is None:
            missing = True
        else:
            parts.append(d[d["market"] == cb])
        h = datetime.fromtimestamp(h.timestamp() + 3600, timezone.utc)
    if not parts:
        return None, True
    d = pd.concat(parts)
    return d[(d.ts >= t1) & (d.ts <= t2)].sort_values("ts"), missing


def main():
    L = float(sys.argv[1]) if len(sys.argv) > 1 else 10.0
    files = A.load_edgar()
    out = []
    lag_book, lag_trade = [], []
    stats = defaultdict(lambda: defaultdict(float))
    res_full = {r["slug"]: r for r in json.load(open(A.D / "markets_full.json"))}
    for e in A.market_rows():
        m = e["markets"][0]
        prices = [float(x) for x in json.loads(m["outcomePrices"])]
        if max(prices) < 0.99:
            continue
        win = prices.index(max(prices))
        te = A.edgar_time(e["slug"].split("-")[0], m["endDate"], files)
        if te is None or not (LO <= te - 1800 and te + 900 <= HI):
            continue
        toks = json.loads(m["clobTokenIds"])
        tb = [int(t).to_bytes(32, "big") for t in toks]
        cb = bytes.fromhex(m["conditionId"][2:])
        d, missing = window(cb, te - 1800, te + 900)
        if d is None or missing:
            stats["coverage"]["missing_hour"] += 1
            continue
        stats["coverage"]["markets"] += 1
        part = "early" if m["endDate"][:10] < A.SPLIT else "late"
        aft = d[d.ts >= te]
        if len(aft):
            lag_book.append(aft.ts.iloc[0] - te)
        tr = aft[aft.event_type == "last_trade_price"]
        if len(tr):
            lag_trade.append(tr.ts.iloc[0] - te)
        rate = (m.get("feeSchedule") or {}).get("rate") or 0.0
        rows = json.load(open(A.D / "tapes" / f"{m['conditionId']}.json"))
        pr = []
        for r in rows:
            t = r["timestamp"] - A.LAG
            oi, side, p = r["outcome_index"], r["side"], float(r["price"])
            if oi == win and side == "BUY":
                pr.append((t, p, float(r["size"]), oi, p))
            elif oi != win and side == "SELL":
                pr.append((t, 1 - p, float(r["size"]), oi, p))
        pr.sort()
        t0 = res_full[e["slug"]]["t0"]
        for name, start in (("edgar", te + L + 2), ("d5", t0 + 5)):
            offers = [x for x in pr if start <= x[0] < start + 600 and x[1] <= A.CAP]
            cost = 0.0
            for x in offers:
                room = 50 - cost
                if room <= 1e-9:
                    break
                take = min(x[2], room / x[1])
                cost += take * x[1]
                net = take * (1 - x[1] - A.fee(x[1], rate))
                # match to an L2 trade
                cand = d[(d.event_type == "last_trade_price") & (d.ts >= x[0] - 3) & (d.ts <= x[0] + 6)]
                cand = cand[(cand.asset_id == tb[x[3]])]
                cand = cand.assign(dp=(cand.price.astype(float) - x[4]).abs())
                cand = cand[cand.dp < 0.006].sort_values(["dp", "ts"])
                if not len(cand):
                    verdict = "no_l2_trade"
                    tx = None
                else:
                    tx = cand.ts.iloc[0]
                    between = d[(d.ts >= start) & (d.ts < tx - 1.0) & (d.event_type != "last_trade_price")]
                    verdict = "verified" if len(between) == 0 else ("posted_before_start" if tx < start else "book_changed")
                stats[(part, name)][verdict] += net
                stats[(part, name)][verdict + "_n"] += 1
                out.append({"slug": e["slug"], "part": part, "timing": name, "start_minus_edgar": round(start - te, 1),
                            "fill_q": round(x[1], 3), "net": round(net, 2),
                            "l2_trade_minus_edgar": None if tx is None else round(tx - te, 2), "verdict": verdict})
    lines = [f"L = {L}", f"coverage: {dict(stats['coverage'])}"]
    for nm, v in (("first book event after T_edgar (exchange time, s)", lag_book), ("first trade after T_edgar", lag_trade)):
        v = sorted(v)
        if v:
            lines.append(f"{nm}: n={len(v)} p10 {v[len(v)//10]:.1f} median {v[len(v)//2]:.1f} p90 {v[9*len(v)//10]:.1f}; "
                         f"share <= 15 s {sum(x <= 15 for x in v)/len(v):.2f}, <= 30 s {sum(x <= 30 for x in v)/len(v):.2f}")
    for k, v in stats.items():
        if k == "coverage":
            continue
        lines.append(f"{k}: " + ", ".join(f"{a} {b:.1f}" for a, b in sorted(v.items())))
    lines.append("")
    for r in out:
        lines.append(json.dumps(r))
    (A.O / "l2check.txt").write_text("\n".join(lines))
    print("\n".join(lines[:12]))


if __name__ == "__main__":
    main()
