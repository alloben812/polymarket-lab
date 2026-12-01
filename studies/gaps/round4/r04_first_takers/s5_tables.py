"""Step B: deciding numbers, verdict (protocol rule, INCONCLUSIVE first), tables 1-5, sensitivities, checks. Reads the outputs of s4_marks.py.
Writes out/numbers.json, out/tables.md and the csv tables in out/."""
import glob, json, os, pickle, sys, datetime as dt
import numpy as np, pandas as pd
import pyarrow as pa, pyarrow.parquet as pq, pyarrow.compute as pc

D = "/home/user/polymarket-lab/data/round4_r04_first_takers"
HR = f"{D}/hours"
OUT = "/home/user/polymarket-lab/studies/gaps/round4/r04_first_takers/out"
H = 3600000
A = json.load(open(f"{D}/stepA.json"))
H0, HEND, WEND = A["H0"], A["HEND"], A["WEND"]
M = pd.read_parquet(f"{D}/markets.parquet").set_index("cid")
P = pd.read_parquet(f"{D}/prints.parquet")
days = (WEND - H0) / (24 * H)
NUM = {"hours_processed": A["hours"], "first_hour": A["first"], "last_hour": A["last"], "birth_window_days": round(days, 3)}
md = []   # tables.md lines

def fmt(x, nd=4):
    if x is None or (isinstance(x, float) and np.isnan(x)): return "n/a"
    return f"{x:.{nd}f}" if isinstance(x, (float, np.floating)) else str(x)

def table_md(df, title):
    md.append(f"\n### {title}\n")
    md.append("| " + " | ".join(df.columns) + " |"); md.append("|" + "---|" * len(df.columns))
    for _, r in df.iterrows():
        md.append("| " + " | ".join(fmt(v) if isinstance(v, (float, np.floating)) else str(v) for v in r.values) + " |")

def ratio(d, vcol="val24", ucol="usd"):
    m = d[vcol].notna()
    u = d.loc[m, ucol].sum()
    return (d.loc[m, vcol].sum() / u) if u > 0 else np.nan

def boot(d, vcol="val24", n=2000, seed=20261201):
    m = d[d[vcol].notna()]
    e = m.groupby("ev_key").agg(u=("usd", "sum"), v=(vcol, "sum"))
    if len(e) == 0: return (np.nan, np.nan)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(e), size=(n, len(e)))
    u = e["u"].to_numpy()[idx].sum(1); v = e["v"].to_numpy()[idx].sum(1)
    r = v / u
    return (float(np.percentile(r, 5)), float(np.percentile(r, 95)))

def topshare(d, key="ev_key", col="usd"):
    s = d.groupby(key)[col].sum().sort_values(ascending=False)
    t = s.sum()
    return {"top1": float(s.iloc[:1].sum() / t) if t else np.nan, "top3": float(s.iloc[:3].sum() / t) if t else np.nan,
            "top10": float(s.iloc[:10].sum() / t) if t else np.nan, "n": int(len(s)), "top1_key": str(s.index[0]) if len(s) else None}

# ------------------------------------------------------------------ deciding set
births = M[M["birth"]]
dec_births = births[births["cls"].isin(["L", "S"])]
events_with_birth = dec_births["ev_key"].nunique()
side = pd.read_csv(f"{OUT}/side_check_50.csv")
side_pct = float(side["taker_convention_ok"].mean())
F = P[(P["cls"].isin(["L", "S"])) & (P["age_h"] < 6)].copy()      # first trades, deciding set
buys, sells = F[F["side"] == "buy"], F[F["side"] == "sell"]
D1 = buys["usd"].sum() / days
D2 = ratio(buys); D3 = ratio(sells)
b2 = boot(buys); b3 = boot(sells)
ts1 = topshare(buys)
miss_usd = F.loc[F["src24"] == "missing", "usd"].sum(); tot_usd = F["usd"].sum()
miss_share = miss_usd / tot_usd if tot_usd else np.nan
# by source
src_tab = F.groupby("src24").agg(prints=("usd", "size"), usd=("usd", "sum")).reset_index()
src_tab["share_usd"] = src_tab["usd"] / tot_usd
# day shares of D1
F["day"] = pd.to_datetime(F["t"], unit="ms", utc=True).dt.strftime("%Y-%m-%d")
dayshare = buys.assign(day=pd.to_datetime(buys["t"], unit="ms", utc=True).dt.strftime("%Y-%m-%d")).groupby("day")["usd"].sum()
NUM.update({"births_deciding": int(len(dec_births)), "births_L": int((dec_births["cls"] == "L").sum()), "births_S": int((dec_births["cls"] == "S").sum()),
            "events_with_birth": int(events_with_birth), "events_with_first_buy": int(buys["ev_key"].nunique()),
            "first_trades_prints": int(len(F)), "first_buys_prints": int(len(buys)), "first_sells_prints": int(len(sells)),
            "buy_usd_total": float(buys["usd"].sum()), "sell_usd_total": float(sells["usd"].sum()),
            "D1_usd_per_day": float(D1), "D2": float(D2), "D2_boot_p5": b2[0], "D2_boot_p95": b2[1],
            "D3": float(D3), "D3_boot_p5": b3[0], "D3_boot_p95": b3[1],
            "top_event_share_D1": ts1, "side_check_share": side_pct, "mark24_missing_usd_share": float(miss_share),
            "D1_largest_day_share": float(dayshare.max() / dayshare.sum()) if len(dayshare) else None,
            "D1_largest_day": dayshare.idxmax() if len(dayshare) else None})
Fd = F.assign(day=pd.to_datetime(F["t"], unit="ms", utc=True).dt.strftime("%Y-%m-%d"))
NUM.update({"markets_with_first_trade": int(F["cid"].nunique()), "market_days_with_first_trade": int(Fd.groupby(["cid", "day"]).ngroups), "calendar_days_with_first_trade": int(Fd["day"].nunique()),
            "births_with_first_trade_share": float(F["cid"].nunique() / max(1, len(dec_births))),
            "top_event_share_D3_sells_by_notional": topshare(sells) if len(sells) else None,
            "top_event_share_D1_by_buy_usd_with_mark": topshare(buys[buys.val24.notna()]) if len(buys) else None})
dsh = buys.assign(day=pd.to_datetime(buys["t"], unit="ms", utc=True).dt.strftime("%Y-%m-%d")).groupby("day")["usd"].sum().sort_values(ascending=False)
NUM["D1_top1_top3_day_share"] = [float(dsh.iloc[:1].sum() / dsh.sum()), float(dsh.iloc[:3].sum() / dsh.sum())] if len(dsh) else None
# verdict, INCONCLUSIVE first
reasons = []
if events_with_birth < 20: reasons.append(f"events with a birth {events_with_birth} < 20")
if side_pct < 0.95: reasons.append(f"taker-side check {side_pct:.2f} < 0.95")
if miss_share > 0.30: reasons.append(f"+24h mark missing for {miss_share:.1%} of first-trade USD > 30%")
if reasons: verdict = "INCONCLUSIVE"
elif D1 < 50: verdict = "EMPTY"
elif D1 >= 50 and D2 <= -0.05 and b2[1] < 0 and ts1["top1"] <= 0.5: verdict = "SELLERS"
elif D1 >= 50 and D2 >= 0.05 and b2[0] > 0 and ts1["top1"] <= 0.5: verdict = "BUYERS"
else: verdict = "NEUTRAL"
# what the verdict would be if the INCONCLUSIVE conditions were ignored (reported, not deciding)
if D1 < 50: v_ign = "EMPTY"
elif D2 <= -0.05 and b2[1] < 0 and ts1["top1"] <= 0.5: v_ign = "SELLERS"
elif D2 >= 0.05 and b2[0] > 0 and ts1["top1"] <= 0.5: v_ign = "BUYERS"
else: v_ign = "NEUTRAL"
NUM.update({"verdict": verdict, "inconclusive_reasons": reasons, "verdict_if_inconclusive_conditions_ignored": v_ign})
# individual condition values for results.md
NUM["conditions"] = {"events_with_birth>=20": bool(events_with_birth >= 20), "side_check>=0.95": bool(side_pct >= 0.95), "mark24_missing<=0.30": bool(miss_share <= 0.30),
                     "D1>=50": bool(D1 >= 50), "D2<=-0.05": bool(D2 <= -0.05), "D2>=+0.05": bool(D2 >= 0.05),
                     "p95(D2)<0": bool(b2[1] < 0), "p5(D2)>0": bool(b2[0] > 0), "top1<=0.5": bool(ts1["top1"] <= 0.5)}

# ------------------------------------------------------------------ sensitivities (no verdict)
def sens(name, fb, fs):
    r = {"name": name, "buy_usd": fb["usd"].sum(), "D1": fb["usd"].sum() / days, "D2": ratio(fb), "D2_p5": boot(fb)[0], "D2_p95": boot(fb)[1],
         "D3": ratio(fs), "D3_p5": boot(fs)[0], "D3_p95": boot(fs)[1], "top1": topshare(fb)["top1"] if len(fb) else np.nan}
    return r
rows = [sens("deciding (as pre-registered)", buys, sells)]
rows.append(sens("live book marks only (src24=book)", buys[buys.src24 == "book"], sells[sells.src24 == "book"]))
rows.append(sens("without marks settled before +24h", buys[buys.src24 != "settled"], sells[sells.src24 != "settled"]))
rows.append(sens("without last-print / last-valid marks", buys[~buys.src24.isin(["last_print", "last_valid"])], sells[~sells.src24.isin(["last_print", "last_valid"])]))
rows.append(sens("without replay-inconsistent prints", buys[~buys.inconsistent], sells[~sells.inconsistent]))
rows.append(sens("without augmented 'Other' markets", buys[~buys.aug_other.astype(bool)], sells[~sells.aug_other.astype(bool)]))
Fs = P[(P["cls"].isin(["L", "S", "esports"])) & (P["age_h"] < 6)]
rows.append(sens("with esports added", Fs[Fs.side == "buy"], Fs[Fs.side == "sell"]))
rows.append(sens("class L only", buys[buys.cls == "L"], sells[sells.cls == "L"]))
rows.append(sens("class S only", buys[buys.cls == "S"], sells[sells.cls == "S"]))
mid_t = (H0 + WEND) // 2
for nm_, fn in (("first half of the birth window", lambda d: d[d.created_ms < mid_t]), ("second half of the birth window", lambda d: d[d.created_ms >= mid_t])):
    rows.append(sens(nm_, fn(buys), fn(sells)))
# without the top event
top_key = ts1["top1_key"]
rows.append(sens("without the largest event", buys[buys.ev_key != top_key], sells[sells.ev_key != top_key]))
top3 = buys.groupby("ev_key")["usd"].sum().sort_values(ascending=False).index[:3]
rows.append(sens("without the three largest events", buys[~buys.ev_key.isin(top3)], sells[~sells.ev_key.isin(top3)]))
S1 = pd.DataFrame(rows)
S1.to_csv(f"{OUT}/sensitivities.csv", index=False)
table_md(S1, "Sensitivities of the deciding numbers (no verdict attached; buys = D2 side, sells = D3 side)")
NUM["sensitivities"] = rows

# by category (descriptive)
catmap = M["cat"].to_dict()
Fc = F.assign(cat=F["cid"].map(catmap))
rows = []
for c_, d in Fc.groupby("cat"):
    b, s_ = d[d.side == "buy"], d[d.side == "sell"]
    rows.append({"category": c_, "births": int((dec_births["cat"] == c_).sum()), "events": int(d["ev_key"].nunique()), "buy_usd": b.usd.sum(), "D2": ratio(b), "sell_usd": s_.usd.sum(), "D3": ratio(s_)})
Tc_ = pd.DataFrame(rows).sort_values("buy_usd", ascending=False)
Tc_.to_csv(f"{OUT}/by_category.csv", index=False)
table_md(Tc_, "By category (classes L+S, first trades; descriptive, no verdict attached)")
# ------------------------------------------------------------------ Table 1
def agg_block(d, cls_births):
    b, s = d[d.side == "buy"], d[d.side == "sell"]
    r = {"births": cls_births, "prints": len(d), "buy_usd": b.usd.sum(), "sell_usd": s.usd.sum()}
    for nm_, col in (("24h", "val24"), ("7d", "val7d"), ("outcome", "valout")):
        r["buy_res_" + nm_] = ratio(b, col); r["sell_res_" + nm_] = ratio(s, col)
        mb = b[col].notna(); ms_ = s[col].notna()
        r["buy_cov_" + nm_] = b.loc[mb, "usd"].sum() / b.usd.sum() if b.usd.sum() else np.nan
        r["sell_cov_" + nm_] = s.loc[ms_, "usd"].sum() / s.usd.sum() if s.usd.sum() else np.nan
    return r
rows = []
for cls in ["L", "S", "esports"]:
    nb = int(births[births["cls"] == cls].shape[0])
    for lo, hi, lab in ((0, 1, "0-1 h"), (1, 6, "1-6 h"), (6, 24, "6-24 h")):
        d = P[(P.cls == cls) & (P.age_h >= lo) & (P.age_h < hi)]
        r = {"class": cls, "age": lab}; r.update(agg_block(d, nb)); rows.append(r)
scj = json.load(open(f"{D}/short_crypto_agg.json"))
nb_sc = int(births[births["cls"] == "short_crypto"].shape[0])
for lab in ("0-1 h", "1-6 h", "6-24 h"):
    b = scj.get(f"{lab}|buy", {"prints": 0, "usd": 0, "usd_m24": 0, "v24": 0, "usd_out": 0, "vout": 0}); sl = scj.get(f"{lab}|sell", {"prints": 0, "usd": 0, "usd_m24": 0, "v24": 0, "usd_out": 0, "vout": 0})
    f = lambda a, k1, k2: (a[k1] / a[k2]) if a[k2] else np.nan
    rows.append({"class": "short_crypto", "age": lab, "births": nb_sc, "prints": b["prints"] + sl["prints"], "buy_usd": b["usd"], "sell_usd": sl["usd"],
                 "buy_res_24h": f(b, "v24", "usd_m24"), "sell_res_24h": f(sl, "v24", "usd_m24"), "buy_res_7d": f(b, "vout", "usd_out"), "sell_res_7d": f(sl, "vout", "usd_out"),
                 "buy_res_outcome": f(b, "vout", "usd_out"), "sell_res_outcome": f(sl, "vout", "usd_out"),
                 "buy_cov_24h": f(b, "usd_m24", "usd"), "sell_cov_24h": f(sl, "usd_m24", "usd"), "buy_cov_7d": f(b, "usd_out", "usd"), "sell_cov_7d": f(sl, "usd_out", "usd"),
                 "buy_cov_outcome": f(b, "usd_out", "usd"), "sell_cov_outcome": f(sl, "usd_out", "usd")})
T1 = pd.DataFrame(rows)
T1.to_csv(f"{OUT}/table1_class_age.csv", index=False)
table_md(T1[["class", "age", "births", "prints", "buy_usd", "sell_usd", "buy_res_24h", "sell_res_24h", "buy_res_7d", "sell_res_7d", "buy_res_outcome", "sell_res_outcome"]],
         "Table 1: by class and age (births = births of the class in the window; esports and short crypto: age from the first record; sports: see text)")
table_md(T1[["class", "age", "buy_cov_24h", "sell_cov_24h", "buy_cov_7d", "sell_cov_7d", "buy_cov_outcome", "sell_cov_outcome"]], "Table 1b: share of USD with a mark (coverage of the three result columns)")

# ------------------------------------------------------------------ Table 2
bins = [0, 0.10, 0.30, 0.70, 0.90, 1.0001]; labs = ["<0.10", "0.10-0.30", "0.30-0.70", "0.70-0.90", ">0.90"]
F2 = F.copy(); F2["pb"] = pd.cut(F2["price"], bins=bins, labels=labs, right=False)
rows = []
for sd in ("buy", "sell"):
    for lab in labs:
        d = F2[(F2.side == sd) & (F2.pb == lab)]
        rows.append({"side": sd, "price_paid": lab, "prints": len(d), "usd": d.usd.sum(), "res_24h": ratio(d, "val24"), "res_7d": ratio(d, "val7d"), "res_outcome": ratio(d, "valout")})
T2 = pd.DataFrame(rows); T2.to_csv(f"{OUT}/table2_price_bucket.csv", index=False)
table_md(T2, "Table 2: first trades (age 0-6 h, classes L+S) by price paid for the printed token")

# ------------------------------------------------------------------ Table 4 (births per day / hour)
Bt = births.copy()
Bt["day"] = pd.to_datetime(Bt["created_ms"], unit="ms", utc=True).dt.strftime("%m-%d"); Bt["hour"] = pd.to_datetime(Bt["created_ms"], unit="ms", utc=True).dt.hour
t4d = Bt.pivot_table(index="day", columns="cls", values="nm_start", aggfunc="size", fill_value=0)
# sports births (new_market rows of the sports files, by new_market hour; not read otherwise)
C = pq.read_table(f"{D}/cands.parquet", columns=["cid", "nm_hour", "klass"]).to_pandas()
sp = C[(C.klass == "sports") & (C.nm_hour >= A["first"]) & (C.nm_hour < dt.datetime.fromtimestamp(WEND / 1000, dt.timezone.utc).strftime("%Y-%m-%dT%H"))]
spd = sp.groupby(sp.nm_hour.str[5:10]).size().rename("sports (new_market hour)")
t4d = t4d.join(spd, how="outer").fillna(0).astype(int)
t4d.reset_index().to_csv(f"{OUT}/table4_births_per_day.csv", index=False)
table_md(t4d.reset_index(), "Table 4a: births per UTC day of creation by class")
t4h = Bt.pivot_table(index="hour", columns="cls", values="nm_start", aggfunc="size", fill_value=0)
t4h.reset_index().to_csv(f"{OUT}/table4_births_per_hour.csv", index=False)
table_md(t4h.reset_index(), "Table 4b: births per UTC hour of creation by class")
NUM["sports_births_new_market_rows_in_window"] = int(len(sp))

# ------------------------------------------------------------------ Table 3 and 5: need series / depth for births
dbirth = dec_births
cl_ = dbirth.index.tolist()
st = pickle.load(open(f"{D}/state.pkl", "rb"))
canon = st["canon"]
cids = sorted(set(cl_)); code = {c: i for i, c in enumerate(cids)}
mids = []
for h in sorted(os.path.basename(f)[:13] for f in glob.glob(f"{HR}/*.done.json")):
    t = pq.read_table(f"{HR}/{h}.mid.parquet", columns=["cid", "t", "adj", "pbb", "pbk"])
    if t.num_rows == 0: continue
    t = t.filter(pc.is_in(t["cid"], value_set=pa.array(cids)))
    if t.num_rows: mids.append(t)
S = pa.concat_tables(mids).to_pandas()
S["c"] = S["cid"].map(code).astype("int64"); S = S.sort_values(["c", "t"]).reset_index(drop=True)
S["adj_ff"] = S.groupby("c")["adj"].ffill()
S["plain"] = np.where((S["pbb"] > 0) & (S["pbk"] < 1) & (S["pbk"] > S["pbb"]), (S["pbb"] + S["pbk"]) / 2, np.nan)
S["plain_ff"] = S.groupby("c")["plain"].ffill()
B = np.int64(1) << 41
skey = S["c"].to_numpy() * B + S["t"].to_numpy()
def mid_at(cid_list, q):
    c = np.array([code[x] for x in cid_list], dtype=np.int64)
    j = np.searchsorted(skey, c * B + q, side="right") - 1
    ok = (j >= 0); jj = np.clip(j, 0, None); ok &= S["c"].to_numpy()[jj] == c
    v = np.where(ok, S["adj_ff"].to_numpy()[jj], np.nan)
    v = np.where(np.isnan(v) & ok, S["plain_ff"].to_numpy()[jj], v)
    return v
dbirth = dbirth.copy()
dbirth["tokcanon_dec"] = [str(int(canon[bytes.fromhex(c[2:])].hex(), 16)) if bytes.fromhex(c[2:]) in canon else None for c in dbirth.index]
dbirth["is_yes_stored"] = dbirth["tokcanon_dec"] == dbirth["tok0"]
for lab, off in (("m1h", 1), ("m24h", 24)):
    v = mid_at(dbirth.index.tolist(), (dbirth["created_ms"] + off * H).to_numpy().astype("int64"))
    dbirth[lab] = np.where(dbirth["is_yes_stored"], v, 1 - v)
    dbirth.loc[dbirth["tokcanon_dec"].isna(), lab] = np.nan
L = dbirth[dbirth["cls"] == "L"].copy()
g3 = L.groupby(["ev_key", "created_hour"]).agg(n=("m1h", "size"), n1=("m1h", lambda x: x.notna().sum()), n24=("m24h", lambda x: x.notna().sum()),
                                               sum1=("m1h", "sum"), sum24=("m24h", "sum"), neg=("negRisk", "max")).reset_index()
g3 = g3[(g3["n1"] == g3["n"])]   # groups whose every born market has a first-hour midpoint
g3["sum24_complete"] = np.where(g3["n24"] == g3["n"], g3["sum24"], np.nan)
g3["exclusive_negrisk"] = g3["neg"].astype(bool)
g3.to_csv(f"{OUT}/table3_ladder_sums.csv", index=False)
t3 = []
for lab, d in (("exclusive (negRisk) groups", g3[g3.exclusive_negrisk]), ("other groups (ladders by threshold etc.)", g3[~g3.exclusive_negrisk])):
    t3.append({"group type": lab, "groups": len(d), "median markets": d["n"].median() if len(d) else np.nan, "median sum of mids at 1 h": d["sum1"].median() if len(d) else np.nan,
               "p25": d["sum1"].quantile(.25) if len(d) else np.nan, "p75": d["sum1"].quantile(.75) if len(d) else np.nan,
               "median |sum-1| at 1 h": (d["sum1"] - 1).abs().median() if len(d) else np.nan,
               "median sum at +24 h": d["sum24_complete"].median() if len(d) else np.nan, "groups with +24h": int(d["sum24_complete"].notna().sum()),
               "median |sum-1| at +24 h": (d["sum24_complete"] - 1).abs().median() if len(d) else np.nan})
T3 = pd.DataFrame(t3); table_md(T3, "Table 3: class L, sum of Yes-token midpoints over the markets of an (event, creation hour) group (an exclusive set adds up to 1)")
# table 5 depth
dep = []
for h in sorted(os.path.basename(f)[:13] for f in glob.glob(f"{HR}/*.done.json")):
    t = pq.read_table(f"{HR}/{h}.dep.parquet")
    if t.num_rows == 0: continue
    dep.append(t.filter(pc.is_in(t["cid"], value_set=pa.array(births.index.tolist()))))
Dp = pa.concat_tables(dep).to_pandas()
Dp = Dp.drop_duplicates("cid", keep="first").merge(births[["cls"]], left_on="cid", right_index=True)
Dp = Dp[Dp["cls"].isin(["L", "S", "esports"])]
rows = []
for cls, d in Dp.groupby("cls"):
    ok = d[d["ok"] == 1]
    rows.append({"class": cls, "births with depth point": len(d), "two-sided at 1 h": len(ok), "median bid USD within 5c": ok.bid_usd.median(), "median ask USD within 5c": ok.ask_usd.median(),
                 "p25 bid": ok.bid_usd.quantile(.25), "p75 bid": ok.bid_usd.quantile(.75)})
T5 = pd.DataFrame(rows); T5.to_csv(f"{OUT}/table5_depth.csv", index=False)
table_md(T5, "Table 5: resting USD within 5 cents of the plain midpoint at 1 h after the first record (markets two-sided at that moment)")

# ------------------------------------------------------------------ per-event and per-market tables (auditor)
ev = F.groupby("ev_key").apply(lambda d: pd.Series({
    "cls": d.cls.iloc[0], "first_trades": len(d), "buy_prints": int((d.side == "buy").sum()), "buy_usd": d.loc[d.side == "buy", "usd"].sum(),
    "buy_usd_with_mark24": d.loc[(d.side == "buy") & d.val24.notna(), "usd"].sum(), "buy_val24": d.loc[d.side == "buy", "val24"].sum(),
    "sell_usd": d.loc[d.side == "sell", "usd"].sum(), "sell_usd_with_mark24": d.loc[(d.side == "sell") & d.val24.notna(), "usd"].sum(), "sell_val24": d.loc[d.side == "sell", "val24"].sum()}), include_groups=False).reset_index()
evb = dec_births.groupby("ev_key").size().rename("births")
ev = ev.merge(evb, left_on="ev_key", right_index=True, how="outer")
ev.round(4).to_csv(f"{OUT}/events.csv", index=False)
mk = F.groupby("cid").apply(lambda d: pd.Series({"cls": d.cls.iloc[0], "ev_key": d.ev_key.iloc[0], "created_ms": int(d.created_ms.iloc[0]), "n": len(d),
                                                 "buy_usd": d.loc[d.side == "buy", "usd"].sum(), "buy_val24": d.loc[d.side == "buy", "val24"].sum(),
                                                 "sell_usd": d.loc[d.side == "sell", "usd"].sum(), "sell_val24": d.loc[d.side == "sell", "val24"].sum()}), include_groups=False).reset_index()
mk = mk.round(4)
n_half = (len(mk) + 1) // 2
mk.iloc[:n_half].to_csv(f"{OUT}/market_stays_a.csv", index=False); mk.iloc[n_half:].to_csv(f"{OUT}/market_stays_b.csv", index=False)
src_tab.to_csv(f"{OUT}/mark_sources.csv", index=False)
table_md(src_tab, "Source of the +24 h mark by USD of first trades (classes L+S, buys and sells)")
ed = dayshare.rename("buy_usd").reset_index(); ed["share"] = ed["buy_usd"] / ed["buy_usd"].sum()
table_md(ed, "First-trade buy USD by day of the print")
top_ev = buys.groupby("ev_key").agg(buy_usd=("usd", "sum"), res=("val24", "sum")).sort_values("buy_usd", ascending=False).head(10).reset_index()
top_ev["share"] = top_ev["buy_usd"] / buys["usd"].sum()
top_ev = top_ev.merge(M[["event_slug"]].drop_duplicates(), left_on=top_ev["ev_key"].str[1:], right_on=M["event_id"].astype(str).reindex(M.index).values, how="left") if False else top_ev
ev_slug = M[["ev_key", "event_slug"]].drop_duplicates("ev_key").set_index("ev_key")["event_slug"]
top_ev["event_slug"] = top_ev["ev_key"].map(ev_slug)
table_md(top_ev, "Ten largest events in D1 (buy USD at age 0-6 h)")
NUM["birth_accounting"] = {"other_klass_candidates": int((M.klass == "other").sum()), "why_not": M[M.klass == "other"]["why_not"].value_counts().to_dict(),
                           "births_by_class": births["cls"].value_counts().to_dict(), "aug_other_births_deciding": int(dec_births["aug_other"].sum()),
                           "orderMinSize_births": dec_births["orderMinSize"].value_counts().head(5).to_dict()}
# replay-consistency at scale and book-less prints
FA = P[P["age_h"] < 6]
NUM["prints_age<6h_all_classes"] = int(len(FA))
NUM["prebook_share"] = float(FA["prebook"].mean()); NUM["inconsistent_share_of_prebook_prints"] = float(FA.loc[FA.prebook, "inconsistent"].mean())
NUM["inconsistent_share_by_usd"] = float(FA.loc[FA.prebook & FA.inconsistent, "usd"].sum() / FA.loc[FA.prebook, "usd"].sum())
json.dump(NUM, open(f"{OUT}/numbers.json", "w"), indent=1, default=str)
open(f"{OUT}/tables.md", "w").write("\n".join(md))
print(json.dumps({k: v for k, v in NUM.items() if k not in ("sensitivities",)}, indent=1, default=str)[:6000])
