"""Own re-aggregation of out/addendum_orders.csv + attacks. usage: python3 -I agg.py <data_dir> <csv>"""
import sys, json, glob, numpy as np, pandas as pd
D, CSVP = sys.argv[1:3]
A = pd.read_csv(CSVP)
ph = json.load(open(f"{D}/planned_hours.json")); cand = ph["candidates"]
weeks = (pd.Timestamp(cand[-1].replace("T", " ")) - pd.Timestamp(cand[0].replace("T", " "))).total_seconds() / (7 * 86400)
SC = len(cand) / 79 / weeks
O = A[A["sample"] == "out"].copy()
rng = np.random.default_rng(7)
matches = sorted(O.match.unique()); mi = {m: i for i, m in enumerate(matches)}
IDX = rng.integers(0, len(matches), size=(2000, len(matches)))
def cell(x, col):
    v = np.zeros(len(matches)); g = x.groupby("match")[col].sum()
    for m, s in g.items(): v[mi[m]] = s
    bs = v[IDX].sum(1) * SC
    f = x.dollars_filled.sum()
    return dict(tried=len(x), filled=int((x.shares > 0).sum()), week=x[col].sum() * SC, lo=np.percentile(bs, 2.5), hi=np.percentile(bs, 97.5),
                per_usd=x[col].sum() / f if f else np.nan, fill_share=f / x.dollars_sent.sum(),
                slip_c=100 * ((x.mean_price - x.best_ask) * x.shares).sum() / x.shares.sum() if x.shares.sum() else np.nan)
out = {"scale_week_per_sample_usd": SC, "weeks": weeks, "n_events_out": int(O.drop_duplicates(["market", "t0_utc"]).shape[0]),
       "n_matches_out_with_orders": len(matches)}
T = {}
for b in ("B0", "S1", "S2"):
    for d in (5, 15, 30, 60, 120):
        for s in (50, 500, 5000):
            x = O[(O.buyer == b) & (O.delay_s == d) & (O.size_usd == s)]
            T[f"{b} d{d} {s}"] = {"exit": cell(x, "result_exit") if b != "S2" else None, "hold": cell(x, "result_hold")}
out["table"] = {k: {kk: ({a: round(float(c), 4) for a, c in vv.items()} if vv else None) for kk, vv in v.items()} for k, v in T.items()}
# precision
prec = {}
for d in (5, 30, 120):
    for s in (50, 500, 5000):
        x = O[(O.buyer == "B0") & (O.delay_s == d) & (O.size_usd == s) & (O.shares > 0)]
        for col in ("result_exit", "result_hold"):
            r = x[x.real_move]; nr = x[~x.real_move]
            g = r[col].sum() / r.dollars_filled.sum(); l = -nr[col].sum() / nr.dollars_filled.sum()
            prec[f"d{d} {s} {col}"] = dict(gain=g, loss=l, be=l / (g + l), n_real=len(r), n_other=len(nr))
out["precision"] = prec
# concentration: S2 d5 50, B0 d5 50 exit, S1 d5 50 exit, S1 d120 5000 hold, S2 d120 5000
conc = {}
for key, col in (("S2 5 50", "result_hold"), ("S2 120 5000", "result_hold"), ("B0 5 50", "result_exit"), ("S1 5 50", "result_exit"),
                 ("S1 120 5000", "result_hold"), ("B0 120 5000", "result_hold"), ("S1 5 500", "result_exit")):
    b, d, s = key.split(); x = O[(O.buyer == b) & (O.delay_s == int(d)) & (O.size_usd == int(s))]
    g = x.groupby("match")[col].sum().sort_values(key=lambda v: -v.abs())
    tot = g.sum()
    conc[key] = dict(total_week=tot * SC, n_matches=len(g), top1=g.iloc[0] * SC, top5_sum_week=g.iloc[:5].sum() * SC,
                     without_top5_week=(tot - g.iloc[:5].sum()) * SC, top_match=g.index[0])
    gp = g.sort_values(ascending=False)
    conc[key]["without_best5_week"] = (tot - gp.iloc[:5].sum()) * SC
out["concentration"] = conc
# depth reuse: same market events within 120 s / 600 s
ev = O[(O.buyer == "B0") & (O.delay_s == 5) & (O.size_usd == 50)][["market", "t0_utc"]].copy()
ev["t"] = pd.to_datetime(ev.t0_utc); ev = ev.sort_values(["market", "t"])
gap = ev.groupby("market").t.diff().dt.total_seconds()
out["same_market_next_event_within_s"] = {"120": int((gap <= 120).sum()), "600": int((gap <= 600).sum()), "events": len(ev)}
# missing mid: 59 events counted not real
print(json.dumps(out, indent=1, default=float))
