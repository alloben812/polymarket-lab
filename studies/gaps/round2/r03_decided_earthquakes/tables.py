"""Deciding numbers and tables from windows.csv / labels.csv -> out/*.csv and out/numbers.json"""
import csv, json, math, collections
import numpy as np, pandas as pd
D = "/home/user/polymarket-lab/data/r03_decided_earthquakes/"
OUT = "/home/user/polymarket-lab/studies/gaps/round2/r03_decided_earthquakes/out/"
MONTHS = 105 / 30.44
lab = pd.read_csv(D + "labels.csv"); W = pd.read_csv(D + "windows.csv")
for c in ("tk_net", "mk_net", "mk_net_r09", "mk_fill", "mk_fill_r09", "depth_usd", "tk_cost", "tk_shares", "best_ask", "best_bid", "mk_bid_ahead", "mk_size", "tape_elig_cum"):
    W[c] = pd.to_numeric(W[c], errors="coerce")
W["net"] = W.tk_net.fillna(0) + W.mk_net.fillna(0)
W["cl"] = W.cls.replace({"Tw": "T", "Tc": "T"})
N_all = len(W); B = W[W.book == "ok"].copy()
num = {}
# --- labels table
lt = lab.groupby(["cls", "label", "late"]).size().reset_index(name="n"); lt.to_csv(OUT + "labels_by_class.csv", index=False)
num["labelled_markets"] = int(len(lab)); num["labelled_windows"] = int(N_all)
num["labelled_windows_by_class"] = {k: int(v) for k, v in W.cl.value_counts().items()}
num["late_labels"] = int((lab.late == 1).sum())
num["D2_all_labels"] = int((lab.agree == 0).sum()); num["D2_windows"] = int((lab[lab.late == 0].agree == 0).sum())
# --- coverage
num["windows_with_book"] = int(len(B)); num["windows_book_status"] = {k: int(v) for k, v in W.book.value_counts().items()}
def block(df, name):
    d = {}
    d["n_windows"] = int(len(df))
    d["tk_net"] = float(df.tk_net.sum()); d["mk_net"] = float(df.mk_net.sum()); d["net"] = float(df.net.sum())
    d["tk_filled_windows"] = int((df.tk_shares > 0).sum()); d["tk_shares"] = float(df.tk_shares.sum()); d["tk_cost"] = float(df.tk_cost.sum())
    d["mk_placed"] = int(df.mk_size.notna().sum()); d["mk_filled_windows"] = int((df.mk_fill > 0).sum()); d["mk_fill_shares"] = float(df.mk_fill.sum())
    d["mk_fill_shares_r09"] = float(df.mk_fill_r09.sum()); d["mk_net_r09"] = float(df.mk_net_r09.sum())
    d["median_depth_usd"] = float(df.depth_usd.median()) if len(df) else None
    d["share_depth_gt0"] = float((df.depth_usd > 0).mean()) if len(df) else None
    d["D1_per_month_unscaled"] = d["net"] / MONTHS
    d["D1_per_month_scaled"] = d["net"] / MONTHS * (N_all / len(df)) if len(df) else None
    return d
variants = {"book": B, "book_live": B[B.alive == 1], "book_live_checked": B[(B.alive == 1) & (B.checked == 1)]}
num["variants"] = {k: block(v, k) for k, v in variants.items()}
num["by_class"] = {c: block(B[B.cl == c], c) for c in ("T", "N", "D")}
num["T_only"] = block(B[B.cl == "T"], "T")
# T-only scaled uses T windows total
Tn = int((W.cl == "T").sum())
num["T_only"]["D1_per_month_scaled"] = num["T_only"]["net"] / MONTHS * (Tn / max(1, len(B[B.cl == "T"])))
# halves (by decision time)
Bs = B.sort_values("decision"); h = math.ceil(len(Bs) / 2)
num["halves"] = {"first": block(Bs.iloc[:h], "h1"), "second": block(Bs.iloc[h:], "h2")}
for k in ("first", "second"):
    num["halves"][k]["span_note"] = (Bs.iloc[:h].decision.min(), Bs.iloc[:h].decision.max()) if k == "first" else (Bs.iloc[h:].decision.min(), Bs.iloc[h:].decision.max())
# clusters
cl = B.groupby("event").net.sum().sort_values(ascending=False)
tot = cl.sum()
num["cluster_share"] = {"events_with_window": int(len(cl)), "total_net": float(tot), "top1": float(cl.iloc[:1].sum()), "top3": float(cl.iloc[:3].sum()), "top10": float(cl.iloc[:10].sum()),
                        "top1_share": float(cl.iloc[:1].sum() / tot) if tot else None, "top3_share": float(cl.iloc[:3].sum() / tot) if tot else None, "top10_share": float(cl.iloc[:10].sum() / tot) if tot else None}
# depth distribution
dd = B.groupby("cl").depth_usd.describe(percentiles=[.25, .5, .75, .9]).reset_index(); dd.to_csv(OUT + "depth_by_class.csv", index=False)
# best ask distribution of the decided side
B["ask_bucket"] = pd.cut(B.best_ask, [0, .90, .95, .97, .985, .99, .995, 1.0001], right=True)
ab = B.groupby(["cl", "ask_bucket"], observed=False).size().reset_index(name="n"); ab.to_csv(OUT + "best_ask_buckets.csv", index=False)
# per-window table (small)
cols = ["cls", "event", "question", "label", "decision", "closed", "window_h", "hour", "book", "alive", "checked", "best_bid", "best_ask", "depth_usd", "tk_shares", "tk_cost", "tk_net",
        "mk_bid_ahead", "mk_size", "tape_elig_cum", "mk_fill", "mk_net", "mk_fill_r09", "note"]
W[cols].to_csv(OUT + "windows.csv", index=False)
# maker table by class
mk = B.groupby("cl").agg(windows=("cls", "size"), placed=("mk_size", lambda s: int(s.notna().sum())), filled=("mk_fill", lambda s: int((s > 0).sum())), fill_shares=("mk_fill", "sum"),
                         fill_shares_r09=("mk_fill_r09", "sum"), net=("mk_net", "sum"), net_r09=("mk_net_r09", "sum"), ahead_median=("mk_bid_ahead", "median"), tape_elig_median=("tape_elig_cum", "median")).reset_index()
mk.to_csv(OUT + "maker_by_class.csv", index=False)
tk = B.groupby("cl").agg(windows=("cls", "size"), depth_gt0=("depth_usd", lambda s: int((s > 0).sum())), depth_median=("depth_usd", "median"), filled=("tk_shares", lambda s: int((s > 0).sum())),
                         shares=("tk_shares", "sum"), cost=("tk_cost", "sum"), net=("tk_net", "sum")).reset_index()
tk.to_csv(OUT + "taker_by_class.csv", index=False)
# verdict conditions (computed in verdict.py order, printed here too)
v = num["variants"]["book"]
num["conditions"] = dict(labelled_windows_ge_15=bool(N_all >= 15), books_ge_half=bool(len(B) >= N_all / 2), D2_ge_1=bool(num["D2_all_labels"] >= 1),
                         D1_scaled_lt_30=bool(v["D1_per_month_scaled"] < 30), D1_unscaled_lt_30=bool(v["D1_per_month_unscaled"] < 30),
                         median_depth_zero=bool(v["median_depth_usd"] == 0), maker_fills_zero=bool(v["mk_fill_shares"] == 0))
json.dump(num, open(OUT + "numbers.json", "w"), indent=1, default=str)
print(json.dumps(num, indent=1, default=str))
