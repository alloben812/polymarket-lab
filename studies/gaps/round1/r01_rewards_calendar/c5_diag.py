"""RND1-01 post-hoc diagnostics (decide nothing): reading B (hold) of the gate, unbuilt-calendar fill timing, account path comparison."""
import os as _os
LAB = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../../.."))
HERE = _os.path.dirname(_os.path.abspath(__file__))
import collections, json, sys
import numpy as np, pandas as pd
sys.path.insert(0, HERE)
import c3_account as A
OUT = HERE + "/out"
cal = json.load(open(LAB + "/data/r01_rewards_calendar/calendar.json"))
STATUS = {int(k): v["status"] for k, v in cal.items()}
CM = A.load_comp_med()
PC = A.Period("2026-11-26", "2026-11-27", CM); PR = A.Period("2026-11-28", "2026-11-29", CM)
SYM = {"narrow": (2, 5), "default": (5, 10), "wide": (10, 20)}
rows = []
for sym, (pre, post) in SYM.items():
    G = A.build_gate(cal, pre, post)
    for per, P in (("choice", PC), ("report", PR)):
        for mo, k in ((False, "P"), (True, "O")):
            rab = A.account(P, mo, gate=G, thin=True, adverse=True, hold=True)[0]
            rns = A.account(P, mo, gate=G, hold=True)[0]
            rows.append(dict(sym=sym, period=per, model=k, D3_hold=rab["usd_per_day"], D3_reward=rab["reward_per_day"], D3_fill=rab["fill_result_per_day"],
                             nostress_hold=rns["usd_per_day"], nostress_reward=rns["reward_per_day"], nostress_fill=rns["fill_result_per_day"]))
H = pd.DataFrame(rows); H.to_csv(OUT + "/reading_B_hold.csv", index=False); print(H.round(3).to_string(index=False), flush=True)

# fill timing of the unbuilt-calendar markets (U), ungated account, 28-29, P and O
for mo, k in ((False, "P"), (True, "O")):
    r, F, rw, lg = A.account(PR, mo, log=True)
    nf = F[F.pnl < 0]; tot = -nf.pnl.sum()
    u = nf[[STATUS.get(int(c), "V") == "U" for c in nf.ci]]
    mh = (u.minute.values % 60)
    loss_by_min = collections.Counter()
    for m_, v in zip(mh, u.pnl):
        loss_by_min[int(m_)] += -v
    best1 = max(sum(v for m_, v in loss_by_min.items() if ((m_ - kk + 5) % 60) < 15) for kk in range(60))
    best2 = max(sum(v for m_, v in loss_by_min.items() if (((m_ - k1 + 5) % 60) < 15) or (((m_ - k2 + 5) % 60) < 15))
                for k1 in range(60) for k2 in range(k1 + 1, 60))
    print(k, "U fill loss", round(-u.pnl.sum(), 2), "of", round(tot, 2), "fills", len(u), "distinct minute-of-hour", len(loss_by_min),
          "| hindsight max share captured by ONE 15-min window per hour: D1 <=", round(best1 / tot, 3),
          "| by TWO 15-min windows per hour: D1 <=", round(best2 / tot, 3), flush=True)
    pd.DataFrame(sorted(loss_by_min.items()), columns=["minute_of_hour_utc", "fill_loss_usd"]).to_csv(OUT + f"/unbuilt_fill_loss_by_minute_{k}.csv", index=False)
    print(" fills of U markets by hour utc", dict(collections.Counter(((u.minute.values // 60) % 24).tolist())), flush=True)

# account path comparison under (a)+(b), model P, 28-29: ungated vs gated (default widths, reading A)
G = A.build_gate(cal, 5, 10)
def per_market(P, gate, mo=False):
    r, F, rw, _ = A.account(P, mo, gate=gate, thin=True, adverse=True)
    d = collections.Counter()
    for c_, v in zip(rw.ci, rw.reward): d[int(c_)] += v
    for c_, v in zip(F.ci, F.pnl): d[int(c_)] += v
    return d, r
d0, r0 = per_market(PR, None); d1, r1 = per_market(PR, G)
q = {c: json.load(open(LAB + "/data/rewards_yield_map/candidates.json"))
     for c in []}
rows = [dict(ci=c, fam=A.M[c]["fam"], net_ungated_ab=d0.get(c, 0.0), net_gated_ab=d1.get(c, 0.0)) for c in sorted(set(d0) | set(d1))]
PM = pd.DataFrame(rows); PM["diff"] = PM.net_gated_ab - PM.net_ungated_ab
PM.to_csv(OUT + "/path_comparison_ab_P.csv", index=False)
print(PM.round(2).to_string(index=False)); print("totals per day", round(sum(d0.values()) / 2, 2), round(sum(d1.values()) / 2, 2), flush=True)
