"""Step A of the analysis: market table, births, classes, prints with age, marks at +24 h / +7 d / outcome.
Reads data/round4_r04_first_takers/{cands.parquet, gamma_births.jsonl, hours/*}. Writes data/round4_r04_first_takers/{markets.parquet,
prints.parquet}. No verdict logic here (s5_tables.py)."""
import glob, json, os, sys, time, datetime as dt
import numpy as np, pandas as pd
import pyarrow as pa, pyarrow.parquet as pq, pyarrow.compute as pc

D = "/home/user/polymarket-lab/data/round4_r04_first_takers"
HR = f"{D}/hours"
H = 3600000
t_start = time.time()

done = sorted(os.path.basename(f)[:13] for f in glob.glob(f"{HR}/*.done.json"))
# keep the contiguous run starting at the first hour
def hts(tag): return int(dt.datetime.strptime(tag, "%Y-%m-%dT%H").replace(tzinfo=dt.timezone.utc).timestamp()) * 1000
run = [done[0]]
for h in done[1:]:
    if hts(h) == hts(run[-1]) + H: run.append(h)
    else: break
H0 = hts(run[0]); HEND = hts(run[-1]) + H
WEND = HEND - 30 * H
print("hours processed", len(run), run[0], run[-1], "birth window end", dt.datetime.fromtimestamp(WEND / 1000, dt.timezone.utc))

cands = pq.read_table(f"{D}/cands.parquet").to_pandas()
cands["nm_start"] = cands["nm_hour"].map(hts)
# first record
fsd = {}
for h in run:
    t = pq.read_table(f"{HR}/{h}.fs.parquet").to_pydict()
    for c, x in zip(t["cid"], t["t_first"]):
        fsd.setdefault(c, x)
cands["t_first"] = cands["cid"].map(fsd)
# gamma
G = {}
with open(f"{D}/gamma_births.jsonl") as f:
    for line in f:
        r = json.loads(line); G[r["cid"]] = r
g = pd.DataFrame(list(G.values()))
def ms(s):
    return pd.to_datetime(s, utc=True, errors="coerce").astype("int64") // 10**6 if len(s) else s
for col in ("createdAt", "endDate", "closedTime", "startDate"):
    x = pd.to_datetime(g[col], utc=True, errors="coerce")
    g[col + "_ms"] = np.where(x.isna(), -1, x.dt.tz_convert(None).astype("datetime64[ms]").astype("int64"))
def winner_idx(op):
    try:
        v = [float(x) for x in json.loads(op)]
    except Exception:
        return -1
    if v == [1.0, 0.0]: return 0
    if v == [0.0, 1.0]: return 1
    return -1
g["win_idx"] = g["outcomePrices"].map(winner_idx)
def tok(s, i):
    try:
        l = json.loads(s); return l[i]
    except Exception:
        return None
g["tok0"] = g["clobTokenIds"].map(lambda s: tok(s, 0)); g["tok1"] = g["clobTokenIds"].map(lambda s: tok(s, 1))
g = g.drop_duplicates("cid", keep="last").set_index("cid")
M = cands.set_index("cid").join(g[["createdAt_ms", "endDate_ms", "closedTime_ms", "closed", "win_idx", "tok0", "tok1", "orderMinSize", "negRisk", "negRiskOther", "event_id",
                                   "event_slug", "event_negRiskAugmented"]], how="left")
M["has_gamma"] = M["createdAt_ms"].notna()
M = M[M["klass"] != "sports"].copy()
# class and creation time
cat_crypto = M["cat"].str.startswith("crypto")
endt = np.where(M["closedTime_ms"].fillna(-1) > 0, M["closedTime_ms"], M["endDate_ms"].fillna(-1))
life_h = (endt - M["createdAt_ms"].fillna(0)) / H
M["life_h"] = np.where(M["has_gamma"] & (endt > 0), life_h, np.nan)
M["created_ms"] = np.where(M["klass"] == "other", M["createdAt_ms"], M["t_first"])
M["created_src"] = np.where(M["klass"] == "other", "gamma", "first_record")
def klass2(r):
    if r.klass == "esports": return "esports"
    if r.klass == "short_crypto_slug": return "short_crypto"
    if r.cat.startswith("crypto") and r.life_h == r.life_h and r.life_h < 24: return "short_crypto"
    return "dec"
M["cls0"] = [klass2(r) for r in M.itertuples()]
# birth rule
tf = M["t_first"]
gap = tf - M["created_ms"]
inwin = (M["created_ms"] >= H0) & (M["created_ms"] < WEND)
first_ok = np.where(M["klass"] == "other", (gap >= -300000) & (gap <= H),
                    (tf >= M["nm_start"] - H) & (tf <= M["nm_start"] + 2 * H))
M["birth"] = M["created_ms"].notna() & tf.notna() & inwin & first_ok
M["why_not"] = np.select([~M["has_gamma"] & (M["klass"] == "other"), tf.isna(), ~inwin.fillna(False), ~pd.Series(first_ok, index=M.index)],
                         ["no_gamma_record", "no_record_in_hours", "created_outside_window", "first_record_too_late_or_early"], "birth")
# class L / S : events with >= 3 markets created in the same UTC hour (any candidate with a gamma record)
M["ev_key"] = np.where(M["event_id"].notna(), "e" + M["event_id"].astype(str), M.index)
M["created_hour"] = (M["created_ms"] // H).where(M["created_ms"].notna())
grp = M[M["klass"] == "other"].groupby(["ev_key", "created_hour"]).size().rename("grp_n")
M = M.join(grp, on=["ev_key", "created_hour"])
M["grp_n"] = M["grp_n"].fillna(1)
M["cls"] = np.where(M["cls0"] == "dec", np.where(M["grp_n"] >= 3, "L", "S"), M["cls0"])
M["aug_other"] = (M["negRiskOther"] == True) | ((M["event_negRiskAugmented"] == True) & M["question"].str.startswith("Other"))
M["hex_to_dec_tok0"] = M["tok0"]
M.reset_index().to_parquet(f"{D}/markets.parquet")
print("markets table", len(M), M["cls"].value_counts().to_dict(), "births", int(M["birth"].sum()), M.groupby("cls")["birth"].sum().to_dict())
print("why not (other klass):", M[M["klass"] == "other"]["why_not"].value_counts().to_dict())

# ---------- prints (classes L, S, esports; short crypto is handled by streaming below) ----------
def dec_of(series):
    cats = series.cat.categories
    d = np.array([str(int(x, 16)) if isinstance(x, str) else None for x in cats], dtype=object)
    codes = series.cat.codes.to_numpy()
    return np.where(codes >= 0, d[np.clip(codes, 0, None)], None)

use = set(M.index[M["birth"] & M["cls"].isin(["L", "S", "esports"])])
usearr = pa.array(sorted(use))
parts = []
for h in run:
    t = pq.read_table(f"{HR}/{h}.tr.parquet")
    t = t.filter(pc.is_in(t["cid"], value_set=usearr))
    if t.num_rows: parts.append(t)
T = pa.concat_tables(parts).to_pandas(strings_to_categorical=True) if parts else pd.DataFrame()
print("prints of births (all ages <24h)", len(T))
Mx = M[["created_ms", "cls", "ev_key", "t_first", "aug_other"]]
T["created_ms"] = T["cid"].map(Mx["created_ms"].to_dict()).astype("float64")
T["cls"] = T["cid"].map(Mx["cls"].to_dict()).astype(str)
T["ev_key"] = T["cid"].map(Mx["ev_key"].to_dict()).astype(str)
T["t_first"] = T["cid"].map(Mx["t_first"].to_dict()).astype("float64")
T["aug_other"] = T["cid"].map(Mx["aug_other"].to_dict()).astype(bool)
T["age_h"] = (T["t"] - T["created_ms"]) / H
T = T[(T["age_h"] >= 0) & (T["age_h"] < 24)].copy()
T["cid"] = T["cid"].astype(str).astype("category"); T["asset"] = T["asset"].astype(str).astype("category")
T["canon"] = T["canon"].astype("category")
T["usd"] = T["price"] * T["size"]
T["asset_dec"] = dec_of(T["asset"]); T["canon_dec"] = dec_of(T["canon"])
T["flip"] = (T["canon_dec"].notna()) & (T["asset_dec"] != T["canon_dec"])
pc_ = np.where(T["flip"], 1 - T["price"], T["price"]); buy_c = np.where(T["flip"], 1 - T["buy"], T["buy"])
two = ((T["pbb"] < T["pbk"]) & T["pbb"].notna() & T["pbk"].notna()).to_numpy()
cons = np.where(buy_c == 1, pc_ >= T["pbk"].to_numpy() - 0.0005, pc_ <= T["pbb"].to_numpy() + 0.0005)
T["prebook"] = two
T["inconsistent"] = two & ~cons
T = T.reset_index(drop=True)

# ---------- settlement / outcome per market ----------
res = {}
for h in run:
    t = pq.read_table(f"{HR}/{h}.res.parquet").to_pydict()
    for c, tt, w in zip(t["cid"], t["t"], t["winner"]):
        if w is not None and c not in res: res[c] = (tt, str(int(w, 16)))
Mg = M[["closed", "win_idx", "closedTime_ms", "tok0", "tok1"]]
def settle_info(cid):
    """(settlement time ms for marks, winner decimal token, outcome winner) of a market"""
    r = Mg.loc[cid]
    gw = None
    if r["closed"] == True and r["win_idx"] in (0, 1):
        gw = r["tok0"] if r["win_idx"] == 0 else r["tok1"]
    if cid in res:
        return res[cid][0], res[cid][1], (gw if gw is not None else res[cid][1])
    if gw is not None and r["closedTime_ms"] == r["closedTime_ms"] and r["closedTime_ms"] > 0:
        return int(r["closedTime_ms"]), gw, gw
    return np.nan, None, gw
SI = {c: settle_info(c) for c in T["cid"].cat.categories}
ccodes = T["cid"].cat.codes.to_numpy()
cats = list(T["cid"].cat.categories)
st_arr = np.array([SI[c][0] for c in cats], dtype="float64")[ccodes]
sw_arr = np.array([SI[c][1] for c in cats], dtype=object)[ccodes]
ow_arr = np.array([SI[c][2] for c in cats], dtype=object)[ccodes]

# ---------- marks ----------
cids = cats; code = {c: i for i, c in enumerate(cids)}
carr = pa.array(cids)
mids = []
for h in run:
    t = pq.read_table(f"{HR}/{h}.mid.parquet", columns=["cid", "t", "adj", "pbb", "pbk"])
    t = t.filter(pc.is_in(t["cid"], value_set=carr))
    if t.num_rows:
        t = t.append_column("c", pc.index_in(t["cid"], value_set=carr).cast(pa.int64())).drop(["cid"])
        mids.append(t)
S = pa.concat_tables(mids).to_pandas()
S = S.sort_values(["c", "t"]).reset_index(drop=True)
S["vt"] = np.where(S["adj"].notna(), S["t"], np.nan)
S["vt"] = S.groupby("c")["vt"].ffill()
S["adj_ff"] = S.groupby("c")["adj"].ffill()
B = np.int64(1) << 41
skey = S["c"].to_numpy() * B + S["t"].to_numpy()
Sc = S["c"].to_numpy(); Sadj = S["adj"].to_numpy(); Svt = S["vt"].to_numpy(); Sff = S["adj_ff"].to_numpy()
print("mid rows used", len(S), "elapsed", round(time.time() - t_start))
Tc = ccodes.astype("int64")
tprint = T["t"].to_numpy()
q24 = tprint + 24 * H
j = np.searchsorted(skey, Tc * B + q24, side="right") - 1
ok = j >= 0; jj = np.clip(j, 0, None); ok &= (Sc[jj] == Tc)
# the series covers 50 h after the first record: a mark time beyond 49 h would only repeat the last stored point -> missing
ok &= (q24 <= T["t_first"].to_numpy() + 49 * H)
adj = Sadj[jj]; vt = Svt[jj]; adjff = Sff[jj]
src = np.full(len(T), "missing", dtype=object); mk = np.full(len(T), np.nan)
live = ok & ~np.isnan(adj)
mk[live] = adj[live]; src[live] = "book"
lastv = ok & np.isnan(adj) & ~np.isnan(vt) & (vt >= tprint)
mk[lastv] = adjff[lastv]; src[lastv] = "last_valid"
isset = ~np.isnan(st_arr) & (st_arr <= q24)
mk_tok = np.where(T["flip"], 1 - mk, mk)
asset_won = (T["asset_dec"].to_numpy() == sw_arr)
set_tok = np.where(asset_won, 1.0, 0.0)
mk_tok = np.where(isset, set_tok, mk_tok)
src = np.where(isset, "settled", src)
T["mk24"] = mk_tok; T["src24"] = src
miss = (T["src24"] == "missing").to_numpy()
if miss.any():
    # last print of the same market (any token, canonical space) at or before q24: stale fallback, flagged
    lp = pd.DataFrame({"c": Tc, "t": tprint, "pcan": pc_}).sort_values(["c", "t"]).reset_index(drop=True)
    pk = lp["c"].to_numpy() * B + lp["t"].to_numpy()
    jp = np.searchsorted(pk, Tc * B + q24, side="right") - 1
    okp = (jp >= 0); jpc = np.clip(jp, 0, None); okp &= lp["c"].to_numpy()[jpc] == Tc
    pcan_last = np.where(okp, lp["pcan"].to_numpy()[jpc], np.nan)
    pt = np.where(T["flip"], 1 - pcan_last, pcan_last)
    use_p = miss & ~np.isnan(pt) & T["canon_dec"].notna().to_numpy()
    T.loc[use_p, "mk24"] = pt[use_p]; T.loc[use_p, "src24"] = "last_print"
T["settled_before_24"] = isset
# +7 d: plain midpoint from the late rows
late = []
for h in run:
    t = pq.read_table(f"{HR}/{h}.late.parquet")
    t = t.filter(pc.is_in(t["cid"], value_set=carr))
    if t.num_rows:
        t = t.append_column("c", pc.index_in(t["cid"], value_set=carr).cast(pa.int64())).drop(["cid"]); late.append(t)
if late:
    L = pa.concat_tables(late).to_pandas()
    L = L.sort_values(["c", "t"]).reset_index(drop=True)
    L["plain"] = np.where((L["bb"] > 0) & (L["bk"] < 1) & (L["bk"] > L["bb"]), (L["bb"] + L["bk"]) / 2, np.nan)
    L["plain_ff"] = L.groupby("c")["plain"].ffill()
    lkey = L["c"].to_numpy() * B + L["t"].to_numpy()
    q7 = tprint + 168 * H
    jl = np.searchsorted(lkey, Tc * B + q7, side="right") - 1
    okl = (jl >= 0); jc = np.clip(jl, 0, None); okl &= L["c"].to_numpy()[jc] == Tc
    okl &= (q7 - L["t"].to_numpy()[jc]) <= 6 * H     # the row must lie in the 6 h before q7
    m7 = np.where(okl, L["plain_ff"].to_numpy()[jc], np.nan)
else:
    m7 = np.full(len(T), np.nan)
isset7 = ~np.isnan(st_arr) & (st_arr <= tprint + 168 * H)
m7_tok = np.where(T["flip"], 1 - m7, m7)
m7_tok = np.where(isset7, set_tok, m7_tok)
T["mk7d"] = m7_tok; T["src7d"] = np.where(isset7, "settled", np.where(np.isnan(m7), "missing", "plain_mid"))
out_tok = np.where(pd.isna(ow_arr), np.nan, np.where(T["asset_dec"].to_numpy() == ow_arr, 1.0, 0.0))
T["mk_out"] = out_tok
sgn = np.where(T["buy"] == 1, 1.0, -1.0)
for nm_, col in (("24", "mk24"), ("7d", "mk7d"), ("out", "mk_out")):
    T["val" + nm_] = sgn * (T[col] - T["price"]) * T["size"]
T["side"] = np.where(T["buy"] == 1, "buy", "sell")
keep = ["cid", "t", "age_h", "cls", "ev_key", "aug_other", "side", "price", "size", "usd", "flip", "prebook", "inconsistent", "mk24", "src24", "settled_before_24",
        "mk7d", "src7d", "mk_out", "val24", "val7d", "valout", "created_ms", "t_first"]
T["cid"] = T["cid"].astype(str)
T[keep].to_parquet(f"{D}/prints.parquet")

# ---------- short crypto: streaming, mark = settlement (all these markets live under 24 h by class definition) ----------
sc = set(M.index[M["birth"] & (M["cls"] == "short_crypto")])
scarr = pa.array(sorted(sc))
Mc = M["created_ms"].to_dict()
SIc = {}
agg = {}
nmiss_win = 0
for h in run:
    t = pq.read_table(f"{HR}/{h}.tr.parquet", columns=["cid", "asset", "t", "price", "size", "buy"])
    t = t.filter(pc.is_in(t["cid"], value_set=scarr))
    if not t.num_rows: continue
    df = t.to_pandas()
    df["age_h"] = (df["t"] - df["cid"].map(Mc)) / H
    df = df[(df.age_h >= 0) & (df.age_h < 24)]
    if df.empty: continue
    for c in df["cid"].unique():
        if c not in SIc: SIc[c] = settle_info(c)
    adec = {a: str(int(a, 16)) for a in df["asset"].unique()}
    df["ad"] = df["asset"].map(adec)
    sw = df["cid"].map(lambda c: SIc[c][2]); stt = df["cid"].map(lambda c: SIc[c][0]).astype("float64")
    df["usd"] = df["price"] * df["size"]
    df["out"] = np.where(sw.isna(), np.nan, (df["ad"] == sw).astype(float))
    df["sgn"] = np.where(df["buy"] == 1, 1.0, -1.0)
    # settled at or before +24h and +7d of the print? (settlement time known) else the +24h mark is missing
    df["s24"] = (stt <= df["t"] + 24 * H) & sw.notna()
    df["v24"] = np.where(df["s24"], df["sgn"] * (df["out"] - df["price"]) * df["size"], np.nan)
    df["vout"] = df["sgn"] * (df["out"] - df["price"]) * df["size"]
    df["bucket"] = pd.cut(df["age_h"], [0, 1, 6, 24], right=False, labels=["0-1 h", "1-6 h", "6-24 h"])
    for (b, sd), g in df.groupby(["bucket", "buy"], observed=True):
        k = (str(b), "buy" if sd == 1 else "sell")
        a = agg.setdefault(k, {"prints": 0, "usd": 0.0, "usd_m24": 0.0, "v24": 0.0, "usd_out": 0.0, "vout": 0.0})
        a["prints"] += len(g); a["usd"] += g["usd"].sum()
        m = g["v24"].notna(); a["usd_m24"] += g.loc[m, "usd"].sum(); a["v24"] += g.loc[m, "v24"].sum()
        m = g["vout"].notna(); a["usd_out"] += g.loc[m, "usd"].sum(); a["vout"] += g.loc[m, "vout"].sum()
json.dump({f"{k[0]}|{k[1]}": v for k, v in agg.items()}, open(f"{D}/short_crypto_agg.json", "w"), indent=1)
json.dump({"hours": len(run), "first": run[0], "last": run[-1], "H0": H0, "HEND": HEND, "WEND": WEND, "elapsed": round(time.time() - t_start)}, open(f"{D}/stepA.json", "w"))
print(T.groupby(["cls", "side"], observed=True).agg(n=("usd", "size"), usd=("usd", "sum")).to_string())
print(T["src24"].value_counts().to_dict(), "elapsed", round(time.time() - t_start))
print("short crypto agg", {f"{k[0]}|{k[1]}": (v["prints"], round(v["usd"])) for k, v in agg.items()})
