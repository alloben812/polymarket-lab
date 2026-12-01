"""Auditor's integrity checks and secondary numbers (own code; uses recompute.py of the audit only)."""
import csv, gzip, json, os, sys, importlib.util
from collections import defaultdict, Counter
A = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("rc", os.path.join(A, "recompute.py"))
rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)
S = rc.S
sys.path.insert(0, os.path.normpath(os.path.join(S, "..", "..", "econ_release_lag")))
import release_calendar as cal  # frozen calendar file of an earlier study (data, not executor code)
sys.path.pop(0)

out = {}
# 1. P check: economics vs calendar (id + pattern match), counters vs gamma endDate of markets
calT = {}
for r in cal.R: calT.setdefault(r["id"], set()).add(r["T"])
bad = []
for l in rc.ladders:
    if l["family"] == "economics":
        ids = [r for r in cal.R if r["pattern"].search(l["event"])]
        Ts = {r["T"] for r in ids}
        if int(l["P"]) not in Ts or len(Ts) != 1: bad.append(("econ", l["event"], l["P"], sorted(Ts)))
    elif l["family"] == "counters":
        ev = rc.event(l["event"])
        ends = Counter(rc.ts(m.get("endDate")) for m in ev["markets"])
        e = ends.most_common(1)[0][0]
        if int(l["P"]) != int(e) or len(ends) > 1: bad.append(("cnt", l["event"], l["P"], dict(ends)))
    if int(l["T6"]) != int(l["P"]) - 21600 or int(l["T24"]) != int(l["P"]) - 86400: bad.append(("T", l["event"]))
out["P_mismatch"] = bad[:20]; out["P_mismatch_n"] = len(bad)

# 2. markets.csv vs events json: completeness and yes token mapping; ladder criteria
mm = 0; miss = 0; nl = 0
for l in rc.ladders:
    ev = rc.event(l["event"])
    rows = {r["cid"]: r for r in rc.mk[l["event"]]}
    if not ev.get("negRisk") or len(ev["markets"]) < 3: nl += 1
    for m in ev["markets"]:
        r = rows.get(m["conditionId"])
        if r is None: miss += 1; continue
        oc = rc.jl(m["outcomes"]); tk = rc.jl(m["clobTokenIds"])
        if r["yes_token"] != tk[[o.lower() for o in oc].index("yes")]: mm += 1
out["markets_missing_from_csv"] = miss; out["yes_token_mismatch"] = mm; out["not_ladder"] = nl

# 3. price points: tokens without an entry; any point used after T-1800 impossible by rule; max ts vs P-6h
noent = 0; late = 0; tot = 0
for l in rc.ladders:
    if l["family"] == "weather-temp": continue
    for r in rc.mk[l["event"]]:
        tot += 1
        seq = rc.pts.get((l["event"], r["yes_token"]))
        if seq is None: noent += 1; continue
        if seq and seq[-1][0] > int(l["P"]) - 21600: late += 1
out["tokens_total_ec"] = tot; out["tokens_no_points_entry"] = noent; out["tokens_with_point_after_P-6h"] = late

# history missing per ladder (report): no bucket has any point in [T-3h, T-1800] for v4 -> count; and <3
hm0 = hm3 = 0; nrep = 0
for l in rc.ladders:
    if l["period"] != "report" or l["family"] == "weather-temp": continue
    nrep += 1
    T, bks = rc.ladder_state(l, 6)
    if len(bks) == 0: hm0 += 1
    if len(bks) < 3: hm3 += 1
out["report_ladders"] = nrep; out["hist_none"] = hm0; out["hist_lt3"] = hm3

EC = ("economics", "counters")
# 4. v4 report detail
rows = rc.run("report", EC, 4)
pl = [r for r in rows if r["status"] == "placed"]
# compare with executor orders
ex = {}
for r in csv.DictReader(open(os.path.join(S, "out", "orders_report_main.csv"))):
    if r["variant"].startswith("v4") and r["status"] == "placed":
        ex[r["event"]] = float(r["net_ladder"])
d = [abs(ex.get(r["event"], 99) - r["net"]) for r in pl]
out["v4_events_match"] = (set(ex) == {r["event"] for r in pl}, max(d))
# per-family, per-month
fam = defaultdict(list)
for r in pl: fam[r["family"]].append(r["net"])
out["v4_by_family"] = {k: (len(v), sum(v) / len(v), sum(v)) for k, v in fam.items()}
# top market / day concentration
day = defaultdict(float)
for r in pl: day[r["T"] // 86400] += r["net"]
out["v4_top_day"] = sorted(day.values())[-3:]
out["v4_top_ladder"] = sorted(r["net"] for r in pl)[-3:]
out["v4_bottom_ladder"] = sorted(r["net"] for r in pl)[:3]
out["v4_wins"] = sum(1 for r in pl if r["net"] > 0)
# losing fills included: count of negative net ladders
out["v4_losses"] = sum(1 for r in pl if r["net"] < 0)
# notlive tape coverage
nl = [r for r in rows if r["status"] == "notlive"]
cov = []
for r in nl:
    T, bks = rc.ladder_state(next(l for l in rc.ladders if l["event"] == r["event"]), 6)
    # find modal cid again
    mod = max(bks, key=lambda b: b["pr"])
    tp = rc.tape(mod["cid"])
    cov.append((r["event"][:40], len(tp), (tp[0] - (T - 21600)) / 3600 if tp else None, (tp[-1] - T) / 3600 if tp else None))
out["notlive_tape_cover_hours(first-(T-6h), last-T)"] = cov
# discovery cut
disc = set(open(os.path.join(S, "out", "discovery_economics_events.txt")).read().split()) | set(open(os.path.join(S, "out", "discovery_elon_events.txt")).read().split())
oo = [r["net"] for r in pl if r["event"] not in disc]
out["oos"] = (len(oo), sum(oo) / len(oo) if oo else None)
out["oos_summary"] = rc.summ([r for r in pl if r["event"] not in disc])
# rule variants
for name, kw in (("noliv", dict(live_on=False)), ("c0", dict(c=0.0)), ("c02", dict(c=0.02)), ("fee04", dict(rate=0.04))):
    s = rc.summ(rc.run("report", EC, 4, **kw)); out["alt_" + name] = {k: s[k] for k in ("n", "D1", "D2_p5", "D3a", "D3b")}
# control
for per in ("tune", "report"):
    s = rc.summ(rc.run(per, ("weather-temp",), 4)); out["control_" + per] = {k: s.get(k) for k in ("n", "D1", "D2_p5", "total")}
# hit rate (report, H6, >=3 buckets)
hr = defaultdict(lambda: [0, 0.0, 0.0])
for r in rows:
    if r.get("modal_pr") is None: continue
    for k in ("all", r["family"]):
        hr[k][0] += 1; hr[k][1] += r["modal_yes"]; hr[k][2] += r["modal_pr"]
out["hit"] = {k: (v[0], v[1] / v[0], v[2] / v[0]) for k, v in hr.items()}
# tune selection
tv = [rc.summ(rc.run("tune", EC, vi), boot=False)["D1"] for vi in range(8)]
out["tune_D1"] = tv; out["tune_argmax"] = max(range(8), key=lambda i: (tv[i], -i))
json.dump(out, open(os.path.join(A, "checks_out.json"), "w"), indent=1, default=str)
for k, v in out.items(): print(k, v)
