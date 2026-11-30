"""Independent recompute of the egg-ladder stale pool (rank 4 in results.md) from raw tapes, own code, no import of measure.py.
Also: (a) split by BUY-winner vs SELL-loser, (b) cell P with the 5-s window replaced by a resting order (120 s),
(c) the July event with its true CPI second (2026-08-12 12:30 UTC)."""
import gzip, json, collections
R = "/home/user/polymarket-lab/data/gaps_sched_census"
S = json.load(open(f"{R}/sample.json"))
RATE = 0.01
JULY_T = 1786537800  # 2026-08-12 08:30 ET = 12:30 UTC (own calendar, not in econ cache)
def tapes(e):
    out = []
    for m in e["markets"]:
        d = json.load(gzip.open(f"{R}/tapes/{m['cond']}.json.gz"))
        out.append((m, d["rows"]))
    return out
def classify_row(row, winner):
    ts, side, oi, o, p, z, w = row
    is_w = (o == winner)
    wp = p if is_w else 1 - p
    wb = (side == "BUY" and is_w) or (side == "SELL" and not is_w)
    return ts, wp, z, w, wb, side
tot = 0
for e in S["events"]:
    if e["family"] != "eggs_cpi_avg_price": continue
    T = e["T"] or JULY_T
    tag = "" if e["T"] else " (T=true CPI second, not in study)"
    pool = collections.defaultdict(float); buy = sell = 0.0
    fills = []   # stale prints, any time in 0..300 s after T
    for m, rows in tapes(e):
        for r in rows:
            ts, wp, z, w, wb, side = classify_row(r, m["winner"])
            if not wb or wp >= 0.95 or ts < T: continue
            prof = z*(1-wp) - RATE*wp*(1-wp)*z
            if ts <= T + 123:
                for W in (1, 5, 30, 120):
                    if ts <= T + W + 3: pool[W] += prof
                if side == "BUY": buy += prof
                else: sell += prof
            if ts <= T + 300: fills.append((ts - T, wp, z, w, m["q"][-30:]))
    print(e["slug"][-25:], tag, {k: round(v,1) for k,v in pool.items()}, "buy-winner", round(buy,1), "sell-loser", round(sell,1))
    print("   stale prints (block offset s, wp, shares, wallet4):", [(a, round(b,3), round(c,1), d[:6]) for a,b,c,d,_ in sorted(fills)][:12])
    if e["T"]: tot += pool[120]
print("sum pool120 over the 3 events with T:", round(tot,1))
