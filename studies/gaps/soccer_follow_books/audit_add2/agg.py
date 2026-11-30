"""Audit re-aggregation of out/addendum2_orders.csv with own code. usage: python3 -I agg.py"""
import json, numpy as np, pandas as pd
S = "/home/user/polymarket-lab/studies/gaps/soccer_follow_books"
O = pd.read_csv(f"{S}/out/addendum2_orders.csv")
E = pd.read_csv(f"{S}/out/addendum2_events.csv")
SC = 1218 / 79 / 13.506
out = {}
o = O[(O["sample"] == "out")]
print("orders rows", len(O), "out rows", len(o))
print("events", len(E), (E["sample"] == "out").sum(), "real out", int(E[E["sample"] == "out"].real_move.sum()))
ev = E[E["sample"] == "out"].t0_minus_tq_s
print("tq median %.3f q1 %.3f q3 %.3f zero %.3f >1 %.3f >3 %.3f >10 %.3f >60 %.3f" % (ev.median(), ev.quantile(.25), ev.quantile(.75), (ev == 0).mean(),
      (ev > 1).mean(), (ev > 3).mean(), (ev > 10).mean(), (ev > 60).mean()))
rng = np.random.default_rng(7)
matches = sorted(o.match.unique()); mi = {m: i for i, m in enumerate(matches)}
IDX = rng.integers(0, len(matches), size=(2000, len(matches)))


def vec(x, col):
    v = np.zeros(len(matches))
    for m, s in x.groupby("match")[col].sum().items():
        v[mi[m]] += s
    return v


LEADS = [120, 60, 30, 10, 3, 1, 0.001]
tab = {}
for buyer, val in (("E0", "result_exit"), ("E0", "result_hold"), ("E1", "result_exit"), ("E2", "result_hold")):
    for cap in (0.02, 0.10):
        for B in (50, 500, 5000):
            for L in LEADS:
                x = o[(o.buyer == buyer) & (o.cap_over_best_ask == cap) & (o.size_usd == B) & (np.isclose(o.lead_s, L))]
                v = vec(x, val); d = vec(x, "dollars_filled")
                tot = v.sum(); fil = d.sum()
                bs = v[IDX].sum(1) * SC
                top = np.argsort(-v)[:5]
                key = f"{buyer}|{val}|{cap}|{B}|{L}"
                tab[key] = dict(n=len(x), sent=float(x.dollars_sent.sum()), filled=float(fil), c_per_usd=100 * tot / fil if fil else None,
                                week_k=tot * SC / 1000, lo=np.percentile(bs, 2.5) / 1000, hi=np.percentile(bs, 97.5) / 1000,
                                wo5_k=(tot - v[top].sum()) * SC / 1000, top5_share=float(v[top].sum() / tot) if tot > 0 else None,
                                top5=[matches[i] for i in top[:3]])
for k in ["E0|result_exit|0.02|50|120", "E0|result_exit|0.02|500|120", "E0|result_exit|0.02|5000|120", "E0|result_exit|0.02|50|10", "E0|result_exit|0.02|5000|10",
          "E0|result_exit|0.02|50|3", "E0|result_exit|0.02|5000|3", "E0|result_exit|0.02|50|1", "E0|result_exit|0.02|500|1", "E0|result_exit|0.02|5000|1", "E0|result_exit|0.02|50|0.001",
          "E0|result_exit|0.02|5000|0.001", "E0|result_exit|0.1|5000|0.001", "E0|result_hold|0.02|5000|120", "E1|result_exit|0.02|50|0.001", "E1|result_exit|0.02|5000|120",
          "E2|result_hold|0.02|5000|120", "E2|result_hold|0.02|50|0.001"]:
    t = tab[k]
    print(k, "n", t["n"], "fill%% %.0f" % (100 * t["filled"] / t["sent"]), "c/USD %+.1f" % t["c_per_usd"], "wk %+.1f [%+.1f, %+.1f] wo5 %+.1f top5share %.2f" % (
        t["week_k"], t["lo"], t["hi"], t["wo5_k"], t["top5_share"] or np.nan), t["top5"])
# precision
print("precision E0 exit cap0.02")
for B in (50, 500, 5000):
    row = []
    for L in LEADS:
        x = o[(o.buyer == "E0") & (o.cap_over_best_ask == 0.02) & (o.size_usd == B) & np.isclose(o.lead_s, L)]
        r = x[x.real_move]; n = x[~x.real_move]
        g = r.result_exit.sum() / r.dollars_filled.sum(); l = -n.result_exit.sum() / n.dollars_filled.sum()
        row.append("%.2f" % (l / (g + l)))
    print(B, row, "share real %.3f" % x.real_move.mean())
# per goal cluster (same match, t0 within 60 s) : how many markets per goal and what the prize is per goal
E["t0"] = pd.to_datetime(E.t0_utc)
eo = E[E["sample"] == "out"].sort_values(["match", "t0"]).copy()
cl = []; cid = -1; last = {}
for _, r in eo.iterrows():
    if r.match in last and (r.t0 - last[r.match][0]).total_seconds() <= 60:
        cl.append(last[r.match][1])
    else:
        cid += 1; cl.append(cid)
    last[r.match] = (r.t0 if r.match not in last or cl[-1] != last[r.match][1] else last[r.match][0], cl[-1])
eo["cluster"] = cl
print("out events", len(eo), "goal clusters", eo.cluster.nunique(), "markets per cluster", eo.groupby("cluster").size().value_counts().to_dict())
key = eo.set_index(["match", "t0_utc"]).cluster
o2 = o.copy(); o2["cluster"] = [key.get((m, t), -1) if not isinstance(key.get((m, t), -1), pd.Series) else key.get((m, t)).iloc[0] for m, t in zip(o2.match, o2.t0_utc)]
for B in (50, 500, 5000):
    for L in (120, 10, 1):
        x = o2[(o2.buyer == "E0") & (o2.cap_over_best_ask == 0.02) & (o2.size_usd == B) & np.isclose(o2.lead_s, L)]
        g = x.groupby("cluster").result_exit
        first = x.sort_values("market").groupby("cluster").result_exit.first()
        print(f"E0 exit {B} {L}s: all markets wk {x.result_exit.sum()*SC/1e3:+.1f}k; one market per goal (best) {g.max().sum()*SC/1e3:+.1f}k, (median-market) {g.median().sum()*SC/1e3:+.1f}k; per goal {x.result_exit.sum()/x.cluster.nunique():+.1f} USD; goals {x.cluster.nunique()}")
json.dump(tab, open(f"{S}/audit_add2/agg_out.json", "w"), indent=0, default=float)
