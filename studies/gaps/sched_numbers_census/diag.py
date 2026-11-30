"""Diagnostics (not strategies, counted in results): D1 Netflix pre-T pricing, D2 earnings around D, D3 eggs offsets."""
import json, statistics, collections
from datetime import datetime
from zoneinfo import ZoneInfo
import measure
ET = ZoneInfo("America/New_York")
S = json.load(open(f"{measure.D}/sample.json"))
M = json.load(open(f"{measure.OUT}/measure.json"))["new"]
out = {}
# D1
d1 = []
for e in [x for x in S["events"] if x["family"] == "netflix_top10"]:
    T = e["T"]
    for m in e["markets"]:
        rows, _ = measure.load_rows(m["cond"], m["outcomes"], m["winner"])
        if not rows:
            continue
        pre = [r for r in rows if r[0] < T]
        post = [r for r in rows if T <= r[0] <= T + 600]
        last = pre[-1][1] if pre else None
        won_yes = m["winner"] == "Yes"
        d1.append({"slug": m["slug"][:60], "winner": m["winner"], "last_wp_pre_T": last,
                   "n_post_600s": len(post), "last_pre_ago_s": (T - pre[-1][0]) if pre else None,
                   "post_min_wp": min((r[1] for r in post), default=None)})
yes_markets = [x for x in d1 if x["winner"] == "Yes"]
out["D1_netflix_winner_yes_last_wp_preT"] = sorted(x["last_wp_pre_T"] for x in yes_markets if x["last_wp_pre_T"] is not None)
out["D1_netflix_all_last_wp_preT_quantiles"] = statistics.quantiles([x["last_wp_pre_T"] for x in d1 if x["last_wp_pre_T"] is not None], n=10)
out["D1_netflix_markets"] = len(d1); out["D1_netflix_prints_within_600s_after_T"] = sum(x["n_post_600s"] for x in d1)
out["D1_netflix_min_last_pre_ago_s"] = sorted(x["last_pre_ago_s"] for x in yes_markets if x["last_pre_ago_s"] is not None)
# D2
d2 = []
for e in [x for x in S["events"] if x["family"] == "earnings_beat"]:
    ev = next(v for v in M["earnings_beat"]["events"] if v["slug"] == e["slug"])
    m = e["markets"][0]
    rows, _ = measure.load_rows(m["cond"], m["outcomes"], m["winner"])
    Dt = ev["D"]
    rec = {"slug": e["slug"][:50], "n_rows": len(rows), "D": Dt}
    if Dt:
        rec["D_et"] = datetime.fromtimestamp(Dt, ET).strftime("%m-%d %H:%M:%S")
        pre = [r[1] for r in rows if Dt - 1800 <= r[0] < Dt]
        rec["pre_median"] = statistics.median(pre) if pre else None
        rec["D_block_wp"] = [round(r[1], 3) for r in rows if r[0] == Dt][:6]
        rec["D_block_wb"] = [r[4] for r in rows if r[0] == Dt][:6]
        rec["next_120s_wp"] = [round(r[1], 3) for r in rows if Dt < r[0] <= Dt + 120][:8]
        rec["usd_D_block"] = round(sum(r[2] * (r[1] if r[4] else 1 - r[1]) for r in rows if r[0] == Dt), 1)
    else:
        # largest winner-side move: when did the last print below 0.75 happen
        lows = [r for r in rows if r[1] <= 0.75]
        rec["last_wp_le_075_et"] = datetime.fromtimestamp(lows[-1][0], ET).strftime("%m-%d %H:%M") if lows else None
        rec["first_wp"] = round(rows[0][1], 3) if rows else None
    d2.append(rec)
out["D2_earnings"] = d2
# D3
d3 = collections.Counter()
for e in [x for x in S["events"] if x["family"] == "eggs_cpi_avg_price" and x["T"]]:
    T = e["T"]
    for m in e["markets"]:
        rows, _ = measure.load_rows(m["cond"], m["outcomes"], m["winner"])
        for b, wp, z, w, wb in rows:
            if wb and wp < 0.95 and T <= b <= T + 123:
                off = b - 3 - T
                key = "<=5" if off <= 5 else "6-10" if off <= 10 else "11-15" if off <= 15 else "16-20" if off <= 20 else "21-60" if off <= 60 else "61-120"
                d3[key] += z * (1 - wp) - 0.01 * wp * (1 - wp) * z
out["D3_eggs_profit_by_match_offset"] = dict(d3)
json.dump(out, open(f"{measure.OUT}/diag.json", "w"), indent=1)
print(json.dumps({k: v for k, v in out.items() if k != "D2_earnings"}, indent=0)[:2500])
for r in d2: print(r)
