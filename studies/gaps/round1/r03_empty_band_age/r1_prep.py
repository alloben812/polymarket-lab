"""RND1-03 step 1: reproduction gate, start dates per (market, day), minute frames with age and liveness.
usage: python3 -I r1_prep.py
Writes data/r03_empty_band_age/frame_<day>.parquet (explicit schema), starts.parquet, out/gate.json.
"""
import datetime as dt, json, os, sys
import numpy as np, pandas as pd, pyarrow as pa, pyarrow.parquet as pq
import os as _os
REPO = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../../.."))

D = REPO + "/data"
RYM = D + "/rewards_yield_map"
OUT = REPO + "/data/r03_empty_band_age"
RES = REPO + "/studies/gaps/round1/r03_empty_band_age/out"
MAINOUT = REPO + "/studies/gaps/rewards_yield_map/out"
DAYS = ["2026-11-26", "2026-11-27", "2026-11-28", "2026-11-29"]
D30 = "2026-11-30"
CIDS = sorted(json.load(open(RYM + "/candidates.json")))
COLS = ["ci", "minute", "R", "bb", "ba", "valid_s", "valid_q", "comp0", "comp" + "h", "nprint", "in_both0", "in_bothh", "sh_bothh"]


def load_day(day, build):
    fs = [f"{build}/min_{day}.s{j}.parquet" for j in range(3)]
    fr = [pq.read_table(f, columns=COLS).to_pandas() for f in fs if os.path.exists(f)]
    return pd.concat(fr, ignore_index=True)


def ms(datestr):
    return int(dt.datetime.strptime(datestr, "%Y-%m-%d").replace(tzinfo=dt.timezone.utc).timestamp() * 1000)


gate = {}
# ------------------------------------------------------------------ gate: reproduction from the main run's tables
U = pd.read_csv(MAINOUT + "/universe_market_days.csv")
r = U[U.date.isin(["2026-11-28", "2026-11-29"])]
gate["report_md"] = int(len(r))
gate["net_all_halfP"] = float(r.net__halfP.sum())
gate["net_comp0_halfP"] = float(r[r.comp_med == 0].net__halfP.sum())
gate["md_comp0"] = int((r.comp_med == 0).sum())
gate["repro_ok"] = bool(round(gate["net_comp0_halfP"]) == 1271 and round(gate["net_all_halfP"]) == 1979)

# ------------------------------------------------------------------ params / starts
P = json.load(open(RYM + "/params.json"))
P30 = json.load(open(OUT + "/params30.json"))


def loadj(f):
    o = {}
    for x in json.load(open(f)):
        o.setdefault(x["condition_id"], x)
    return o


old = loadj(D + "/r3/reward_markets_all.json"); new = loadj(RYM + "/reward_markets_2026-11-30T204919Z.json")
rows = []
for ci, cid in enumerate(CIDS):
    per = P30.get(cid, {})
    for day, p in per.items():
        x = (new if p["src"] == "new" else old)[cid]
        act = [c for c in x["rewards_config"] if c["start_date"][:10] <= day and c["end_date"][:10] >= day]
        assert len(act) == 1 and abs(act[0]["rate_per_day"] - p["rate"]) < 1e-6
        rows.append((ci, day, act[0]["start_date"][:10], p["src"], int(cid in old), int(cid in new)))
ST = pd.DataFrame(rows, columns=["ci", "day", "start", "src", "in_old", "in_new"])
G = json.load(open(RYM + "/gamma.json"))
ca = {}
for ci, cid in enumerate(CIDS):
    g = G.get(cid)
    if g and g.get("createdAt"):
        ca[ci] = int(pd.Timestamp(g["createdAt"]).timestamp() * 1000)
ST["created_ms"] = ST.ci.map(ca)
# first-ever flag for T2 sensitivity: market not in the 27 Nov snapshot, or its old config started the same day as the chosen start
def oldstart(ci):
    x = old.get(CIDS[ci])
    if not x or not x["rewards_config"]:
        return None
    return min(c["start_date"][:10] for c in x["rewards_config"])
ST["old_start"] = ST.ci.map(oldstart)
ST.to_parquet(OUT + "/starts.parquet")
S = ST.set_index(["ci", "day"])

# ------------------------------------------------------------------ frames
ev = U.drop_duplicates("ci").set_index("ci").event.to_dict()
gate["median_recompute"] = {}
frames = {}
for day in DAYS + [D30]:
    build = RYM + "/build" if day != D30 else OUT + "/build30"
    if not os.path.exists(f"{build}/min_{day}.s0.parquet"):
        gate["day_missing_" + day] = True
        continue
    df = load_day(day, build)
    if day == D30:
        df = df[(df.minute - ms(day) // 60000) < 300]
    df["mod"] = (df.minute - ms(day) // 60000).astype(np.int16)
    df["valid"] = df.valid_s & ~np.isnan(df.comp0)
    df["validh"] = df.valid_s & ~np.isnan(df["comph"])
    df["placeable"] = df.valid & df.valid_q & df.in_both0
    df["dday"] = np.int8(0 if day == D30 else 0)
    frames[day] = df

# gate sanity: recompute comp_med for market-days from tables and compare with the csv (days 26-29)
chk = []
for day in DAYS:
    df = frames[day]
    v = df[df.valid]
    med = v.groupby("ci").comp0.median().rename("m0")
    vh = df[df.validh]
    medh = vh.groupby("ci")["comph"].median().rename("mh")
    t = pd.concat([med, medh], axis=1).reset_index(); t["date"] = day
    chk.append(t)
chk = pd.concat(chk)
M = U.merge(chk, on=["ci", "date"], how="left")
gate["csv_vs_tables_comp_med_maxabs"] = float(np.nanmax(np.abs(M.comp_med - M.m0)))
gate["csv_vs_tables_md"] = int(len(M)); gate["csv_vs_tables_nan_in_tables"] = int(M.m0.isna().sum())
gate["csv_comp_med_nan"] = int(U.comp_med.isna().sum())
rr = M[M.date.isin(["2026-11-28", "2026-11-29"])]
gate["sensitivity_comph_net_for_median0"] = float(rr[rr.mh == 0].net__halfP.sum()); gate["sensitivity_comph_md_median0"] = int((rr.mh == 0).sum())

# ------------------------------------------------------------------ liveness (trailing 120 minutes, along each market's rows)
allf = []
for day in DAYS + [D30]:
    if day in frames:
        f = frames[day]
        allf.append(pd.DataFrame({"ci": f.ci.values, "minute": f.minute.values, "bb": f.bb.values, "ba": f.ba.values, "pr": f.nprint.values > 0}))
A = pd.concat(allf, ignore_index=True)
A["ord"] = np.arange(len(A))
A = A.sort_values(["ci", "minute"], kind="stable")
newm = A.ci.values != np.roll(A.ci.values, 1); newm[0] = True
chg = newm | (A.bb.values != np.roll(A.bb.values, 1)) | (A.ba.values != np.roll(A.ba.values, 1)) | A.pr.values
lc = np.where(chg, A.minute.values, 0).astype(np.int64)
# running max within market: markets are contiguous, minutes increasing, so a global running max works after resetting per market
lc = np.maximum.accumulate(lc)
A["live"] = (A.minute.values - lc) <= 120
A = A.sort_values("ord")
off = 0
for day in DAYS + [D30]:
    if day in frames:
        n = len(frames[day]); frames[day]["live"] = A.live.values[off:off + n]; off += n

# ------------------------------------------------------------------ ages and save
sch_f = {"ci": pa.int32(), "minute": pa.int64(), "mod": pa.int16(), "R": pa.float32(), "valid": pa.bool_(), "placeable": pa.bool_(), "live": pa.bool_(),
         "comp0": pa.float32(), "comph": pa.float32(), "validh": pa.bool_(), "nprint": pa.int32(), "shh": pa.float32(), "okh": pa.bool_(),
         "age1_h": pa.float32(), "age2_h": pa.float32(), "event": pa.int64()}
for day, f in frames.items():
    k = pd.MultiIndex.from_arrays([f.ci.values, np.full(len(f), day)])
    stt = S.reindex(k)
    assert stt["start"].notna().all()
    st_ms = ((pd.to_datetime(stt["start"].values) - pd.Timestamp("1970-01-01")) // pd.Timedelta("1ms")).values
    f["age1_h"] = ((f.minute.values * 60000 - np.asarray(st_ms, float)) / 3.6e6).astype(np.float32)
    f["age2_h"] = ((f.minute.values * 60000 - stt["created_ms"].values.astype(float)) / 3.6e6).astype(np.float32)
    f["okh"] = f.valid_s & f.in_bothh & ~np.isnan(f.sh_bothh)
    f["shh"] = f.sh_bothh
    f["event"] = f.ci.map(ev).fillna(-1).astype(np.int64)
    out = f[list(sch_f)]
    pq.write_table(pa.Table.from_pandas(out, schema=pa.schema(list(sch_f.items())), preserve_index=False), f"{OUT}/frame_{day}.parquet", compression="zstd")
    gate[f"rows_{day}"] = int(len(f)); gate[f"valid_{day}"] = int(f.valid.sum()); gate[f"live_valid_{day}"] = int((f.valid & f.live).sum())
    gate[f"neg_age1_{day}"] = int((f.age1_h < 0).sum()); gate[f"nan_age1_{day}"] = int(np.isnan(f.age1_h).sum()); gate[f"nan_age2_{day}"] = int(np.isnan(f.age2_h).sum())
json.dump(gate, open(RES + "/gate.json", "w"), indent=1)
print(json.dumps(gate, indent=1))
