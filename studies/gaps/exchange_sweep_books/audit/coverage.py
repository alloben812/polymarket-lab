"""Coverage check: recorded trade notional (author's per-hour market tables, summed) vs the gamma listing's lifetime
volume, for markets that both opened and closed inside the sample window (so the whole life is recorded).
usage: python3 -I coverage.py <author_hours_dir> <listing_dir> <out_json>
"""
import sys, glob, gzip, json
import pandas as pd

hd, ld, outp = sys.argv[1:4]
L = []
for f in glob.glob(f"{hd}/2026-11-2*.mk.parquet"):
    L.append(pd.read_parquet(f, columns=["cid", "ntr", "usd"]))
mk = pd.concat(L).groupby("cid")[["ntr", "usd"]].sum()
rows = []
for f in sorted(glob.glob(f"{ld}/2026-11-2*.jsonl.gz")):
    for line in gzip.open(f, "rt"):
        r = json.loads(line)
        rows.append((r.get("cid"), r.get("slug"), r.get("startDate"), r.get("closedTime"), r.get("vol"), r.get("family")))
G = pd.DataFrame(rows, columns=["cid", "slug", "start", "closed", "vol", "lfam"])
G["start"] = pd.to_datetime(G.start, utc=True, errors="coerce", format="mixed")
G["closed"] = pd.to_datetime(G.closed, utc=True, errors="coerce", format="mixed")
G["vol"] = pd.to_numeric(G.vol, errors="coerce")
w = G[(G.start >= "2026-11-20T00:05Z") & (G.closed <= "2026-11-29T23:55Z") & (G.closed > G.start)].copy()
w["rec_usd"] = w.cid.map(mk["usd"]).fillna(0.0)
w["in_rec"] = w.cid.isin(mk.index)
out = {"markets_window": int(len(w)), "markets_in_recording": int(w.in_rec.sum()),
       "gamma_vol": float(w.vol.sum()), "recorded_usd": float(w.rec_usd.sum())}
fam = w.groupby("lfam").agg(n=("cid", "size"), in_rec=("in_rec", "sum"), vol=("vol", "sum"), rec=("rec_usd", "sum"))
fam["ratio"] = fam.rec / fam.vol
out["by_listing_family"] = fam.sort_values("vol", ascending=False).round(3).reset_index().to_dict("records")
json.dump(out, open(outp, "w"), indent=1, default=float)
print({k: v for k, v in out.items() if k != "by_listing_family"})
print(fam.sort_values("vol", ascending=False).head(25).round(3).to_string())
