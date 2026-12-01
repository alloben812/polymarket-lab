"""R4-05 step C: deciding numbers, verdict (INCONCLUSIVE conditions first), tables 1-6 and the checks. Reads entries_all.parquet (s5_entries.py),
prints.parquet and markets.parquet (s4_marks.py). Writes out/*.csv, out/numbers.json, out/tables.md."""
import os as _os
_REPO = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), *([".."] * 4)))
import glob, json, os, time
import numpy as np, pandas as pd
import pyarrow as pa, pyarrow.parquet as pq, pyarrow.compute as pc

D = (_REPO + "/data/round4_r05_birth_favourite")
OUT = (_REPO + "/studies/gaps/round4/r05_birth_favourite/out")
R4OUT = (_REPO + "/studies/gaps/round4/r04_first_takers/out")
H = 3600000
SEED, NB = 20261201, 2000
meta = json.load(open(f"{D}/stepA.json"))
E = pd.read_parquet(f"{D}/entries_all.parquet")
TRG = pd.read_parquet(f"{D}/triggers.parquet")
M = pd.read_parquet(f"{D}/markets.parquet").set_index("cid")
P = pd.read_parquet(f"{D}/prints.parquet")
NUM = {}
MD = open(f"{OUT}/tables.md", "w")
def md(df, title, floatfmt="{:.4f}"):
    MD.write(f"\n### {title}\n\n")
    d = df.copy()
    cols = list(d.columns)
    MD.write("| " + " | ".join(cols) + " |\n|" + "---|" * len(cols) + "\n")
    for _, r in d.iterrows():
        MD.write("| " + " | ".join((floatfmt.format(v) if isinstance(v, (float, np.floating)) and v == v else ("" if (isinstance(v, float) and v != v) else str(v))) for v in r.values) + " |\n")
    MD.flush()

# ------------------------------------------------------------------ helpers
def boot_ratio(d, ncol, dcol, key="ev_key"):
    """event bootstrap of sum(ncol)/sum(dcol): 2000 resamples, default_rng(20261201), percentiles 5 and 95"""
    e = d.groupby(key).agg(n=(ncol, "sum"), u=(dcol, "sum"))
    if len(e) == 0: return (np.nan, np.nan)
    rng = np.random.default_rng(SEED)
    idx = rng.integers(0, len(e), size=(NB, len(e)))
    num = e["n"].to_numpy()[idx].sum(1); den = e["u"].to_numpy()[idx].sum(1)
    with np.errstate(divide="ignore", invalid="ignore"):
        r = num / den
    return (float(np.nanpercentile(r, 5)), float(np.nanpercentile(r, 95)))

def summ(d, key="ev_key"):
    """summary of a set of entries (rows of E with status ok): the three marks"""
    r = {"entries": int(len(d)), "events": int(d[key].nunique()), "notional": float(d["notional"].sum()), "cost": float(d["cost"].sum())}
    if len(d) == 0: return r
    d = d.copy(); d["net_res"] = d["res_bids"]
    r["ret_bids"] = float(d["res_bids"].sum() / d["cost"].sum())
    r["bids_p5"], r["bids_p95"] = boot_ratio(d, "res_bids", "cost", key)
    for nm, col in (("mid", "res_mid"), ("out", "res_out")):
        m = d[d[col].notna()]
        r["ret_" + nm] = float(m[col].sum() / m["cost"].sum()) if len(m) else np.nan
        r[nm + "_p5"], r[nm + "_p95"] = boot_ratio(m, col, "cost", key) if len(m) else (np.nan, np.nan)
        r[nm + "_cov"] = float(m["cost"].sum() / d["cost"].sum())
    return r

def topshare(d, key, col="res_bids"):
    pos = d[d[col] > 0].groupby(key)[col].sum().sort_values(ascending=False)
    t = pos.sum()
    if not t: return {"top1": np.nan, "top3": np.nan, "top10": np.nan, "n": 0, "top1_key": None}
    return {"top1": float(pos.iloc[:1].sum() / t), "top3": float(pos.iloc[:3].sum() / t), "top10": float(pos.iloc[:10].sum() / t), "n": int(len(pos)), "top1_key": str(pos.index[0])}

def verdict(n, events, bids_share, ret, p5, top_ev, top_day):
    inc = []
    if n < 100: inc.append(f"entries {n} < 100")
    if events < 30: inc.append(f"events {events} < 30")
    if bids_share < 0.60: inc.append(f"exit from displayed bids {bids_share:.3f} of entry USD < 0.60")
    kill = []
    if ret <= 0: kill.append(f"RET {ret:.4f} <= 0")
    if p5 <= 0: kill.append(f"5th percentile {p5:.4f} <= 0")
    if top_ev > 0.30: kill.append(f"top event share {top_ev:.3f} > 0.30")
    if top_day > 0.70: kill.append(f"top creation-day share {top_day:.3f} > 0.70")
    if inc: v = "INCONCLUSIVE"
    elif kill: v = "KILL"
    elif ret >= 0.03: v = "CANDIDATE"
    else: v = "WEAK"
    return v, inc, kill

def bids_share(d):
    """sum(entry notional x shares sold into displayed bids / shares) / sum(entry notional) ; entry-level version next to it"""
    frac = (d["bid_shares"] / d["shares"]).clip(0, 1)
    strict = float((d["notional"] * frac).sum() / d["notional"].sum()) if len(d) else np.nan
    entry_level = float(d.loc[d["exit_source"] != "settled_before_exit", "notional"].sum() / d["notional"].sum()) if len(d) else np.nan
    return strict, entry_level

# ------------------------------------------------------------------ the samples
F = E[E["variant"] == "F"].copy()
DEC = ["L", "S"]
Fdec_all = F[F["cls"].isin(DEC)]
Fok = Fdec_all[Fdec_all["status"] == "ok"].copy()
NUM["window"] = {"first_hour": meta["first"], "last_hour": meta["last"], "hours": meta["hours"], "birth_window_end_utc": pd.to_datetime(meta["WEND"], unit="ms", utc=True).strftime("%Y-%m-%d %H:%M"),
                 "birth_window_start_utc": pd.to_datetime(meta["H0"], unit="ms", utc=True).strftime("%Y-%m-%d %H:%M")}
NUM["triggers_F_dec"] = int(len(Fdec_all)); NUM["status_counts_F_dec"] = Fdec_all["status"].value_counts().to_dict()
NUM["status_counts_F_by_class"] = {c: g["status"].value_counts().to_dict() for c, g in F.groupby("cls")}
B = M[M["birth"]]
NUM["births_by_class"] = B["cls"].value_counts().to_dict()
NUM["births_dec"] = int(B["cls"].isin(DEC).sum()); NUM["events_with_birth_dec"] = int(B[B["cls"].isin(DEC)]["ev_key"].nunique())

# ------------------------------------------------------------------ deciding numbers
S0 = summ(Fok)
bs, bs_entry = bids_share(Fok)
sh_ev = topshare(Fok, "ev_key"); sh_day = topshare(Fok, "created_day")
V, inc, kill = verdict(S0["entries"], S0["events"], bs, S0["ret_bids"], S0["bids_p5"], sh_ev["top1"] if sh_ev["top1"] == sh_ev["top1"] else 0, sh_day["top1"] if sh_day["top1"] == sh_day["top1"] else 0)
NUM["deciding"] = {**S0, "bids_share_strict": bs, "bids_share_entry_level": bs_entry, "top_event": sh_ev, "top_day": sh_day, "verdict": V, "inconclusive_conditions": inc, "kill_conditions": kill,
                   "ret_candidate_threshold": 0.03}
Fok["usd_pos_ev"] = Fok["res_bids"].clip(lower=0)
NUM["exit_source_counts"] = Fok["exit_source"].value_counts().to_dict()
NUM["exit_source_usd"] = Fok.groupby("exit_source")["notional"].sum().to_dict()
NUM["remainder_entries"] = int((Fok["remainder"] > 1e-9).sum()); NUM["remainder_shares"] = float(Fok["remainder"].sum()); NUM["remainder_share_of_shares"] = float(Fok["remainder"].sum() / Fok["shares"].sum())
NUM["mid_src_counts"] = Fok["mid_src"].value_counts().to_dict()
NUM["outcome_missing_entries"] = int(Fok["res_out"].isna().sum())
NUM["fees"] = {"entry_fees": float(Fok["fee_entry"].sum()), "exit_fees": float(Fok["fee_exit"].sum()), "cost": float(Fok["cost"].sum()), "rate_not_established_entries": int((~Fok["rate_established"]).sum())}
# the three marks are also shown pooled with the decision exit: gross (before fees) result of the bids exit
NUM["ret_bids_before_fees"] = float((Fok["res_bids"] + Fok["fee_entry"] + Fok["fee_exit"]).sum() / (Fok["cost"] - Fok["fee_entry"]).sum())

# chronological halves
med = Fok["created_ms"].median()
halves = {}
for nm, d in (("first_half", Fok[Fok["created_ms"] <= med]), ("second_half", Fok[Fok["created_ms"] > med])):
    s = summ(d); halves[nm] = {k: s.get(k) for k in ("entries", "events", "cost", "ret_bids", "bids_p5", "bids_p95", "ret_mid", "ret_out")}
NUM["halves"] = halves
# top clusters
NUM["top_events"] = topshare(Fok, "ev_key"); NUM["top_days"] = topshare(Fok, "created_day"); NUM["top_families"] = topshare(Fok, "family")
NUM["sample_sizes"] = {"markets": int(Fok["cid"].nunique()), "events": int(Fok["ev_key"].nunique()), "calendar_days": int(Fok["created_day"].nunique()), "families": int(Fok["family"].nunique())}

# ------------------------------------------------------------------ events csv (one row per event)
ev = Fok.groupby("ev_key").agg(entries=("cid", "size"), family=("family", "first"), cat=("cat", "first"), cls=("cls", "first"), first_created_ms=("created_ms", "min"),
                               notional=("notional", "sum"), cost=("cost", "sum"), net_bids=("net_bids", "sum"), result_bids=("res_bids", "sum"),
                               positive_part=("usd_pos_ev", "sum")).reset_index()
for c in ("notional", "cost", "net_bids", "result_bids", "positive_part"): ev[c] = ev[c].round(4)
ev.to_csv(f"{OUT}/events.csv", index=False)

# ------------------------------------------------------------------ Table 1
Fok["price_band"] = np.where(Fok["trig_price"] < 0.80 - 1e-9, "0.70-0.80", "0.80-0.90")
Fok["age_band"] = np.where(Fok["age_h"] < 1, "0-1 h", "1-6 h")
rows = []
for by in ("cls", "cat", "created_day", "price_band", "age_band"):
    for k, d in Fok.groupby(by):
        r = {"split": by, "value": k}; r.update(summ(d)); rows.append(r)
T1 = pd.DataFrame(rows)
T1.to_csv(f"{OUT}/table1_splits.csv", index=False)
md(pd.concat([pd.DataFrame([{"split": "ALL", "value": "deciding"} | S0])]), "Table 1: all deciding entries (RET at exit bids, midpoint, outcome)")
md(T1[["split", "value", "entries", "events", "notional", "cost", "ret_bids", "bids_p5", "bids_p95", "ret_mid", "mid_p5", "mid_p95", "mid_cov", "ret_out", "out_p5", "out_p95", "out_cov"]], "Table 1: splits")

# ------------------------------------------------------------------ Table 2: replication of R4-04's first trades by price paid
P2 = P[(P["cls"].isin(DEC)) & (P["age_h"] < 6)].copy()
bins = [0, 0.10, 0.30, 0.70, 0.90, 1.0001]; labs = ["<0.10", "0.10-0.30", "0.30-0.70", "0.70-0.90", ">0.90"]
P2["pb"] = pd.cut(P2["price"], bins=bins, labels=labs, right=False)
r4 = pd.read_csv(f"{R4OUT}/table2_price_bucket.csv")
rows = []
for sd in ("buy", "sell"):
    for lab in labs:
        d = P2[(P2.side == sd) & (P2.pb == lab)]
        r = {"side": sd, "price_paid": lab, "prints": int(len(d)), "usd": float(d.usd.sum())}
        for nm, col in (("24h", "val24"), ("outcome", "valout")):
            m = d[d[col].notna()]
            r["res_" + nm] = float(m[col].sum() / m["usd"].sum()) if len(m) and m["usd"].sum() > 0 else np.nan
            r[nm + "_p5"], r[nm + "_p95"] = boot_ratio(m, col, "usd") if len(m) else (np.nan, np.nan)
            r["cov_" + nm] = float(m["usd"].sum() / d["usd"].sum()) if d["usd"].sum() > 0 else np.nan
        q = r4[(r4.side == sd) & (r4.price_paid == lab)]
        r["r04_prints"] = int(q.prints.iloc[0]); r["r04_usd"] = float(q.usd.iloc[0]); r["r04_res_24h"] = float(q.res_24h.iloc[0]); r["r04_res_outcome"] = float(q.res_outcome.iloc[0])
        rows.append(r)
T2 = pd.DataFrame(rows); T2.to_csv(f"{OUT}/table2_replication.csv", index=False)
md(T2, "Table 2: first trades (age 0-6 h, classes L and S) by price paid; gross result per USD; R4-04 columns for comparison", "{:.4f}")
NUM["table2_buys"] = {r["price_paid"]: {k: r[k] for k in ("prints", "usd", "res_24h", "24h_p5", "24h_p95", "res_outcome", "outcome_p5", "outcome_p95", "r04_usd", "r04_res_24h", "r04_res_outcome")} for r in rows if r["side"] == "buy"}

# ------------------------------------------------------------------ Table 3: rules G and H
rows = []
for v in ("G", "H"):
    d = E[(E.variant == v) & (E.cls.isin(DEC))]
    NUM[f"status_counts_{v}"] = d["status"].value_counts().to_dict()
    s = summ(d[d.status == "ok"]); s["rule"] = v; s["triggers"] = int(len(d)); rows.append(s)
T3 = pd.DataFrame(rows); T3.to_csv(f"{OUT}/table3_rules_GH.csv", index=False)
md(T3[["rule", "triggers", "entries", "events", "notional", "cost", "ret_bids", "bids_p5", "bids_p95", "ret_mid", "mid_p5", "mid_p95", "ret_out", "out_p5", "out_p95"]], "Table 3: mirror rules G and H (classes L and S)")

# ------------------------------------------------------------------ Table 4: excluded classes apart
rows = []
for c in ("short_life", "esports"):
    d = F[F.cls == c]; NUM[f"status_counts_F_{c}"] = d["status"].value_counts().to_dict()
    s = summ(d[d.status == "ok"]); s["class"] = c; s["triggers"] = int(len(d)); rows.append(s)
T4 = pd.DataFrame(rows); T4.to_csv(f"{OUT}/table4_excluded.csv", index=False)
md(T4[["class", "triggers", "entries", "events", "notional", "cost", "ret_bids", "bids_p5", "bids_p95", "ret_mid", "mid_p5", "mid_p95", "ret_out", "out_p5", "out_p95"]], "Table 4: excluded classes (rule F, same code)")
# short crypto slug markets: descriptive only (not replayed, no book)
sc = M[M["birth"] & (M["cls"] == "short_crypto")]
res = {}
for f in sorted(glob.glob(f"{D}/hours_final/*.res.parquet")):
    t = pq.read_table(f).to_pydict()
    for c, tt, w in zip(t["cid"], t["t"], t["winner"]):
        if w is not None and c not in res: res[c] = str(int(w, 16))
scarr = pa.array(list(sc.index))
parts = []
for f in sorted(glob.glob(f"{D}/hours_final/*.tr.parquet")):
    t = pq.read_table(f, columns=["cid", "asset", "t", "price", "size", "buy"])
    t = t.filter(pc.is_in(t["cid"], value_set=scarr))
    if t.num_rows: parts.append(t)
sc_rows = {"births": int(len(sc)), "markets_with_trigger_like_print": 0, "usd_of_trigger_prints": 0.0, "gross_hold_to_outcome": None}
if parts:
    X = pa.concat_tables(parts).to_pandas()
    X["age_h"] = (X["t"] - X["cid"].map(sc["t_first"])) / H
    X = X[(X.age_h >= 0) & (X.age_h < 6) & (X.buy == 1) & (X.price >= 0.70 - 1e-9) & (X.price <= 0.90 + 1e-9)].sort_values(["cid", "t"]).drop_duplicates("cid")
    X["win"] = X["cid"].map(res)
    X["ad"] = [str(int(a, 16)) for a in X["asset"]]
    X["usd"] = X["price"] * X["size"]
    X["val"] = np.where(X["win"].isna(), np.nan, ((X["ad"] == X["win"]).astype(float) - X["price"]) * X["size"])
    m = X[X["val"].notna()]
    sc_rows.update(markets_with_trigger_like_print=int(len(X)), usd_of_trigger_prints=float(X["usd"].sum()), markets_with_outcome=int(len(m)),
                   gross_hold_to_outcome=float(m["val"].sum() / m["usd"].sum()) if len(m) else None)
NUM["short_crypto_slug_descriptive"] = sc_rows
md(pd.DataFrame([sc_rows]), "Table 4b: short crypto slug markets (not replayed; trigger-like first print only, gross hold to outcome at the print price, no fees, no book)")

# ------------------------------------------------------------------ Table 5: depth
d_in = Fdec_all[Fdec_all["status"].isin(["ok", "no_entry", "exit_after_record"]) & Fdec_all["depth_ask_le_090"].notna()]
d_x = Fok[(Fok["exit_source"] != "settled_before_exit") & Fok["depth_bid_exit"].notna()]
T5 = pd.DataFrame([{"triggers_with_entry_book": int(len(d_in)), "median_ask_usd_le_0.90_at_entry": float(d_in["depth_ask_le_090"].median()), "share_triggers_no_ask_le_0.90": float((d_in["depth_ask_le_090"] <= 0).mean()),
                    "entries_with_bid_exit": int(len(d_x)), "median_bid_usd_at_exit": float(d_x["depth_bid_exit"].median()),
                    "entries": int(len(Fok)), "share_filled_in_full": float(Fok["full_fill"].mean()), "median_entry_px": float(Fok["entry_px"].median()), "mean_entry_px_minus_trigger_px": float((Fok["entry_px"] - Fok["trig_price"]).mean())}])
T5.to_csv(f"{OUT}/table5_depth.csv", index=False)
md(T5.T.reset_index().rename(columns={"index": "item", 0: "value"}), "Table 5: depth")
NUM["table5"] = T5.iloc[0].to_dict()

# ------------------------------------------------------------------ Table 6: sensitivities (decide nothing)
rows = []
for v in ("F", "F_5s", "F_300s", "F_5usd", "F_100usd", "F_nofee"):
    d = E[(E.variant == v) & (E.cls.isin(DEC))]
    s = summ(d[d.status == "ok"]); s["variant"] = v; s["triggers"] = int(len(d)); s["no_entry"] = int((d.status == "no_entry").sum()); rows.append(s)
def addrow(name, d):
    s = summ(d); s["variant"] = name; rows.append(s)
addrow("F without augmented Other", Fok[~Fok["aug_other"].astype(bool)])
live = Fok[(~Fok["frozen_entry"].astype(bool)) & (~Fok["frozen_exit"].fillna(False).astype(bool))]
addrow("F live only (no frozen entry/exit snapshot)", live)
addrow("F without triggers contradicting the pre-print book", Fok[Fok["side_consistent"] != 0.0])
top3 = Fok.groupby("ev_key")["notional"].sum().sort_values(ascending=False).index[:3]
addrow("F without the 3 largest events by entry USD", Fok[~Fok["ev_key"].isin(top3)])
addrow("F only triggers that are the first taker buy of their token", Fok[Fok["first_buy_of_token"]])
addrow("F only rate established in the docs", Fok[Fok["rate_established"]])
addrow("F only exits from displayed bids (not settled before exit)", Fok[Fok["exit_source"] != "settled_before_exit"])
addrow("F only entries filled in full", Fok[Fok["full_fill"]])
fam = summ(Fok, key="family"); fam["variant"] = "F bootstrap over families"; rows.append(fam)
T6 = pd.DataFrame(rows); T6.to_csv(f"{OUT}/table6_sensitivities.csv", index=False)
md(T6[["variant", "triggers", "no_entry", "entries", "events", "notional", "cost", "ret_bids", "bids_p5", "bids_p95", "ret_mid", "ret_out"]], "Table 6: sensitivities and checks (decide nothing)")

# ------------------------------------------------------------------ checks
chk = {}
t_f = TRG[(TRG["kind"] == "F") & TRG["cid"].isin(Fdec_all["cid"])]
sc_ = t_f["side_consistent"].dropna()
chk["side_consistent_share_of_F_triggers_with_two_sided_book"] = float(sc_.mean()) if len(sc_) else None
chk["F_triggers_with_two_sided_prebook"] = int(len(sc_)); chk["F_triggers"] = int(len(t_f))
chk["first_buy_of_token_share_of_F_triggers"] = float(t_f["first_buy_of_token"].mean())
chk["frozen_entry_share"] = float(Fok["frozen_entry"].astype(bool).mean()); chk["frozen_exit_share"] = float(Fok["frozen_exit"].fillna(False).astype(bool).mean())
chk["entry_book_last_update_older_than_10min_share"] = float((Fok["entry_last_upd_age_s"] > 600).mean())
chk["entry_snapshot_due_equals_trigger_plus_60s"] = bool(((Fok["entry_t"] - Fok["trig_t"]) == 60000).all())
chk["no_entry_triggers_F_dec"] = int((Fdec_all["status"] == "no_entry").sum()); chk["exit_after_record_F_dec"] = int((Fdec_all["status"] == "exit_after_record").sum())
chk["no_snapshot_F_dec"] = int(Fdec_all["status"].isin(["no_snapshot", "no_exit_snapshot"]).sum())
chk["ret_by_creation_day"] = {k: float(g["res_bids"].sum() / g["cost"].sum()) for k, g in Fok.groupby("created_day")}
fam_t = Fok.groupby("family").agg(entries=("cid", "size"), cost=("cost", "sum"), result=("res_bids", "sum")).sort_values("cost", ascending=False).head(12)
fam_t["ret"] = fam_t["result"] / fam_t["cost"]
fam_t.reset_index().to_csv(f"{OUT}/families_top.csv", index=False)
md(fam_t.reset_index(), "Top event families by cost (decision exit)")
by_day = Fok.groupby("created_day").agg(entries=("cid", "size"), events=("ev_key", "nunique"), cost=("cost", "sum"), result=("res_bids", "sum"))
by_day["ret"] = by_day["result"] / by_day["cost"]
md(by_day.reset_index(), "By creation day")
_ne = Fdec_all[Fdec_all["status"] == "no_entry"]; _ok = Fdec_all[Fdec_all["status"] == "ok"]
chk["no_entry_detail"] = {"n": int(len(_ne)), "no_ask_at_all": int(_ne["best_ask"].isna().sum()), "best_ask_above_0.90": int((_ne["best_ask"] > 0.90 + 1e-9).sum()),
                          "median_best_ask_when_above": float(_ne.loc[_ne["best_ask"] > 0.90 + 1e-9, "best_ask"].median()),
                          "mean_trigger_price_no_entry": float(_ne["trig_price"].mean()), "mean_trigger_price_entry": float(_ok["trig_price"].mean()),
                          "no_entry_share_by_trigger_band": {"0.70-0.80": float((Fdec_all[Fdec_all.trig_price < 0.80 - 1e-9]["status"] == "no_entry").mean()),
                                                              "0.80-0.90": float((Fdec_all[Fdec_all.trig_price >= 0.80 - 1e-9]["status"] == "no_entry").mean())}}
NUM["checks"] = chk
json.dump(NUM, open(f"{OUT}/numbers.json", "w"), indent=1, default=str)
print(json.dumps(NUM["deciding"], indent=1, default=str))
print(json.dumps(chk, indent=1, default=str))
