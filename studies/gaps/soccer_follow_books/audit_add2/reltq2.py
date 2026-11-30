"""Audit: source Y s ahead of the quotes' first move (tq): weekly prize with match-bootstrap interval, w/o 5 best matches, break-even precision. usage: python3 -I reltq2.py"""
import numpy as np, pandas as pd, json
S = "/home/user/polymarket-lab/studies/gaps/soccer_follow_books"
O = pd.read_csv(f"{S}/out/addendum2_orders.csv"); SC = 1218 / 79 / 13.506
o = O[(O["sample"] == "out") & (O.buyer == "E0") & (O.cap_over_best_ask == 0.02)].copy()
ms = sorted(O[O["sample"] == "out"].match.unique()); mi = {m: i for i, m in enumerate(ms)}
IDX = np.random.default_rng(11).integers(0, len(ms), size=(2000, len(ms)))
res = {}
for B in (50, 500, 5000):
    x = o[o.size_usd == B]
    for Y in (0, 1, 3, 10):
        y = x[x.lead_s <= x.t0_minus_tq_s + Y + 1e-9]
        p = y.sort_values("lead_s").groupby(["match", "market", "t0_utc"]).tail(1)
        v = np.zeros(len(ms))
        for m, s in p.groupby("match").result_exit.sum().items():
            v[mi[m]] += s
        bs = v[IDX].sum(1) * SC
        top = np.argsort(-v)[:5]
        r = p[p.real_move]; n = p[~p.real_move]
        g = r.result_exit.sum() / r.dollars_filled.sum(); l = -n.result_exit.sum() / n.dollars_filled.sum()
        res[f"{B}|{Y}"] = dict(week_k=v.sum() * SC / 1e3, lo=np.percentile(bs, 2.5) / 1e3, hi=np.percentile(bs, 97.5) / 1e3, wo5=(v.sum() - v[top].sum()) * SC / 1e3,
                               c_usd=100 * p.result_exit.sum() / p.dollars_filled.sum(), fill=p.dollars_filled.sum() / p.dollars_sent.sum(), gain=100 * g, loss=100 * l, breakeven=l / (g + l))
        t = res[f"{B}|{Y}"]
        print(f"{B} USD, {Y} s ahead of tq: {t['week_k']:+.1f}k [{t['lo']:+.1f}, {t['hi']:+.1f}] w/o5 {t['wo5']:+.1f}k; {t['c_usd']:+.1f}c/USD; fill {100*t['fill']:.0f}%; gain real {t['gain']:+.1f}c loss other {t['loss']:+.1f}c; break-even precision {t['breakeven']:.2f}")
json.dump(res, open(f"{S}/audit_add2/reltq2_out.json", "w"), indent=0)
