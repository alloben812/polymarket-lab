"""Estimate what the stale / upper-bound tables would show without the schema bug (pa.Table.from_pylist infers the
columns from the FIRST row, so in every hour file whose first event was reverted or had no reference, the stale,
upper-bound and ref60 columns of ALL events were dropped and later counted as zero).
Estimate: per family and part, sum over confirmed events in files that kept the columns, scaled by
(confirmed events in the family-part) / (confirmed events in files that kept the columns). Missingness is set by the
first row of each file, i.e. unrelated to the size of an event's stale stock. Own code; reads author tables as data.
usage: python3 -I fix_estimate.py <author_hours_dir> <meta_markets_parquet> <families_json> <out_json>
"""
import sys, glob, json
import numpy as np, pandas as pd, pyarrow.parquet as pq

hd, mp, fj, outp = sys.argv[1:5]
M = pd.read_parquet(mp, columns=["cid", "family", "L"]).drop_duplicates("cid").set_index("cid")
FEE_CHANGE = pd.Timestamp("2026-11-20T23:59Z")


def rate(f, tag):
    old = pd.Timestamp(tag[:10] + " " + tag[11:13] + ":00", tz="UTC") < FEE_CHANGE
    if f in ("crypto_updown_5m_btc", "crypto_updown_15m_btc"):
        return 0.07 if old else 0.05
    if f.startswith(("crypto", "commodity")):
        return 0.01
    if f.startswith("weather"):
        return 0.05 if old else 0.01
    if f.startswith("economy") or f == "mentions":
        return 0.04 if old else 0.01
    if f.startswith(("elections", "finance")) or f in ("tech", "ai"):
        return 0.04 if old else 0.05
    if f.startswith(("culture", "politics")):
        return 0.01
    if f.startswith("geopolitics"):
        return 0.0
    return 0.05


E = []
for f in sorted(glob.glob(f"{hd}/2026-11-2*.ev.parquet")):
    names = pq.read_schema(f).names
    d = pd.read_parquet(f)
    d["tag"] = f.split("/")[-1][:13]
    d["has_ub"] = "pg_5" in names
    d["has_x"] = "xubg50_5_L0" in names
    E.append(d)
ev = pd.concat(E, ignore_index=True)
ev["family"] = ev.cid.map(M["family"]).fillna("unmapped"); ev["L"] = ev.cid.map(M["L"]).fillna(0.0)
ev["rate"] = [rate(a, b) for a, b in zip(ev.family, ev.tag)]
ev["part"] = np.where(ev.tag < "2026-11-25", "early", "late")


def pick(df, pre, d):
    g = df.get(f"{pre}g50_{d}_L0", pd.Series(np.nan, index=df.index)).copy()
    ff = df.get(f"{pre}f50_{d}_L0", pd.Series(np.nan, index=df.index)).copy()
    for Lx in ("1", "0.25"):
        cg = f"{pre}g50_{d}_L{Lx}"
        if cg in df:
            m = (df.L == float(Lx)) & df[cg].notna()
            g[m] = df.loc[m, cg]; ff[m] = df.loc[m, f"{pre}f50_{d}_L{Lx}"]
    return (g - df.rate * ff).fillna(0.0)


ev["UB"] = pick(ev, "ub", 5)
ev["XUB"] = pick(ev, "xub", 5)
for d in ("0", "5", "60"):
    ev[f"S{d}"] = (ev[f"pg_{d}"] - ev.rate * ev[f"pf_{d}"]).fillna(0.0)
SCp = 604800 / (120 * 2960)
fam_json = {x["family"]: x for x in json.load(open(fj))}
rows = []
for (fam, part), g in ev.groupby(["family", "part"]):
    c = g[g.conf == True]
    good = c[c.has_ub]
    k = len(c) / len(good) if len(good) else np.nan
    gx = g[g.has_x]
    kx = len(g) / len(gx) if len(gx) else np.nan
    rows.append({"family": fam, "part": part, "confirmed": len(c), "conf_with_cols": len(good),
                 "ub50_5_author": round(float(c.UB.sum() * SCp), 1), "ub50_5_est": round(float(good.UB.sum() * k * SCp), 1) if len(good) else None,
                 "ref60_ub50_5_author": round(float(g.XUB.sum() * SCp), 1),
                 "ref60_ub50_5_est": round(float(gx.XUB.sum() * kx * SCp), 1) if len(gx) else None,
                 "S0_est": float(good.S0.sum() * k * SCp) if len(good) else 0.0, "S5_est": float(good.S5.sum() * k * SCp) if len(good) else 0.0,
                 "S60_est": float(good.S60.sum() * k * SCp) if len(good) else 0.0})
R = pd.DataFrame(rows)
P = R.pivot(index="family", columns="part", values=["ub50_5_author", "ub50_5_est", "ref60_ub50_5_est", "confirmed", "conf_with_cols"])
P.columns = [f"{a}_{b}" for a, b in P.columns]
P = P.fillna(0)


def slow(row, col):
    f = fam_json.get(row.name, {})
    pe = f.get("parts", {}).get("early", {}); pl = f.get("parts", {}).get("late", {})
    ok_cl = pe.get("clusters", 0) >= 10 and pl.get("clusters", 0) >= 10 and (pl.get("ub50_5s_top_cluster_share") or 1) <= 0.5
    return bool(row[f"{col}_early"] >= 20 and row[f"{col}_late"] >= 20 and ok_cl)


P["slow_author_cols"] = P.apply(lambda r: slow(r, "ub50_5_author"), axis=1)
P["slow_est"] = P.apply(lambda r: slow(r, "ub50_5_est"), axis=1)
tot = {"ub50_5_author_per_week": round(float(R.ub50_5_author.sum() / 2)), "ub50_5_est_per_week": round(float(R.ub50_5_est.fillna(0).sum() / 2)),
       "ref60_author": round(float(R.ref60_ub50_5_author.sum() / 2)), "ref60_est": round(float(R.ref60_ub50_5_est.fillna(0).sum() / 2)),
       "stale0_est": round(float(R.S0_est.sum() / 2)), "stale5_est": round(float(R.S5_est.sum() / 2)), "stale60_est": round(float(R.S60_est.sum() / 2)),
       "slow_families_author_cols": int(P.slow_author_cols.sum()), "slow_families_est": int(P.slow_est.sum()),
       "newly_slow": sorted(P.index[P.slow_est & ~P.slow_author_cols].tolist()),
       "lost_slow": sorted(P.index[~P.slow_est & P.slow_author_cols].tolist())}
json.dump({"totals": tot, "families": P.round(1).reset_index().to_dict("records")}, open(outp, "w"), indent=1, default=float)
print(tot)
P["ub50_5_est_week"] = (P.ub50_5_est_early + P.ub50_5_est_late) / 2
print(P.sort_values("ub50_5_est_week", ascending=False)[["ub50_5_author_early", "ub50_5_author_late", "ub50_5_est_early", "ub50_5_est_late",
      "ref60_ub50_5_est_early", "ref60_ub50_5_est_late", "slow_author_cols", "slow_est"]].head(45).round(0).to_string())
