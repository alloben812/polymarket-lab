# Auditor's own code: what share of the account's fill loss (28-29 Nov) any Hong Kong observation calendar of the protocol's
# shape could put inside windows, with hindsight (upper bounds, not a variant). Windows: obs minute k gates k-5..k+9 (mod 60).
import itertools, pandas as pd, numpy as np
LAB = "/home/user/polymarket-lab"; O = LAB + "/studies/gaps/rewards_yield_map/out/"
HKD = {133: ("2026-11-28 16:00", "2026-11-29 16:00"), 803: ("2026-11-27 16:00", "2026-11-28 16:00")}  # HK local day in UTC
for m in "PO":
    f = pd.read_csv(O + f"account_fills_report_{m}.csv")
    neg = f[f.pnl < 0]; tot = -neg.pnl.sum()
    hk = neg[neg.ci.isin([133, 803])].copy(); hk["moh"] = hk.minute % 60
    loss = np.zeros(60)
    for k, v in zip(hk.moh, -hk.pnl): loss[k] += v
    cov = lambda ks: set(((k + d) % 60) for k in ks for d in range(-5, 10))
    best = {}
    for n in (1, 2, 3):
        b = max((sum(loss[list(cov(ks))]), ks) for ks in itertools.combinations(range(60), n))
        best[n] = b
    print(f"model {m}: total loss {tot:.2f}, HK loss {hk.pnl.sum()*-1:.2f} ({-hk.pnl.sum()/tot:.1%})")
    for n, (v, ks) in best.items():
        print(f"  best {n} window(s)/hour {ks}: {v:.2f} = {v/tot:.1%} of total; minutes gated per HK hour {len(cov(ks))}")
    for n in (4, 6):
        ks = [int(round(i * 60 / n)) for i in range(n)]
        print(f"  evenly {n}/hour: coverage {len(cov(ks))}/60, share {sum(loss[list(cov(ks))])/tot:.1%}")
    hk["t"] = pd.to_datetime(hk.minute * 60, unit="s")
    inside = hk[[pd.Timestamp(HKD[c][0]) <= t < pd.Timestamp(HKD[c][1]) for c, t in zip(hk.ci, hk.t)]]
    print(f"  HK loss during the market's own HK observation day: {-inside.pnl.sum():.2f} = {-inside.pnl.sum()/tot:.1%} of total;"
          f" before it: {-(hk.pnl.sum()-inside.pnl.sum()):.2f}")
# D2 bound if every Hong Kong minute were gated: auditor's upper bound on HK quoted minutes = valid_q minutes (3345, a3_minutes.py)
for q in (1839, 3345):
    print(f"D2 if all HK quoted minutes gated, Q_HK={q}: P {(30+q)/16167:.1%}  O {(30+q)/16215:.1%}")
