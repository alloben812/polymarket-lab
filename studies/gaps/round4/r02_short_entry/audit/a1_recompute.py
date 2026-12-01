"""Auditor's independent recomputation of R4-02 deciding numbers (no import of executor code).
Uses R4-01's whole-record state-machine rows (rows_P/rows_O.parquet: per-minute inc, cap, comp0, valid_q, valid_s)
and R4-01's marked fills (fills_marked_P.csv). Exit rule implemented here from scratch.
usage: python3 -I a1_recompute.py"""
import json, numpy as np, pandas as pd
D = "/home/user/polymarket-lab/data/round4_r01_new_market_hours"
young = json.load(open(f"{D}/young_ci.json")); facts = json.load(open(f"{D}/facts.json"))
cols = ["ci","minute","valid_q","valid_s","comp0","inc","cap","quoted"]
out = {}
def load(model):
    R = pd.read_parquet(f"{D}/rows_{model}.parquet", columns=cols)
    R = R[R.ci.isin(young)].copy()
    R["age"] = R.minute - R.ci.map(lambda c: facts[str(c)]["created"]/60.0)
    return R.sort_values(["ci","minute"]).reset_index(drop=True)
FM = pd.read_csv(f"{D}/fills_marked_{'P'}.csv"); FMO = None
def stays(R, d=0, theta=10.0, L=120.0, comp=True):
    res = {}
    for c, g in R.groupby("ci"):
        vq = g[g.valid_q]
        if len(vq) == 0: res[c] = None; continue
        f = vq.minute.iloc[0]; e = f + d
        # scored-minute map: comp0 by minute where valid_s and comp0 not nan
        sc = g[(g.valid_s) & g.comp0.notna()].set_index("minute").comp0
        gg = g[(g.minute >= e) & (g.age < L)]
        x = None
        if comp:
            for t in gg.minute.values:
                prev = sc.get(t-1, np.nan)
                if prev == prev and prev >= theta: x = t; break
        last = x if x is not None else np.inf
        res[c] = (e, last)
    return res
def net(R, F, st, model):
    rew = ch = 0.0; ev_net = {}; nf = 0; fr = 0.0; frab = [0.0, 0.0]
    for c, s in st.items():
        ev = facts[str(c)]["event"]; ev_net.setdefault(ev, 0.0)
        if s is None: continue
        e, last = s
        g = R[(R.ci == c) & (R.minute >= e) & (R.minute <= last)]
        g = g[g.age < L_CUR[0]]
        r = float(g.inc.sum()); rew += r; ch += float(g.cap.sum())/60.0
        ff = F[(F.ci == c) & (F.minute >= e) & (F.minute <= last) & (F.age_min < L_CUR[0])]
        nf += len(ff); fr += ff.pnl_c.sum(); frab[0] += ff.pnl_a.sum(); frab[1] += ff.pnl_b.sum()
        ev_net[ev] += r + float(ff.pnl_c.sum())
    for e in set(facts[str(c)]["event"] for c in young): ev_net.setdefault(e, 0.0)
    return dict(reward=rew, fill_c=fr, fill_a=frab[0], fill_b=frab[1], fills=nf, ch=ch, net=rew+fr), ev_net
L_CUR = [120.0]
RP = load("P")
# coverage
cov = int(((RP.age >= 0) & (RP.age < 120) & RP.valid_q).sum()); out["coverage"] = cov; out["coverage_share"] = cov/(120*91)
# NET_6
L_CUR[0] = 360.0
s6 = stays(RP, 0, comp=False, L=360.0); n6, ev6 = net(RP, FM, s6, "P"); out["NET_6"] = n6
L_CUR[0] = 120.0
s0 = stays(RP, 0); nS, evS = net(RP, FM, s0, "P"); out["NET_S"] = nS
out["perch_S"] = nS["net"]/nS["ch"]; out["perch_6"] = n6["net"]/n6["ch"]; out["perch_ratio"] = out["perch_S"]/out["perch_6"]
out["S_over_6"] = nS["net"]/n6["net"]
evs = sorted(evS); v = np.array([evS[e] for e in evs]); out["n_events"] = len(evs)
rng = np.random.default_rng(20261201); idx = rng.integers(0, len(v), size=(2000, len(v))); bs = v[idx].sum(1)
out["p5"] = float(np.percentile(bs, 5)); out["p95"] = float(np.percentile(bs, 95))
rng7 = np.random.default_rng(7); bs7 = v[rng7.integers(0, len(v), size=(2000, len(v)))].sum(1); out["p5_seed7"] = float(np.percentile(bs7, 5))
pos = v[v > 0]; out["max_share"] = float(pos.max()/pos.sum()); out["max_share_event"] = evs[int(np.argmax(v))]
srt = np.sort(pos)[::-1]; out["top1_3_10"] = [float(srt[:k].sum()/pos.sum()) for k in (1,3,10)]
# d=5 approximation: truncation of the whole-record machine from e = f+5 (state carried from earlier minutes; see audit)
s5 = stays(RP, 5); n5, _ = net(RP, FM, s5, "P"); out["NET_S_d5_trunc"] = n5; out["KEEP5_trunc"] = n5["net"]/nS["net"]
# reasons
rs = [("empty" if s is None else ("comp" if np.isfinite(s[1]) else "age")) for s in s0.values()]
out["reasons"] = {k: rs.count(k) for k in set(rs)}
# per-market for comparison
pm = []
for c, s in s0.items():
    if s is None: pm.append((c, None, None)); continue
    pm.append((c, s[0], s[1] if np.isfinite(s[1]) else None))
pd.DataFrame(pm, columns=["ci","entry","exit_comp"]).to_csv("/home/user/polymarket-lab/studies/gaps/round4/r02_short_entry/audit/a_stays_d0.csv", index=False)
# model O
RO = load("O"); FO = pd.read_csv(f"{D}/fills_marked_O.csv")
L_CUR[0] = 360.0; nO6, _ = net(RO, FO, stays(RO, 0, comp=False, L=360.0), "O")
L_CUR[0] = 120.0; nOS, _ = net(RO, FO, stays(RO, 0), "O"); out["O_NET_S"] = nOS; out["O_NET_6"] = nO6
# missing exit bid count in the short stay (mark c)
json.dump(out, open("/home/user/polymarket-lab/studies/gaps/round4/r02_short_entry/audit/a1_numbers.json","w"), indent=1, default=float)
print(json.dumps(out, indent=1, default=float))
