"""RND1-05 step 3: deciding numbers and tables. usage: python3 -I s3_tables.py > out/tables.txt
Reads data/r05_decided_rewarded/{labels.json,mdays.csv,takes.csv,evals.csv}, gamma.json (settlement, scoring only), params.json.
Writes small csv tables to out/ and prints a json summary (all numbers of results.md come from here)."""
import json, collections, datetime as dt
import numpy as np, pandas as pd

ROOT = "/home/user/polymarket-lab"
DAT = ROOT + "/data/r05_decided_rewarded"
OUT = ROOT + "/studies/gaps/round1/r05_decided_rewarded/out"
RYM = ROOT + "/data/rewards_yield_map"
RATE = 0.01
labels = json.load(open(DAT + "/labels.json"))
gamma = json.load(open(RYM + "/gamma.json"))
cands = json.load(open(RYM + "/candidates.json")); CIDS = sorted(cands)
md = pd.read_csv(DAT + "/mdays.csv")
tk = pd.read_csv(DAT + "/takes.csv")
ev = pd.read_csv(DAT + "/evals.csv")
uni = pd.read_csv(ROOT + "/studies/gaps/rewards_yield_map/out/universe_market_days.csv", usecols=["ci", "date", "R"])
uni_set = set(zip(uni.ci, uni.date))
S = {}                                      # ci -> settlement yes (1/0) or None
for ci, cid in enumerate(CIDS):
    g = gamma.get(cid)
    S[ci] = None
    if g and g.get("closed"):
        op = g.get("outcomePrices")
        op = json.loads(op) if isinstance(op, str) else op
        if op in (["1", "0"], ["0", "1"]):
            S[ci] = int(op[0] == "1")
LAB = {v["ci"]: v for v in labels.values()}
out = {}
DAYS = ["2026-11-26", "2026-11-27", "2026-11-28", "2026-11-29"]

# ---------- market-day universe by family ----------
mo = md[(md.open_on_day == 1) & (md.date.isin(DAYS))].copy()
mo["in_uni"] = [(c, d) in uni_set for c, d in zip(mo.ci, mo.date)]
fam = mo.groupby(["family", "unl_reason"]).agg(md=("ci", "size"), markets=("ci", "nunique"), pool_per_day=("rate", "sum"), md_in_200usd_universe=("in_uni", "sum")).reset_index()
fam["pool_per_day"] = fam.pool_per_day / 4.0
fam = fam.sort_values("md", ascending=False)
fam.to_csv(OUT + "/families_counted.csv", index=False)
out["md_open_total"] = int(len(mo)); out["md_labelled_any"] = int(mo.labelled.sum())
print("== families counted (md over 26-29 Nov, pool = USD a day averaged over 4 days) ==")
print(fam.to_string(index=False))

# ---------- labelled market-days with a post-decision window ----------
ev["Dx"] = ev.date
mdw = ev.groupby(["ci", "date"]).agg(n_eval=("t", "size"), n_known=("known", "sum"), n_live=("live", "sum"), n_depth=("n_levels_depth", "sum"), n_new=("n_new_taken", "sum")).reset_index()
mdw = mdw.merge(md[["ci", "date", "rate", "family", "event_id", "msz", "v"]], on=["ci", "date"])
mdw["polyv2"] = [LAB[c]["slug"].startswith("polyv2") for c in mdw.ci]
mdw["has_book"] = (mdw.n_known > 0).astype(int)
mdw["in_uni"] = [(c, d) in uni_set for c, d in zip(mdw.ci, mdw.date)]
mdw["scored"] = [S[c] is not None for c in mdw.ci]
mdw["hours_window"] = mdw.n_eval / 60.0
mdw.to_csv(OUT + "/labelled_marketdays.csv", index=False)
n_lab = len(mdw)
out["labelled_md"] = int(n_lab); out["labelled_md_markets"] = int(mdw.ci.nunique())
out["labelled_md_with_book"] = int(mdw.has_book.sum()); out["labelled_md_missing_book"] = int((1 - mdw.has_book).sum())
out["labelled_md_missing_share"] = float(1 - mdw.has_book.mean())
out["labelled_md_scored"] = int(mdw.scored.sum()); out["labelled_md_unscored"] = int((~mdw.scored).sum())
out["labelled_md_in_200usd_universe"] = int(mdw.in_uni.sum())
print("\n== labelled market-days (decided before the end of the UTC day, market open, evaluation window non-empty) ==")
print(mdw.groupby(["date", "polyv2"]).agg(md=("ci", "size"), has_book=("has_book", "sum"), scored=("scored", "sum"), hours=("hours_window", "sum"), pool=("rate", "sum"), n_depth=("n_depth", "sum"), n_new=("n_new", "sum")).to_string())
print(json.dumps({k: v for k, v in out.items()}, indent=1))
# stays listed after decision: pool
g1 = mdw.groupby("date").agg(md=("ci", "size"), pool=("rate", "sum"), md_in_uni=("in_uni", "sum")).reset_index()
g1["pool_in_uni"] = [mdw[(mdw.date == d) & mdw.in_uni].rate.sum() for d in g1.date]
g1.to_csv(OUT + "/listed_after_decision.csv", index=False)
out["listed_after_decision_md_per_day"] = float(len(mdw) / 4.0)
out["listed_after_decision_pool_usd_per_day"] = float(mdw.rate.sum() / 4.0)
out["listed_after_decision_pool_usd_per_day_in_200usd_universe"] = float(mdw[mdw.in_uni].rate.sum() / 4.0)
out["listed_after_decision_md_us_new_rule_only"] = int((~mdw.polyv2).sum())
out["listed_after_decision_pool_us_only_per_day"] = float(mdw[~mdw.polyv2].rate.sum() / 4.0)
print(g1.to_string(index=False))

# ---------- label vs settlement (scoring only) ----------
rows = []
for ci, l in LAB.items():
    rows.append({"ci": ci, "slug": l["slug"], "city": l["city"], "obs_date": l["obs_date"], "reason": l["reason"], "T": l["T"], "label_yes": l["label_yes"],
                 "settle_yes": S[ci] if S[ci] is not None else "", "agree": "" if S[ci] is None else int(S[ci] == l["label_yes"])})
lv = pd.DataFrame(rows)
lv.to_csv(OUT + "/label_vs_settlement.csv", index=False)
sc = lv[lv.agree != ""]
out["labelled_markets"] = int(len(lv)); out["labelled_markets_scored"] = int(len(sc)); out["labelled_markets_agree"] = int((sc.agree.astype(int) == 1).sum())
out["label_disagreements"] = sc[sc.agree.astype(int) == 0][["slug", "reason", "T", "label_yes", "settle_yes"]].to_dict("records")
print("\n== label vs settlement ==", out["labelled_markets"], out["labelled_markets_scored"], out["labelled_markets_agree"])
print(lv.groupby("reason").agg(n=("ci", "size"), scored=("agree", lambda s: int((s != "").sum()))).to_string())

# ---------- takes ----------
def val(r):
    q = r.level_q / 1000.0
    fee = RATE * q * (1 - q) * r["size"]
    s = S[r.ci]
    gross = r["size"] * q
    if s is None:
        agree = None; net = np.nan
        net_label = r["size"] * (1 - q) - fee
    else:
        agree = int(s == LAB[r.ci]["label_yes"])
        net = r["size"] * (1 - q) - fee if agree else -r["size"] * q - fee
        net_label = np.nan
    return pd.Series({"gross_usd": gross, "fee": fee, "agree": agree, "net": net, "net_if_label_right": r["size"] * (1 - q) - fee})
if len(tk):
    tk = pd.concat([tk, tk.apply(val, axis=1)], axis=1)
    tk["scored"] = [S[c] is not None for c in tk.ci]
    tk["event_id"] = [LAB[c]["event_id"] for c in tk.ci]
    tk["slug"] = [LAB[c]["slug"] for c in tk.ci]
    tk["life_s"] = [((r.death if r.death > 0 else tk.t.max()) - max(r.appear, LAB[r.ci]["T_ms"])) / 1000.0 if r.appear >= 0 or True else np.nan for r in tk.itertuples()]
    tk["censored"] = (tk.death <= 0).astype(int)
    tk.to_csv(OUT + "/takes.csv", index=False)
else:
    tk = pd.DataFrame(columns=["ci", "date", "t", "level_q", "size", "inband", "live", "gross_usd", "net", "scored", "agree", "event_id"])
sc_t = tk[tk.scored] if len(tk) else tk
def deciding(t, label):
    d1 = t.net.sum() / 4.0 if len(t) else 0.0
    gross = t.gross_usd.sum() if len(t) else 0.0
    dis = t[t.agree == 0].gross_usd.sum() if len(t) else 0.0
    d2 = dis / gross if gross > 0 else None
    mdset = set(zip(t.ci, t.date)) if len(t) else set()
    d3 = len(mdset) * 30.0 / 4.0
    return {"set": label, "takes": int(len(t)), "net_total_usd": float(t.net.sum()) if len(t) else 0.0, "D1_usd_per_day": float(d1), "gross_taken_usd": float(gross),
            "D2": d2, "md_with_takeable_level": len(mdset), "D3_per_month": d3}
D = {}
D["main_scored_all_evals"] = deciding(sc_t, "scored labelled md, all evaluation times")
D["main_scored_live_only"] = deciding(sc_t[sc_t.live == 1] if len(sc_t) else sc_t, "scored, live evaluation times only")
D["D3_all_labelled_incl_unscored_all_evals"] = deciding(tk, "all labelled md incl. unscored (D1 not meaningful)")
D["D3_all_labelled_incl_unscored_live_only"] = deciding(tk[tk.live == 1] if len(tk) else tk, "all labelled incl. unscored, live only")
D["D3_excl_polyv2_markets"] = deciding(tk[[not LAB[c]["slug"].startswith("polyv2") for c in tk.ci]] if len(tk) else tk, "excluding the 12 'polyv2' markets (no gamma record, rule text unread)")
# information only: unscored takes valued at the label (hindsight-free), per day
if len(tk):
    un = tk[~tk.scored]
    D["info_unscored_takes_value_if_label_right"] = {"takes": int(len(un)), "net_if_label_right_total_usd": float(un.net_if_label_right.sum()), "per_day_usd": float(un.net_if_label_right.sum() / 4.0),
                                                     "gross_usd": float(un.gross_usd.sum()), "markets": int(un.ci.nunique()), "md": int(len(set(zip(un.ci, un.date))))}
# alternative reading of D3: depth displayed (any evaluation time with takeable depth, taken flag ignored)
dep = mdw[mdw.n_depth > 0]
D["info_D3_depth_displayed_any_eval"] = {"md": int(len(dep)), "D3_per_month": float(len(dep) * 7.5), "md_scored": int(dep.scored.sum()), "markets": int(dep.ci.nunique())}
# halves
for nm, ds in (("first_half_26_27", DAYS[:2]), ("second_half_28_29", DAYS[2:])):
    t = sc_t[sc_t.date.isin(ds)] if len(sc_t) else sc_t
    D["half_" + nm] = {"takes": int(len(t)), "net_usd_per_day": float(t.net.sum() / 2.0) if len(t) else 0.0, "md_with_takeable": len(set(zip(t.ci, t.date))) if len(t) else 0}
    t2 = tk[tk.date.isin(ds)] if len(tk) else tk
    D["half_all_labelled_" + nm] = {"takes": int(len(t2)), "md_with_takeable": len(set(zip(t2.ci, t2.date))) if len(t2) else 0, "label_value_usd_per_day": float(t2.net_if_label_right.sum() / 2.0) if len(t2) else 0.0}
out["D"] = D
# clusters
if len(tk):
    cl = tk.groupby("event_id").agg(gross=("gross_usd", "sum"), label_value=("net_if_label_right", "sum")).sort_values("gross", ascending=False)
    tot = cl.gross.sum()
    out["cluster_share_gross_all_takes"] = {f"top{k}": float(cl.gross.head(k).sum() / tot) for k in (1, 3, 10)}
    out["cluster_events_with_takes"] = int(len(cl))
else:
    out["cluster_share_gross_all_takes"] = None
# size distribution, band, lifetime (all takes, descriptive)
if len(tk):
    qs = tk["size"].quantile([0.0, 0.25, 0.5, 0.75, 1.0]).to_dict()
    out["take_size_shares_quantiles"] = {str(k): float(v) for k, v in qs.items()}
    out["take_usd_gross_quantiles"] = {str(k): float(v) for k, v in tk.gross_usd.quantile([0.0, 0.5, 1.0]).items()}
    out["take_inband"] = {"in_band": int(tk.inband.sum()), "out_of_band": int(len(tk) - tk.inband.sum()), "gross_in_band": float(tk[tk.inband == 1].gross_usd.sum()), "gross_out_of_band": float(tk[tk.inband == 0].gross_usd.sum())}
    out["take_size_bins"] = tk.groupby(pd.cut(tk["size"], [0, 5, 20, 100, 1000, 1e9])).agg(n=("ci", "size"), gross=("gross_usd", "sum")).reset_index().astype(str).to_dict("records")
    out["take_lifetime_s"] = {"median": float(tk.life_s.median()), "min": float(tk.life_s.min()), "max": float(tk.life_s.max()), "censored_share": float(tk.censored.mean())}
    out["take_live_share"] = float(tk.live.mean())
# evaluation counts and liveness
out["evals_total"] = int(len(ev)); out["evals_live"] = int(ev.live.sum()); out["evals_known_book"] = int(ev.known.sum())
out["evals_with_depth_any"] = int((ev.n_levels_depth > 0).sum())
out["evals_markets"] = int(ev.ci.nunique())
us = ev[[not LAB[c]["slug"].startswith("polyv2") for c in ev.ci]]
out["us_evals"] = int(len(us)); out["us_evals_live"] = int(us.live.sum()); out["us_evals_depth"] = int((us.n_levels_depth > 0).sum())
out["us_markets_with_window"] = int(us.ci.nunique()); out["us_md"] = int(len(mdw[~mdw.polyv2]))
out["us_md_with_book"] = int(mdw[~mdw.polyv2].has_book.sum())
# unlabelled but endDate-passed (descriptive, not labels)
rows = []
for r in mo[mo.labelled == 0].itertuples(index=False):
    g = gamma.get(r.cid)
    if g and g.get("endDate"):
        Ds = r.date
        if g["endDate"][:10] < Ds:
            rows.append((r.family, r.rate))
ed = pd.DataFrame(rows, columns=["family", "rate"])
if len(ed):
    t = ed.groupby("family").agg(md=("rate", "size"), pool_per_day=("rate", lambda s: s.sum() / 4.0)).sort_values("md", ascending=False)
    t.to_csv(OUT + "/enddate_passed_not_labelled.csv")
    out["enddate_passed_not_labelled_md"] = int(len(ed)); out["enddate_passed_not_labelled_pool_per_day"] = float(ed.rate.sum() / 4.0)
    print("\n== endDate passed before the day, still rewarded, NOT labelled (descriptive) ==")
    print(t.to_string())
print("\n== deciding numbers ==")
print(json.dumps(out, indent=1, default=str))
json.dump(out, open(OUT + "/summary.json", "w"), indent=1, default=str)
