"""Step 2 and 3: T1 reproduction of the main run's 200 USD account (must give 0.781 / 0.601 / 0.434 / 0.254 at 50 USD) and the match check at 2 s and 5 s.
Writes out/check200_T1.json, out/match_check_5s.csv, out/match_check.json. python3 -I a2_check200.py"""
import sys, os, json, csv, collections, math, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from a1_common import *

evs, alive, nproc, SC = load()
games = sorted(set((e["game"] or e["cid"]) for e in alive))
k_half = math.ceil(len(alive) / 2)
half_of = {e["cid"]: (0 if i < k_half else 1) for i, e in enumerate(alive)}
print("events", len(evs), "alive", len(alive), "games", len(games), "SC", SC, flush=True)
sims1 = make_sims(alive, False)
out = {}
for p in PS:
    for B in BS:
        res, peak = run_account(placed_orders(alive, sims1, p), B, 200)
        c = cell_stats(res, peak, alive, sims1, SC, p, B, 200, games, half_of, with_boot=(B == 50))
        out[f"{p}_{B}"] = {k: v for k, v in c.items() if k != "fam"}
        print(p, B, "D3 %.3f" % c["D3"], "halves %.3f %.3f" % (c["half1"], c["half2"]), "taken", c["taken"], "fill", c["with_fill"], "peak %.1f" % peak,
              "boot", ("%.3f %.3f" % (c["g_boot5"], c["g_boot95"])) if B == 50 else "", flush=True)
json.dump(out, open(OUT + "check200_T1.json", "w"), indent=1)
ok = all(abs(out[f"{p}_50"]["D3"] - v) < 0.0005 for p, v in zip(PS, (0.781, 0.601, 0.434, 0.254)))
print("REPRODUCED" if ok else "NOT REPRODUCED", flush=True)

# ---- match check at 2 s and 5 s on the main run's 20 validation markets
val = sim2.validation_set(evs)
rows = []
tot = collections.Counter()
for e in val:
    t = get_tape_both(e["cid"])
    if t is None or t.get("rows") is None or t.get("back_to", e["h0"]) > e["h0"]:
        print("validation tape missing/short", e["cid"][:12]); continue
    r = U.loc[e["cid"]]
    pr = e["prints"]
    n = 0; k = collections.Counter(); ks5 = 0
    for x in t["rows"]:
        tms = int(x["ts"]) * 1000
        if not (e["h0"] <= tms <= e["h1"]): continue
        n += 1
        px = int(round(float(x["price"]) * 10000)); sz = float(x["size"])
        tok = 0 if x["token"] == r.tok0 else 1
        asset = 2 * e["m"] + tok; other = 2 * e["m"] + 1 - tok
        m = (np.abs(pr[5] - sz) <= np.maximum(1e-6, 1e-3 * sz)) & (((pr[3] == asset) & (pr[4] == px)) | ((pr[3] == other) & (pr[4] == 10000 - px)))
        for name, col, tol in (("ts2", pr[1], 2000), ("ts5", pr[1], 5000), ("rt2", pr[0], 2000), ("rt5", pr[0], 5000)):
            if (m & (np.abs(col - tms) <= tol)).any(): k[name] += 1
        # side agreement at 5 s
        mm = m & (np.abs(pr[1] - tms) <= 5000)
        for j in np.nonzero(mm)[0]:
            same = int(pr[3][j]) == asset
            side = ("BUY" if pr[6][j] > 0.5 else "SELL")
            if (same and side == x["side"]) or ((not same) and side != x["side"]): ks5 += 1; break
    rows.append(dict(part=e["part"], fam=e["fam"], market=e["cid"][:12], api_in_coverage=n, matched_ts2=k["ts2"], matched_ts5=k["ts5"], matched_rt2=k["rt2"], matched_rt5=k["rt5"], matched_ts5_side=ks5, archive_prints=int(pr.shape[1])))
    tot["n"] += n
    for kk in ("ts2", "ts5", "rt2", "rt5"): tot[kk] += k[kk]
    tot["side5"] += ks5
    tot["arch"] += int(pr.shape[1])
w = csv.DictWriter(open(OUT + "match_check_5s.csv", "w", newline=""), fieldnames=list(rows[0].keys()))
w.writeheader(); w.writerows(rows)
mc = dict(markets=len(rows), api_trades=tot["n"], matched_ts2=tot["ts2"], matched_ts5=tot["ts5"], matched_rt2=tot["rt2"], matched_rt5=tot["rt5"], matched_ts5_side=tot["side5"], archive_prints=tot["arch"],
          share_ts2=tot["ts2"] / tot["n"], share_ts5=tot["ts5"] / tot["n"], share_rt5=tot["rt5"] / tot["n"], markets_ge90_ts5=sum(1 for r in rows if r["matched_ts5"] >= 0.9 * r["api_in_coverage"]),
          per_market_median_ts5=float(np.median([r["matched_ts5"] / r["api_in_coverage"] for r in rows])), t2_holds=bool(tot["ts5"] / tot["n"] >= 0.90), reproduced_200=ok)
json.dump(mc, open(OUT + "match_check.json", "w"), indent=1)
print(json.dumps(mc), flush=True)
print("time", time.strftime("%H:%M:%S", time.gmtime()))
