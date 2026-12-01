"""R4-05 check of the book walks: a second implementation (numpy cumulative sums instead of the loops of s5_entries.py) re-prices a hash-chosen sample of rule F entries
(entry fill, fee, and the sale into bids where the exit came from bids) from the stored snapshots and compares with entries_all.parquet."""
import os as _os
_REPO = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), *([".."] * 5)))
import hashlib, json, os
import numpy as np, pandas as pd, pyarrow as pa, pyarrow.parquet as pq, pyarrow.compute as pc
D = (_REPO + "/data/round4_r05_birth_favourite")
E = pd.read_parquet(f"{D}/entries_all.parquet")
F = E[(E.variant == "F") & (E.status == "ok")].copy()
F["h"] = [hashlib.sha256(("r405walk" + c).encode()).hexdigest() for c in F["cid"]]
S = F.sort_values("h").head(120)
TR = pd.read_parquet(f"{D}/triggers.parquet").set_index(["cid", "kind"])
hours = sorted(f[:13] for f in os.listdir(f"{D}/hours_final") if f.endswith(".snap.parquet"))
SN = pa.concat_tables([pq.read_table(f"{D}/hours_final/{h}.snap.parquet") for h in hours], promote_options="permissive")
SN = SN.filter(pc.and_(pc.is_in(SN["cid"], value_set=pa.array(S["cid"].unique())), pc.equal(SN["delay_ms"], 60000))).to_pandas().set_index(["cid", "kind", "phase"])
bad = 0; n = 0; maxd = 0.0
for r in S.itertuples():
    t = TR.loc[(r.cid, "F")]; flip = t["asset"] != t["canon"]
    e = SN.loc[(r.cid, "F", 0)]
    if not flip: p, s = np.array(e["ask_p"]), np.array(e["ask_s"])
    else: p, s = 1 - np.array(e["bid_p"]), np.array(e["bid_s"])
    o = np.argsort(p, kind="stable"); p, s = p[o], s[o]
    m = (p <= 0.90 + 1e-9) & (s > 0)
    p, s = p[m], s[m]
    cum_prev = np.concatenate([[0.0], np.cumsum(p * s)[:-1]]) if len(p) else np.array([])
    take = np.clip(np.minimum(s, (20.0 - cum_prev) / p), 0, None) if len(p) else np.array([])
    sh = take.sum(); nt = (take * p).sum(); fee = (take * r.rate * p * (1 - p)).sum()
    d = max(abs(sh - r.shares), abs(nt - r.notional), abs(fee - r.fee_entry))
    if r.exit_source in ("bids", "bids_partial", "no_bids"):
        x = SN.loc[(r.cid, "F", 1)]
        if not flip: bp, bsz = np.array(x["bid_p"]), np.array(x["bid_s"])
        else: bp, bsz = 1 - np.array(x["ask_p"]), np.array(x["ask_s"])
        o = np.argsort(-bp, kind="stable"); bp, bsz = bp[o], bsz[o]
        cp = np.concatenate([[0.0], np.cumsum(bsz)[:-1]]) if len(bp) else np.array([])
        sold = np.clip(np.minimum(bsz, r.shares - cp), 0, None) if len(bp) else np.array([])
        pr = (sold * bp).sum(); fx = (sold * r.rate * bp * (1 - bp)).sum(); rem = r.shares - sold.sum()
        d = max(d, abs(pr - r.proceeds), abs(fx - r.fee_exit), abs(rem - r.remainder))
        nx = locals().get("nx", 0) + 1
    n += 1; maxd = max(maxd, d); bad += d > 1e-6
print(json.dumps({"entries_rechecked": n, "exits_into_bids_rechecked": locals().get("nx", 0), "entry_walk_mismatches_over_1e-6": int(bad), "max_abs_diff": maxd}))
