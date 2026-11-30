"""Diagnostics (not strategies): per-release print timelines around T for the series that carry the pool, and for
class N the winner-buyable prints in the 120 s BEFORE the anchor D (the anchor excludes them by construction).
Output: out/diag.json"""
import json, collections, runpy, sys, io

_buf = io.StringIO(); _old = sys.stdout; sys.stdout = _buf
G = runpy.run_path("/home/user/polymarket-lab/studies/gaps/macro_nonus_race/measure.py")
sys.stdout = _old
MK, REL = G["MK"], G["REL"]
fee = G["fee"]
out = {"timelines": {}, "classN_pre_anchor": {}}
for rid in ("UK-CPI-oct", "UK-CPI-sep", "RBNZ-oct", "JP-GDP-q3", "JP-GDP-q2", "UK-GDP-q3", "CBR-oct", "CBR-sep",
            "DE-GDP-q3", "CA-GDP-aug", "CA-GDP-jun", "BOI-aug", "BOI-sep", "AR-CPI-oct", "KR-GDP-q3", "BANXICO-nov"):
    ms = [m for m in MK if m["release"] == rid]
    ev = []
    for m in ms:
        q = m["slug"][-40:]
        for b, wp, z, w, wb in m["b"]:
            if -10 <= b <= 40 and z * min(wp, 1 - wp) >= 1:
                ev.append((b, "W" if wb else "L", round(wp, 3), round(z, 1), w[:10], q))
    ev.sort()
    out["timelines"][rid] = ev[:80]
for rid, v in REL.items():
    if v["cls"] != "N" or v["A"] is None:
        continue
    ms = [m for m in MK if m["release"] == rid]
    pre = [(b, round(wp, 3), round(z, 1), w[:10]) for m in ms for b, wp, z, w, wb in m["b"]
           if -120 <= b < 0 and wb and wp < 0.95]
    prof = sum(z * (1 - wp) - fee(wp, z) for b, wp, z, w in pre)
    out["classN_pre_anchor"][rid] = {"prints": len(pre), "profit_if_winner": round(prof, 1),
                                    "first_b": min((p[0] for p in pre), default=None), "sample": sorted(pre)[:12]}
json.dump(out, open("/home/user/polymarket-lab/studies/gaps/macro_nonus_race/out/diag.json", "w"), indent=0)
for k, v in out["classN_pre_anchor"].items():
    print(k, v["prints"], v["profit_if_winner"], v["first_b"])
for rid in ("UK-CPI-oct", "RBNZ-oct", "JP-GDP-q3"):
    print(rid)
    for e in out["timelines"][rid][:30]:
        print("  ", e)

# ---- China CPI around 01:30:00 UTC (post-hoc descriptive check: NBS publishes at 09:30 Beijing; not a strategy cell)
import time as _t
cn = {}
for rid in ("CN-CPI-jul", "CN-CPI-aug", "CN-CPI-sep", "CN-CPI-oct"):
    ms = [m for m in MK if m["release"] == rid]
    allr = sorted((ts, wp, z, w, wb, m["slug"][-30:]) for m in ms for ts, wp, z, w, wb in m["rows"])
    # candidate days: every 01:30:00 UTC within the tape span
    days = sorted({ts - (ts % 86400) + 5400 for ts, *_ in allr})
    best = None
    for T0 in days:
        win = [r for r in allr if T0 - 60 <= r[0] <= T0 + 120]
        st = [r for r in win if r[0] >= T0 and r[4] and r[1] < 0.95]
        prof = sum(r[2] * (1 - r[1]) - fee(r[1], r[2]) for r in st)
        if best is None or prof > best[1]:
            best = (T0, prof, win)
    T0, prof, win = best
    cn[rid] = {"T0_utc": _t.strftime("%Y-%m-%d %H:%M:%S", _t.gmtime(T0)), "stale_profit_0_120s": round(prof, 1),
               "first_stale_b": min((r[0] - T0 for r in win if r[0] >= T0 and r[4] and r[1] < 0.95), default=None),
               "prints": [(r[0] - T0, "W" if r[4] else "L", round(r[1], 3), round(r[2], 1), r[3][:10], r[5]) for r in win
                          if r[2] * min(r[1], 1 - r[1]) >= 1][:40]}
out["china_cpi_0130"] = cn
json.dump(out, open("/home/user/polymarket-lab/studies/gaps/macro_nonus_race/out/diag.json", "w"), indent=0)
for k, v in cn.items():
    print(k, v["T0_utc"], v["stale_profit_0_120s"], v["first_stale_b"])
    for p in v["prints"][:14]:
        print("   ", p)

# ---- wrong-side takers after T (class F, blocks 0..33): loser bought below 0.95 equivalent; what a mapping error costs
wrong = collections.defaultdict(lambda: [0.0, 0.0, 0])
for m in MK:
    if m["cls"] != "F":
        continue
    for b, wp, z, w, wb in m["b"]:
        if 0 <= b <= 33 and (not wb) and wp > 0.05:
            lp = 1 - wp  # price paid for the loser
            wrong[m["release"]][0] += z * lp
            wrong[m["release"]][1] += z * lp + 0.01 * lp * (1 - lp) * z  # amount lost (loser pays 0)
            wrong[m["release"]][2] += 1
out["wrong_side_0_30s"] = {k: [round(v[0], 1), round(v[1], 1), v[2]] for k, v in sorted(wrong.items(), key=lambda kv: -kv[1][1])}
json.dump(out, open("/home/user/polymarket-lab/studies/gaps/macro_nonus_race/out/diag.json", "w"), indent=0)
tot = sum(v[1] for v in wrong.values())
print("wrong-side loss 0-30 s, class F:", round(tot, 1), "in", len(wrong), "releases; top:", list(out["wrong_side_0_30s"].items())[:6])
