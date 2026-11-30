"""RND1-04 tables, deciding numbers D1..D5 and the verdict. usage: python3 -I analyze.py <data_dir> <study_dir>"""
import sys, os, json, math, re
import numpy as np
import pandas as pd

D, S = sys.argv[1:3]
OUT = f"{S}/out"; os.makedirs(OUT, exist_ok=True)
H = 3600000
ev = pd.read_parquet(f"{D}/events_work/events.parquet")
st = pd.read_parquet(f"{D}/events_work/markets_status.parquet")
gj = json.load(open(f"{D}/events_work/groups.json"))
MK = pd.read_parquet(f"{D}/markets_r04.parquet")
PH = json.load(open(f"{D}/../soccer_follow_books/planned_hours.json"))
cand_hours = PH["candidates"]
n_cand = len(cand_hours)
processed_hours = sum(len(g["hours"]) for g in gj["groups"])
t_first = pd.Timestamp(cand_hours[0].replace("T", " ") + ":00", tz="UTC"); t_last = pd.Timestamp(cand_hours[-1].replace("T", " ") + ":00", tz="UTC")
period_days = (t_last - t_first).total_seconds() / 86400.0
res = {}
ev["t_b"] = pd.to_datetime(ev.t_b_ms, unit="ms", utc=True)
ev["day"] = ev.t_b.dt.strftime("%Y-%m-%d")
G = ev[ev.guard].copy()
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 60)
L = []
def P(*a):
    s = " ".join(str(x) for x in a); L.append(s); print(s)

# ---------- sample
P("## sample")
P("processed hours", processed_hours, "candidate hours", n_cand, "period days", round(period_days, 2), "groups", [len(g["hours"]) for g in gj["groups"]])
P("market-group rows by status:", st.status.value_counts().to_dict())
P("events", len(ev), "events failing the guard", int((~ev.guard).sum()), "events passing the guard (D3)", len(G))
P("matches with an event", ev.event.nunique(), "matches with a guard-passing event", G.event.nunique(), "calendar days of events", ev.day.nunique(), "market-days", ev.groupby(["m", "day"]).ngroups)
P("left_open events", int(ev.left_open.sum()), "start-observed events", int((~ev.left_open).sum()))
P("by line type (events / passing guard):", ev.ltype.value_counts().to_dict(), G.ltype.value_counts().to_dict())
res.update(n_events=len(ev), n_guard_fail=int((~ev.guard).sum()), D3=int(len(G)), n_matches_events=int(ev.event.nunique()), processed_hours=processed_hours)
res["status_counts"] = st.status.value_counts().to_dict()
res["resolved_before_q"] = int(G.resolved_before_q.sum())
# ---------- recording quality
P("\n## recording quality / liveness")
P("replay check at q (best bid and best ask equal the last recorded best_bid_ask):", int(G.chk_ok.sum()), "of", int(G.chk_ok.notna().sum()))
P("series (arrival order) vs exact replay at t_b: bid >= 0.97 in exact replay for", int((ev.sbid_at_tb_book >= 0.97 - 1e-9).sum()), "of", len(ev))
P("alive in [q-60s,q] (guard-passing):", int(G.alive60.sum()), "of", len(G))
P("no book-type row in [q-30s,q+30s]:", int((~G.around60).sum()), "of", len(G), "share", round(float((~G.around60).mean()), 4) if len(G) else None)
res["share_no_update_60s_around"] = float((~G.around60).mean()) if len(G) else None
res["alive60_n"] = int(G.alive60.sum())

def decide(g, tag):
    """deciding numbers for a set g of guard-passing events"""
    d = {}
    ask = g.ask_q[g.has_ask.fillna(False).astype(bool)]
    d["D1_median_best_ask"] = float(ask.median()) if len(ask) else np.nan
    d["D1_n"] = int(len(ask))
    d["D2_median_depth_usd_all_guard"] = float(g.depth99_usd.median()) if len(g) else np.nan
    d["D2_median_depth_usd_D1set"] = float(g.depth99_usd[g.has_ask.fillna(False).astype(bool)].median()) if len(ask) else np.nan
    d["D3"] = int(len(g))
    ok = g[g.b50_c99_net.notna()]
    d["D4_net_50"] = float(ok.b50_c99_net.sum()); d["D4_n_with_result"] = int(len(ok)); d["D4_n_filled"] = int((ok.b50_c99_sh > 0).sum())
    d["D4_n_no_result"] = int(g.b50_c99_net.isna().sum())
    return d

def boot(g, col, n=2000, seed=7):
    pm = g.groupby("event")[col].sum()
    v = pm.to_numpy()
    if len(v) == 0:
        return (np.nan, np.nan)
    rng = np.random.default_rng(seed)
    tot = np.array([v[rng.integers(0, len(v), len(v))].sum() for _ in range(n)])
    return (float(np.percentile(tot, 5)), float(np.percentile(tot, 95)))

# ---------- account of 200 USD
def account(g, col_prefix="b50_c99", budget=200.0, order=50.0):
    g = g[g[f"{col_prefix}_sh"] > 0].sort_values("q_ms")
    free = budget; pend = []; tot = 0.0; n_taken = 0; n_skip = 0; rows = []
    for r in g.itertuples():
        # return capital of settled positions
        pend.sort()
        while pend and pend[0][0] <= r.q_ms:
            t_, cap, net = pend.pop(0); free += cap; tot += net
        if free + 1e-9 < order:
            n_skip += 1; continue
        cost = getattr(r, f"{col_prefix}_cost") + getattr(r, f"{col_prefix}_fee")
        net = getattr(r, f"{col_prefix}_net")
        if isinstance(net, float) and math.isnan(net):
            n_skip += 1; continue
        free -= cost; pend.append((r.close_ms, cost, net)); n_taken += 1
    for t_, cap, net in pend:
        tot += net
    return tot, n_taken, n_skip

def d5(g):
    tot, n_taken, n_skip = account(g)
    scale = n_cand / processed_hours
    return tot, n_taken, n_skip, tot * scale / period_days

def verdict_for(g, tag):
    d = decide(g, tag)
    lo, hi = boot(g, "b50_c99_net")
    tot, nt, ns, perday = d5(g)
    d.update(D4_boot_p5=lo, D4_boot_p95=hi, D5_total_account=tot, D5_taken=nt, D5_skipped_busy=ns, D5_usd_per_day=perday)
    return d

P("crossed books at the order moment (replayed best ask <= best bid):", int((G.ask_q <= G.bid_q + 1e-9).sum()), "; replay != last recorded best_bid_ask:", int((~G.chk_ok.astype(bool)).sum()))
sets = {"ALL guard-passing events": G, "alive60 only": G[G.alive60], "start-observed only (not left_open)": G[~G.left_open],
        "replay equals recorded best_bid_ask only (sensitivity added after the first run)": G[G.chk_ok.astype(bool)]}
outd = {}
P("\n## deciding numbers")
for k, g in sets.items():
    d = verdict_for(g, k)
    outd[k] = d
    P(f"[{k}]", json.dumps({a: (round(b, 4) if isinstance(b, float) else b) for a, b in d.items()}))
res["deciding"] = outd
pd.DataFrame(outd).T.to_csv(f"{OUT}/deciding_numbers.csv")
main = outd["ALL guard-passing events"]
# ---------- not processed
P("\n## markets not processed (by status, market-group rows) and hours")
P(st.status.value_counts().to_string())
st2 = st.merge(MK[["slug", "ltype"]].reset_index().rename(columns={"index": "m"}), on="m", how="left")
st2.to_csv(f"{OUT}/markets_status.csv", index=False)
P("hours processed:", [t for g in gj["groups"] for t in g["hours"]])
# ---------- kill conditions
k = {"D1>=0.995": (main["D1_median_best_ask"], bool(main["D1_median_best_ask"] >= 0.995)) if not np.isnan(main["D1_median_best_ask"]) else (None, None),
     "D2<20": (main["D2_median_depth_usd_all_guard"], bool(main["D2_median_depth_usd_all_guard"] < 20)),
     "D4<=0": (main["D4_net_50"], bool(main["D4_net_50"] <= 0)),
     "D5<5": (main["D5_usd_per_day"], bool(main["D5_usd_per_day"] < 5))}
P("\n## kill conditions (all events set):", k)
fired = [a for a, (v, f) in k.items() if f]
if fired:
    verdict = "KILL"
elif main["D3"] < 50 or (res["share_no_update_60s_around"] is not None and res["share_no_update_60s_around"] > 0.20):
    verdict = "INCONCLUSIVE"
else:
    verdict = "CANDIDATE"
P("fired:", fired, "VERDICT", verdict)
res["kill"] = {a: {"value": v, "fired": f} for a, (v, f) in k.items()}; res["verdict"] = verdict; res["fired"] = fired
# also the same on alive-only
ka = outd["alive60 only"]
P("alive-only kill check: D1", ka["D1_median_best_ask"], "D2", ka["D2_median_depth_usd_all_guard"], "D3", ka["D3"], "D4", ka["D4_net_50"], "D5", ka["D5_usd_per_day"])

# ---------- halves, concentration
P("\n## halves and concentration (guard-passing, 50 USD, cap 0.99)")
Gs = G.sort_values("t_b_ms").reset_index(drop=True)
h = math.ceil(len(Gs) / 2)
hv = {}
for nm, g in (("first half", Gs.iloc[:h]), ("second half", Gs.iloc[h:])):
    ok = g[g.b50_c99_net.notna()]
    hv[nm] = {"n": int(len(g)), "net_50": float(ok.b50_c99_net.sum()), "median_ask": float(g.ask_q[g.has_ask.fillna(False).astype(bool)].median()), "median_depth": float(g.depth99_usd.median()),
              "t_b_from": str(pd.to_datetime(g.t_b_ms.min(), unit="ms", utc=True)), "t_b_to": str(pd.to_datetime(g.t_b_ms.max(), unit="ms", utc=True))}
    P(nm, hv[nm])
res["halves"] = hv
pm = G[G.b50_c99_net.notna()].groupby("event").b50_c99_net.sum().sort_values()
tot = pm.sum()
conc = {}
for n_ in (1, 3, 10):
    top = pm.reindex(pm.abs().sort_values(ascending=False).index)[:n_]
    conc[f"top{n_}_abs_share"] = float(top.abs().sum() / pm.abs().sum()) if pm.abs().sum() > 0 else np.nan
    conc[f"top{n_}_signed_sum"] = float(top.sum())
conc["total"] = float(tot); conc["n_matches"] = int(len(pm))
P("concentration over matches:", conc)
res["concentration"] = conc
pm.rename("net_50").to_csv(f"{OUT}/per_match_net_50.csv")

# ---------- by line type
P("\n## by line type (guard-passing)")
bt = []
for lt, g in G.groupby("ltype"):
    ok = g[g.b50_c99_net.notna()]
    bt.append({"ltype": lt, "n_guard": len(g), "n_with_ask": int(g.has_ask.sum()), "median_best_ask": g.ask_q[g.has_ask.fillna(False).astype(bool)].median(), "median_depth_usd": g.depth99_usd.median(),
               "n_filled_50": int((ok.b50_c99_sh > 0).sum()), "net_50": ok.b50_c99_net.sum(), "n_lost": int((ok.b50_c99_sh > 0).__and__(ok.result0 == 0).sum())})
bt = pd.DataFrame(bt); P(bt.to_string(index=False)); bt.to_csv(f"{OUT}/by_line_type.csv", index=False)
# ---------- timing table
P("\n## best ask / depth at t_b+90, +181 (order moment), +300, +600 s (guard-passing events)")
tm = []
for nm, ca, cd, cb in (("t_b+90", "ask_90", "depth99_90", "bid_90"), ("t_b+181 (order)", "ask_q", "depth99_usd", "bid_q"), ("t_b+300", "ask_300", "depth99_300", "bid_300"), ("t_b+600", "ask_600", "depth99_600", "bid_600")):
    a = G[ca]; 
    tm.append({"moment": nm, "n_available": int(G[cd].notna().sum()), "n_with_ask": int(a.notna().sum()), "median_best_ask": a.median(), "mean_best_ask": a.mean(), "median_depth_usd": G[cd].median(), "mean_depth_usd": G[cd].mean(),
               "share_depth_under_20": float((G[cd] < 20).mean()), "median_best_bid": G[cb].median()})
tm = pd.DataFrame(tm); P(tm.to_string(index=False)); tm.to_csv(f"{OUT}/timing_ask_depth.csv", index=False)
w = G[G.twm_ask.notna() | G.twm_depth.notna()]
P("time-weighted mean to 5 min before close (inside coverage): events", len(w), "median twm ask", w.twm_ask.median(), "median twm depth", w.twm_depth.median(), "median span covered s", w.span_s.median(),
  "median share of span with an ask", w.twm_ask_cover.median())
res["twm"] = {"n": int(len(w)), "median_twm_ask": float(w.twm_ask.median()), "median_twm_depth": float(w.twm_depth.median())}
# ---------- caps and sizes
P("\n## cap 0.995 and 500 USD (guard-passing, all)")
cp = []
for B in (50, 500):
    for c in ("99", "995"):
        ok = G[G[f"b{B}_c{c}_net"].notna()]
        cp.append({"B": B, "cap": 0.99 if c == "99" else 0.995, "n_filled": int((ok[f"b{B}_c{c}_sh"] > 0).sum()), "cost_sum": ok[f"b{B}_c{c}_cost"].sum(), "fee_sum": ok[f"b{B}_c{c}_fee"].sum(),
                   "shares_sum": ok[f"b{B}_c{c}_sh"].sum(), "net": ok[f"b{B}_c{c}_net"].sum(), "n_events_with_result": len(ok),
                   "median_filled_cost": ok[f"b{B}_c{c}_cost"][ok[f"b{B}_c{c}_sh"] > 0].median()})
cp = pd.DataFrame(cp); P(cp.to_string(index=False)); cp.to_csv(f"{OUT}/caps_and_sizes.csv", index=False)
b500 = G[G.b500_c99_net.notna()]
P("500 USD: bootstrap 5/95 of net", boot(G, "b500_c99_net"), "; 0.995 50 USD:", boot(G, "b50_c995_net"))
res["B500"] = {"net": float(b500.b500_c99_net.sum()), "boot": boot(G, "b500_c99_net")}
res["cap995_50"] = {"net": float(G.b50_c995_net.sum()), "boot": boot(G, "b50_c995_net")}
# ---------- distribution of ask / depth
P("\n## distribution at the order moment")
P("best ask quantiles (events with ask):", G.ask_q.quantile([0, .1, .25, .5, .75, .9, 1]).round(4).to_dict())
P("share with no ask at all:", float((~G.has_ask.astype(bool)).mean()), "share with no ask <= 0.99:", float((G.depth99_usd <= 0).mean()), "share depth99 >= 50:", float((G.depth99_usd >= 50).mean()))
P("depth99 quantiles:", G.depth99_usd.quantile([0, .1, .25, .5, .75, .9, 1]).round(2).to_dict())
# ---------- losers
P("\n## events passing the guard whose side lost (settled-side lost) or with no result")
lo = G[(G.result0 == 0) | G.result0.isna()]
cols = ["slug", "ltype", "t_b", "left_open", "bid_at_guard", "bid_q", "ask_q", "depth99_usd", "b50_c99_sh", "b50_c99_cost", "b50_c99_net", "min_bid_after", "last_bid", "resolved_before_q", "result0"]
P(lo[cols].to_string(index=False))
lo[cols].to_csv(f"{OUT}/losers.csv", index=False)
P("\nevents failing the guard (no trade): result of their side:", ev[~ev.guard].result0.value_counts(dropna=False).to_dict())
fg = ev[~ev.guard][["slug", "ltype", "left_open", "bid_at_guard", "result0"]]
fg.to_csv(f"{OUT}/fails_guard.csv", index=False)
ev.drop(columns=["g0", "g1"]).to_csv(f"{OUT}/events_all.csv", index=False)
json.dump(res, open(f"{OUT}/summary.json", "w"), indent=1, default=lambda o: None if (isinstance(o, float) and math.isnan(o)) else (o.item() if hasattr(o, "item") else str(o)))
open(f"{D}/analyze_print.txt", "w").write("\n".join(L))
