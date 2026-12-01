"""R4-05 step B: entries of rules F, G, H from the triggers and book snapshots of the extraction pass (hours/*.trig.parquet, *.snap.parquet),
walked as written in NOTES_IMPL.md sections 3-5. Reads markets.parquet (s4_marks.py). Writes data/.../entries_all.parquet (every variant) and
out/entries_F.csv, out/entries_GH.csv. No verdict logic here (s6_tables.py)."""
import os as _os
_REPO = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), *([".."] * 4)))
import glob, json, os, re, sys, time
import numpy as np, pandas as pd
import pyarrow as pa, pyarrow.parquet as pq, pyarrow.compute as pc

D = (_REPO + "/data/round4_r05_birth_favourite")
HR = f"{D}/hours_final"
OUT = (_REPO + "/studies/gaps/round4/r05_birth_favourite/out")
H = 3600000
t0 = time.time()
meta = json.load(open(f"{D}/stepA.json"))
run_first, run_last = meta["first"], meta["last"]
RECORD_END = meta["HEND"]      # end of the last hour processed (2026-11-30 00:00 UTC when all 118 hours are done)
M = pd.read_parquet(f"{D}/markets.parquet").set_index("cid")
WEND = meta["WEND"]
hours = sorted(os.path.basename(f)[:13] for f in glob.glob(f"{HR}/*.done.json"))
hours = [h for h in hours if run_first <= h <= run_last]

# ------------------------------------------------------------------ fees (NOTES_IMPL.md section 4)
FEE = {"weather": (0.01, True), "crypto": (0.01, True), "crypto.bitcoin": (0.01, True), "finance": (0.05, True), "tech": (0.05, True), "elections": (0.05, True),
       "geopolitics": (0.0, True), "economy": (0.01, True), "pop-culture": (0.01, True), "esports": (0.05, True)}
def fee_rate(cat):
    return FEE.get(cat, (0.05, False))

def dec(h):
    return str(int(h, 16)) if isinstance(h, str) and h else None

# ------------------------------------------------------------------ load triggers and snapshots
TR = pa.concat_tables([pq.read_table(f"{HR}/{h}.trig.parquet") for h in hours], promote_options="permissive").to_pandas()
TR = TR[TR["cid"].isin(M.index[M["birth"]])].copy()
sn_tabs = [pq.read_table(f"{HR}/{h}.snap.parquet") for h in hours]
SN = pa.concat_tables(sn_tabs, promote_options="permissive")
SN = SN.filter(pc.is_in(SN["cid"], value_set=pa.array(TR["cid"].unique())))
SNd = SN.to_pydict()
snaps = {}
dups = 0
for i in range(SN.num_rows):
    k = (SNd["cid"][i], SNd["kind"][i], SNd["delay_ms"][i], SNd["phase"][i])
    if k in snaps: dups += 1
    snaps[k] = i
print("triggers (births)", len(TR), "snapshots", len(snaps), "duplicate keys", dups, "elapsed", round(time.time() - t0))

# ------------------------------------------------------------------ settlement and outcome per market
res = {}
for h in hours:
    t = pq.read_table(f"{HR}/{h}.res.parquet").to_pydict()
    for c, tt, w in zip(t["cid"], t["t"], t["winner"]):
        if w is not None and c not in res: res[c] = (tt, dec(w))
def settle_of(cid):
    """(resolution time, winner token decimal, outcome winner) : archive row first, then gamma closed with 0/1 (R4-04 settle_info)"""
    r = M.loc[cid]
    gw = None
    if r["closed"] == True and r["win_idx"] in (0, 1):
        gw = r["tok0"] if r["win_idx"] == 0 else r["tok1"]
    if cid in res:
        return res[cid][0], res[cid][1], (gw if gw is not None else res[cid][1])
    if gw is not None and r["closedTime_ms"] == r["closedTime_ms"] and r["closedTime_ms"] > 0:
        return int(r["closedTime_ms"]), gw, gw
    return None, None, gw
SET = {c: settle_of(c) for c in TR["cid"].unique()}

# last valid adjusted midpoint series of the entry markets (canonical token), R4-04 mid series
carr = pa.array(TR["cid"].unique())
mids = []
for h in hours:
    t = pq.read_table(f"{HR}/{h}.mid.parquet", columns=["cid", "t", "adj"])
    t = t.filter(pc.is_in(t["cid"], value_set=carr))
    if t.num_rows: mids.append(t)
MS = pa.concat_tables(mids, promote_options="permissive").to_pandas()
MS = MS[MS["adj"].notna()].sort_values(["cid", "t"])
MSD = {c: (g["t"].to_numpy(), g["adj"].to_numpy()) for c, g in MS.groupby("cid")}
print("mid series markets", len(MSD), "elapsed", round(time.time() - t0))

# ------------------------------------------------------------------ prints of trigger markets (side check, first_buy_of_token)
trs = []
for h in hours:
    t = pq.read_table(f"{HR}/{h}.tr.parquet", columns=["cid", "asset", "canon", "t", "price", "size", "buy", "pbb", "pbk"])
    t = t.filter(pc.is_in(t["cid"], value_set=carr))
    if t.num_rows: trs.append(t)
PR = pa.concat_tables(trs, promote_options="permissive").to_pandas()
PR = PR.sort_values(["cid", "t"])
print("prints of trigger markets", len(PR), "elapsed", round(time.time() - t0))

# ------------------------------------------------------------------ book walks
def levels_buy(i, flip):
    """ascending asks of the token from snapshot row i"""
    if not flip:
        return list(zip(SNd["ask_p"][i], SNd["ask_s"][i]))
    return [(round(1 - p, 4), s) for p, s in zip(SNd["bid_p"][i], SNd["bid_s"][i])]
def levels_sell(i, flip):
    """descending bids of the token from snapshot row i"""
    if not flip:
        return list(zip(SNd["bid_p"][i], SNd["bid_s"][i]))
    return [(round(1 - p, 4), s) for p, s in zip(SNd["ask_p"][i], SNd["ask_s"][i])]
def walk_buy(levels, budget, cap, rate):
    rem = budget; sh = 0.0; nt = 0.0; fee = 0.0
    for p, s in levels:
        if p > cap + 1e-9: break
        if s <= 0 or p <= 0: continue
        take = min(s, rem / p)
        if take <= 0: break
        sh += take; nt += take * p; fee += take * rate * p * (1 - p); rem -= take * p
        if rem <= 1e-9: break
    return sh, nt, fee
def walk_sell(levels, shares, rate):
    rem = shares; pr = 0.0; fee = 0.0
    for p, s in levels:
        if rem <= 1e-12: break
        if s <= 0: continue
        sold = min(s, rem)
        pr += sold * p; fee += sold * rate * p * (1 - p); rem -= sold
    return shares - max(rem, 0.0), pr, fee, max(rem, 0.0)
def adj_mid(i):
    """adjusted midpoint (sizes >= 5 shares) of the canonical token from snapshot row i, or nan"""
    bp = [p for p, s in zip(SNd["bid_p"][i], SNd["bid_s"][i]) if s >= 5]
    ap = [p for p, s in zip(SNd["ask_p"][i], SNd["ask_s"][i]) if s >= 5]
    return (max(bp) + min(ap)) / 2 if bp and ap else np.nan
def frozen(i):
    lt, lu = SNd["last_trade"][i], SNd["last_upd"][i]
    return bool(lt > 0 and lt > lu + 60000)

def simulate(tg, d, budget, cap, rate_on=True, other_token=False, need_band=None):
    """one entry of one trigger at delay d (ms): returns dict. other_token: rule H (the other token of the market)."""
    cid, kind = tg["cid"], tg["kind"]
    key_e = (cid, kind, d, 0); key_x = (cid, kind, d, 1)
    rate, rate_est = fee_rate(M.loc[cid, "cat"])
    if not rate_on: rate = 0.0
    o = {"status": "no_snapshot", "rate": fee_rate(M.loc[cid, "cat"])[0], "rate_established": fee_rate(M.loc[cid, "cat"])[1]}
    if key_e not in snaps:
        return o
    ie = snaps[key_e]
    flip = (tg["asset"] != tg["canon"])
    if other_token: flip = not flip
    entry_t = tg["t"] + d
    o["entry_t"] = entry_t
    o["entry_snap_due"] = SNd["due"][ie]
    lv = levels_buy(ie, flip)
    o["depth_ask_le_cap"] = float(sum(p * s for p, s in lv if p <= cap + 1e-9))
    o["depth_ask_le_090"] = float(sum(p * s for p, s in lv if p <= 0.90 + 1e-9))
    o["best_ask"] = lv[0][0] if lv else np.nan
    o["entry_last_upd_age_s"] = (SNd["due"][ie] - SNd["last_upd"][ie]) / 1000 if SNd["last_upd"][ie] > 0 else np.nan
    o["frozen_entry"] = frozen(ie)
    if need_band is not None:
        if not lv or not (need_band[0] - 1e-9 <= lv[0][0] <= need_band[1] + 1e-9):
            o["status"] = "no_entry"; return o
    sh, nt, fe = walk_buy(lv, budget, cap, rate)
    if sh <= 1e-9:
        o["status"] = "no_entry"; return o
    o.update(shares=sh, notional=nt, fee_entry=fe, cost=nt + fe, entry_px=nt / sh, full_fill=bool(nt >= budget - 1e-6))
    X = entry_t + 24 * H
    o["exit_t"] = X
    if X > RECORD_END:      # the record ends before the exit moment: excluded from the deciding numbers and counted
        o["status"] = "exit_after_record"; return o
    tok = tg["tok_dec"]
    if other_token:     # rule H holds the other token of the market
        t0_, t1_ = M.loc[cid, "tok0"], M.loc[cid, "tok1"]
        tok = t1_ if tok == t0_ else (t0_ if tok == t1_ else None)
    st_t, st_w, out_w = SET.get(cid, (None, None, None))
    outv = (1.0 if tok == out_w else 0.0) if (out_w is not None and tok is not None) else np.nan
    o["outcome_value"] = outv
    settled_before = st_t is not None and st_t <= X and st_w is not None
    settled_in_record = st_t is not None and st_t <= RECORD_END and st_w is not None
    setv = (1.0 if tok == st_w else 0.0) if (settled_in_record and tok is not None) else np.nan
    if key_x in snaps:
        ix = snaps[key_x]; o["exit_snap_due"] = SNd["due"][ix]; o["frozen_exit"] = frozen(ix)
        o["depth_bid_exit"] = float(sum(p * s for p, s in levels_sell(ix, flip)))
    else:
        ix = None
    # ---- decision exit
    if settled_before:
        o["exit_source"] = "settled_before_exit"
        o["bid_shares"] = 0.0; o["remainder"] = 0.0; o["proceeds"] = sh * setv; o["fee_exit"] = 0.0
        o["net_bids"] = sh * setv
        o["status"] = "ok"
    elif ix is None:
        o["status"] = "exit_after_record" if X > RECORD_END else "no_exit_snapshot"
        return o
    else:
        sold, pr, fx, rem = walk_sell(levels_sell(ix, flip), sh, rate)
        remv = (rem * setv if settled_in_record else 0.0)
        if rem > 1e-9 and settled_in_record and np.isnan(setv): remv = 0.0
        o["bid_shares"] = sold; o["remainder"] = rem; o["proceeds"] = pr; o["fee_exit"] = fx
        o["remainder_value"] = remv
        o["net_bids"] = pr - fx + remv
        o["exit_source"] = "bids" if rem <= 1e-9 else ("bids_partial" if sold > 1e-9 else "no_bids")
        o["status"] = "ok"
    # ---- midpoint mark
    if settled_before:
        mid = setv; o["mid_src"] = "settled"
    else:
        a = adj_mid(ix) if ix is not None else np.nan
        mid_src = "book"
        if a != a:
            ts, ads = MSD.get(cid, (np.array([]), np.array([])))
            j = np.searchsorted(ts, X, side="right") - 1
            if j >= 0 and ts[j] >= entry_t:
                a = ads[j]; mid_src = "last_valid"
            else:
                mid_src = "missing"
        mid = (a if not flip else 1 - a) if a == a else np.nan
        o["mid_src"] = mid_src
    o["mark_mid"] = mid
    o["res_bids"] = o["net_bids"] - o["cost"]
    o["res_mid"] = sh * mid - o["cost"] if mid == mid else np.nan
    o["res_out"] = sh * outv - o["cost"] if outv == outv else np.nan
    return o

# ------------------------------------------------------------------ build the trigger table
TR = TR.sort_values(["cid", "kind", "t"]).drop_duplicates(["cid", "kind"], keep="first").reset_index(drop=True)
TR["tok_dec"] = [dec(a) for a in TR["asset"]]
TR["canon"] = TR["cid"].map(PR.groupby("cid")["canon"].first())
TR["tok_idx"] = [0 if (a == M.loc[c, "tok0"]) else (1 if a == M.loc[c, "tok1"] else -1) for a, c in zip(TR["tok_dec"], TR["cid"])]
TR["age_h"] = (TR["t"] - TR["created_ms"]) / H
# first_buy_of_token and side consistency from the prints
PRb = PR[PR["buy"] == 1]
fb = {}
for (c, a), g in PRb.groupby(["cid", "asset"]):
    fb[(c, a)] = g["t"].min()
TR["first_buy_of_token"] = [bool(fb.get((c, a), -1) == t) for c, a, t in zip(TR["cid"], TR["asset"], TR["t"])]
pk = PR.set_index(["cid", "t", "asset", "price"])
side_ok = []
for c, t, a, p, can in zip(TR["cid"], TR["t"], TR["asset"], TR["price"], TR["canon"]):
    try:
        r = pk.loc[(c, t, a, p)]
        if isinstance(r, pd.DataFrame): r = r.iloc[0]
        flip = (a != r["canon"]); pc_ = 1 - p if flip else p
        two = (r["pbb"] == r["pbb"]) and (r["pbk"] == r["pbk"]) and (r["pbb"] < r["pbk"])
        if not two: side_ok.append(np.nan)
        else:
            buy_c = 0 if flip else 1
            ok = (pc_ >= r["pbk"] - 0.0005) if buy_c == 1 else (pc_ <= r["pbb"] + 0.0005)
            side_ok.append(1.0 if ok else 0.0)
    except KeyError:
        side_ok.append(np.nan)
TR["side_consistent"] = side_ok
print("trigger table", len(TR), TR["kind"].value_counts().to_dict(), "elapsed", round(time.time() - t0))

# ------------------------------------------------------------------ simulate every variant
rows = []
def add(variant, tg, d, budget, cap, rate_on=True, other=False, band=None):
    o = simulate(tg, d, budget, cap, rate_on, other, band)
    o.update(variant=variant, cid=tg["cid"], kind=tg["kind"], trig_t=tg["t"], trig_price=tg["price"], trig_size=tg["size"], age_h=tg["age_h"],
             tok_idx=tg["tok_idx"], first_buy_of_token=tg["first_buy_of_token"], side_consistent=tg["side_consistent"], delay_s=d / 1000, budget=budget)
    rows.append(o)
for tg in TR.to_dict("records"):
    if tg["kind"] == "F":
        add("F", tg, 60000, 20.0, 0.90)
        add("F_5s", tg, 5000, 20.0, 0.90)
        add("F_300s", tg, 300000, 20.0, 0.90)
        add("F_5usd", tg, 60000, 5.0, 0.90)
        add("F_100usd", tg, 60000, 100.0, 0.90)
        add("F_nofee", tg, 60000, 20.0, 0.90, rate_on=False)
    else:
        add("G", tg, 60000, 20.0, 0.30)
        add("H", tg, 60000, 20.0, 0.90, other=True, band=(0.70, 0.90))
E = pd.DataFrame(rows)
# ---- market attributes
for col in ("cls", "cat", "ev_key", "sched_h", "aug_other", "slug", "created_ms", "question"):
    E[col] = E["cid"].map(M[col])
E["deciding"] = E["cls"].isin(["L", "S"]) & (E["status"] == "ok")
E["created_day"] = pd.to_datetime(E["created_ms"], unit="ms", utc=True).dt.strftime("%Y-%m-%d")
def family(s):
    s = (s or "").lower()
    toks = [t for t in re.split(r"[^a-z0-9]+", s) if t]
    months = {"january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december", "am", "pm", "et", "utc"}
    toks = [t for t in toks if not re.fullmatch(r"\d+(am|pm)?", t) and t not in months]
    return "-".join(toks[:5]) if toks else "?"
evslug = M["event_slug"] if "event_slug" in M.columns else M["slug"]
E["family"] = [family(es if isinstance(es, str) else sl) for es, sl in zip(E["cid"].map(evslug), E["slug"])]
E.to_parquet(f"{D}/entries_all.parquet")
TR.to_parquet(f"{D}/triggers.parquet")
print("entries rows", len(E), E.groupby("variant")["status"].value_counts().unstack(fill_value=0).to_string(), "elapsed", round(time.time() - t0))

# ---- csv (decisive F rows, one per trigger; G and H)
cols = ["cid", "ev_key", "cls", "deciding", "cat", "family", "created_day", "created_ms", "trig_t", "entry_t", "exit_t", "tok_idx", "trig_price", "trig_size", "age_h", "first_buy_of_token",
        "side_consistent", "status", "shares", "entry_px", "notional", "fee_entry", "cost", "exit_source", "bid_shares", "remainder", "proceeds", "fee_exit", "net_bids",
        "mark_mid", "mid_src", "outcome_value", "res_bids", "res_mid", "res_out", "rate", "rate_established", "frozen_entry", "frozen_exit", "depth_ask_le_090", "depth_bid_exit",
        "best_ask", "entry_last_upd_age_s", "sched_h", "aug_other"]
def wr(df, name):
    df = df[[c for c in cols if c in df.columns]].copy()
    for c in df.columns:
        if df[c].dtype == float: df[c] = df[c].round(5)
    df.to_csv(f"{OUT}/{name}", index=False)
    print(name, len(df), os.path.getsize(f"{OUT}/{name}"))
wr(E[E["variant"] == "F"], "entries_F.csv")
g = E[E["variant"].isin(["G", "H"])].copy()
g["rule"] = g["variant"]; cols.insert(0, "rule")
wr(g, "entries_GH.csv")
json.dump({"elapsed": round(time.time() - t0), "dups": dups, "n_trig": int(len(TR))}, open(f"{D}/stepB.json", "w"))
