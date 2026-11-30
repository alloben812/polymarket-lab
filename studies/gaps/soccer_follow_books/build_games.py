"""Market list, in-sample / out-of-sample split and candidate hours for the football follow study.
usage: python3 -I build_games.py <repo_root> <data_dir> <study_out_dir>
Families: studies/gaps/exchange_sweep_tapes/families.py (raw_family) on the lab gamma listing (data/gaps_calibration_map/listing),
reading as s1_select.py does (one row per cid). In-sample = every gamma event with at least one market in sample_full.json.gz whose
fam is soccer-top-ml or soccer-other-ml. Out-of-sample = all other events of the two families with start 2026-08-18 .. 2026-11-29.
Match start = the earliest gameStartTime of the event's markets. Candidate hour = >= 5 out-of-sample matches in play
(start <= hour end and start + 135 min >= hour start). Order = sha1(hour tag).
"""
import sys, os, gzip, json, glob, hashlib, collections
import pandas as pd
root, D, sout = sys.argv[1:4]
sys.path.insert(0, f"{root}/studies/gaps/exchange_sweep_tapes")
from families import raw_family
rows = {}
for p in sorted(glob.glob(f"{root}/data/gaps_calibration_map/listing/*.jsonl.gz")):
    for l in gzip.open(p, "rt"):
        r = json.loads(l); rows[r["cid"]] = r
S = json.load(gzip.open(f"{root}/studies/gaps/exchange_sweep_tapes/sample_full.json.gz", "rt"))
samp = {r["cid"] for r in S if r["fam"] in ("soccer-top-ml", "soccer-other-ml")}
M = []
for r in rows.values():
    f = raw_family(r)
    if f in ("soccer-top-ml", "soccer-other-ml"):
        gs = r.get("gameStartTime") or r.get("eventStartTime")
        st = pd.Timestamp(gs); st = st.tz_convert("UTC") if st.tzinfo else st.tz_localize("UTC")
        op = r.get("op") or []
        M.append({"cid": r["cid"], "slug": r["slug"], "event": r["event"], "fam": f, "start_mkt": st,
                  "token0": r["tokens"][0], "token1": r["tokens"][1], "outcome0": r["outcomes"][0],
                  "result0": float(op[0]) if len(op) == 2 else None, "result1": float(op[1]) if len(op) == 2 else None,
                  "fee_rate": float(r["feeRate"]) if r.get("feeRate") is not None else 0.05,
                  "fee_from_listing": r.get("feeRate") is not None, "vol": r.get("vol"), "uma": r.get("uma"),
                  "closed": r.get("closedTime"), "in_sample_market": r["cid"] in samp})
G = pd.DataFrame(M)
es = G.groupby("event").start_mkt.agg(["min", "max"])
print("events with differing market start times:", int((es["min"] != es["max"]).sum()), "of", len(es))
G["start"] = G.event.map(es["min"])
ins = set(G[G.in_sample_market].event)
G["in_sample"] = G.event.isin(ins)
LO, HI = pd.Timestamp("2026-08-18", tz="UTC"), pd.Timestamp("2026-11-30", tz="UTC")
G["window"] = (G.start >= LO) & (G.start < HI)
G["oos"] = G.window & ~G.in_sample
# candidate hours
ev = G[G.oos].drop_duplicates("event")[["event", "start"]]
cnt = collections.Counter()
for st in ev.start:
    h = st.floor("h") - pd.Timedelta(hours=0)
    a = (st).floor("h"); b = (st + pd.Timedelta(minutes=135))
    h = a
    while h <= b:  # hour [h, h+1h) overlaps [st, st+135min]
        if h + pd.Timedelta(hours=1) > st:
            cnt[h.strftime("%Y-%m-%dT%H")] += 1
        h += pd.Timedelta(hours=1)
cand = sorted(h for h, n in cnt.items() if n >= 5)
order = sorted(cand, key=lambda t: hashlib.sha1(t.encode()).hexdigest())
os.makedirs(D, exist_ok=True); os.makedirs(sout, exist_ok=True)
G.to_parquet(f"{D}/markets_base.parquet", index=False)
json.dump({"candidates": cand, "order": order, "oos_matches_per_hour": {h: cnt[h] for h in cand}}, open(f"{D}/planned_hours.json", "w"))
def nm(x): return int(x.event.nunique()), int(len(x))
print("all family markets in listing", len(G), "events", G.event.nunique())
print("in-sample matches/markets", nm(G[G.in_sample]), " in-sample inside date window", nm(G[G.in_sample & G.window]))
print("out-of-sample matches/markets", nm(G[G.oos]), "outside window (not used)", nm(G[~G.window & ~G.in_sample]))
print("first/last oos start", G[G.oos].start.min(), G[G.oos].start.max())
print("by fam oos", G[G.oos].groupby("fam").agg(m=("cid", "size"), e=("event", "nunique")).to_dict())
print("results 0/1:", G.result0.isin([0.0, 1.0]).sum(), "of", len(G), " fee rates", G.fee_rate.value_counts().to_dict())
print("candidate hours", len(cand), cand[0], cand[-1], "order head", order[:6])
print("oos matches per candidate hour: median", pd.Series([cnt[h] for h in cand]).median(), "max", max(cnt[h] for h in cand))
G.drop(columns=["start_mkt"]).assign(start=G.start.dt.strftime("%Y-%m-%d %H:%M")).to_csv(f"{sout}/out/markets.csv", index=False) if os.path.isdir(f"{sout}/out") else None
