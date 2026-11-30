"""Re-aggregate the headline totals from the author's per-hour tables with the auditor's own code.
usage: python3 -I totals.py <author_hours_dir> <meta_markets_parquet>
"""
import sys, glob
import numpy as np, pandas as pd

hd, mp = sys.argv[1:3]
M = pd.read_parquet(mp, columns=["cid", "family", "L", "listing_rate"]).drop_duplicates("cid").set_index("cid")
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


SC = 604800 / (240 * 2960)
E = []; T = []
for f in sorted(glob.glob(f"{hd}/2026-11-2*.ev.parquet")):
    tag = f.split("/")[-1][:13]
    cols = ["cid", "conf", "pg_0", "pf_0", "pg_5", "pf_5", "pg_60", "pf_60", "ubg50_5_L0", "ubf50_5_L0", "ubg50_5_L1", "ubf50_5_L1",
            "ubg50_5_L0.25", "ubf50_5_L0.25", "xubg50_5_L0", "xubf50_5_L0", "xubg50_5_L1", "xubf50_5_L1", "xubg50_5_L0.25", "xubf50_5_L0.25"]
    d = pd.read_parquet(f)
    d = d[[c for c in cols if c in d.columns]].copy(); d["tag"] = tag; E.append(d)
for f in sorted(glob.glob(f"{hd}/2026-11-2*.rt.parquet")):
    d = pd.read_parquet(f); d["tag"] = f.split("/")[-1][:13]; T.append(d)
ev = pd.concat(E, ignore_index=True); rt = pd.concat(T, ignore_index=True)
for df in (ev, rt):
    df["family"] = df.cid.map(M["family"]).fillna("unmapped"); df["L"] = df.cid.map(M["L"]).fillna(0.0)
    df["rate"] = [rate(a, b) for a, b in zip(df.family, df.tag)]
print("events", len(ev), "confirmed", int((ev.conf == True).sum()), "reverted", int((ev.conf == False).sum()), "noref", int(ev.conf.isna().sum()))
c = ev[ev.conf == True]
for d in ("0", "5", "60"):
    print(f"stale@{d} per week", round(float((c[f"pg_{d}"] - c.rate * c[f"pf_{d}"]).sum() * SC)))


def pick(df, pre, S, d):
    g = df.get(f"{pre}g{S}_{d}_L0", pd.Series(0.0, index=df.index)).copy(); ff = df.get(f"{pre}f{S}_{d}_L0", pd.Series(0.0, index=df.index)).copy()
    for Lx in ("1", "0.25"):
        cg = f"{pre}g{S}_{d}_L{Lx}"
        if cg in df:
            m = (df.L == float(Lx)) & df[cg].notna()
            g[m] = df.loc[m, cg]; ff[m] = df.loc[m, f"{pre}f{S}_{d}_L{Lx}"]
    return (g - df.rate * ff).fillna(0.0)


print("UB50@5 per week", round(float(pick(c, "ub", 50, 5).sum() * SC)))
print("ref60 UB50@5 per week", round(float(pick(ev, "xub", 50, 5).sum() * SC)))
up = rt.sgn > 0
val = np.where(up, rt["mark"], 1 - rt["mark"])
# P&L 50 USD at 5 s with the market's taker delay


def colL(prefix):
    b = rt[f"{prefix}50_5_L0"].copy()
    for Lx in ("1", "0.25"):
        cc = f"{prefix}50_5_L{Lx}"
        if cc in rt:
            m = (rt.L == float(Lx)) & rt[cc].notna(); b[m] = rt.loc[m, cc]
    return b


pnl = colL("sh") * val - colL("cost") - rt.rate * colL("ff")
print("triggers", len(rt), "marked", int(rt["mark"].notna().sum()), "RT 50@5 per week", round(float(np.nansum(pnl) * SC)))
rt["pnl"] = pnl
g = rt.groupby("family").pnl.agg(["count", "sum"]); g["per_week"] = g["sum"] * SC
print(g.sort_values("per_week", ascending=False).head(8).round(1).to_string())
