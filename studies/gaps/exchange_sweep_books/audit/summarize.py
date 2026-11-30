"""Summarise the auditor's recomputation over all processed hours: per family totals of the protocol measures,
the auditor's event-follower (no future), the relaxed-event diagnostic and the thin-book share of notional.
usage: python3 -I summarize.py <audit_out_dir> <out_json>
"""
import sys, glob, json
import numpy as np

ao, outp = sys.argv[1:3]
S = {}
for f in sorted(glob.glob(f"{ao}/2026-*.json")):
    A = json.load(open(f))
    for fam, v in A["fam"].items():
        s = S.setdefault(fam, {"hours": 0, "hours_with_events": 0, "events": 0, "conf": 0, "stale0": 0.0, "stale5": 0.0, "stale60": 0.0,
                               "ub50_5": 0.0, "rt_n": 0, "rt_pnl": 0.0, "ef_n": 0, "ef_filled": 0, "ef_pnl": 0.0, "ef_by_hour": [],
                               "rx_n": 0, "rx_stale60_5": 0.0, "rx_ef_n": 0, "rx_ef_pnl": 0.0, "rx_hours": 0,
                               "notional": 0.0, "notional_thin": 0.0})
        s["hours"] += 1
        if v["events"]:
            s["hours_with_events"] += 1
        for k in ("events", "conf", "rt_n", "ef_n", "ef_filled"):
            s[k] += v[k]
        s["stale0"] += v["stale"]["0"]; s["stale5"] += v["stale"]["5"]; s["stale60"] += v["stale"]["60"]
        s["ub50_5"] += v["ub50_5"]; s["rt_pnl"] += v["rt_pnl"]; s["ef_pnl"] += v["ef_pnl"]
        if v["ef_n"]:
            s["ef_by_hour"].append([A["tag"], v["ef_n"], round(v["ef_pnl"], 1)])
        s["notional"] += v["notional"]; s["notional_thin"] += v["notional_thin"]
        if "rx_n" in v:
            s["rx_hours"] += 1
            for k in ("rx_n", "rx_ef_n"):
                s[k] += v[k]
            s["rx_stale60_5"] += v["rx_stale60_5"]; s["rx_ef_pnl"] += v["rx_ef_pnl"]
for fam, s in S.items():
    h = [x[2] for x in s["ef_by_hour"]]
    s["ef_hours_positive"] = int(sum(1 for x in h if x > 0))
    s["thin_share"] = round(s["notional_thin"] / s["notional"], 3) if s["notional"] else None
    # per-hour bootstrap of the event-follower total (hours as clusters)
    if len(h) > 1:
        rng = np.random.default_rng(7)
        bs = [rng.choice(h, len(h)).sum() for _ in range(2000)]
        s["ef_ci95_total"] = [round(float(np.percentile(bs, 2.5)), 1), round(float(np.percentile(bs, 97.5)), 1)]
json.dump(S, open(outp, "w"), indent=1, default=float)
for fam, s in S.items():
    print(fam, {k: (round(v, 1) if isinstance(v, float) else v) for k, v in s.items() if k != "ef_by_hour"})
    print("   ef by hour", s["ef_by_hour"])
