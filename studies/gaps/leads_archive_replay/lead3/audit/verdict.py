"""Re-aggregate a tickets table and apply the protocol's lead-3 decision rule (own code).
usage: python3 -I verdict.py <repo> <tickets.csv> [audit_out_dir hours.txt]"""
import sys, pandas as pd, numpy as np
sys.path.insert(0, sys.argv[1]); from pmlab.stats import ratio_cluster
T = pd.read_csv(sys.argv[2]); F = T[(T.status == "filled") & T.won.notna()].sort_values(["t_d", "cid"]).reset_index(drop=True)
day0 = pd.Timestamp("2026-08-18", tz="UTC")
F["cal"] = (pd.to_datetime(F.t_d, unit="ms", utc=True).dt.normalize() - day0).dt.days + 1
loss = 0; stop = None; ad = set()
for i, r in F.iterrows():
    ad.add((r.asset, r.asset_day)); loss += r.result < 0
    if loss >= 4: stop = i; break
    if i + 1 >= 270 and len(ad) >= 120 and r.cal >= 42: stop = i; break
S = F.iloc[:stop + 1]
def est(df):
    g = df.groupby(["asset", "asset_day"]).agg(num=("result", "sum"), den=("result", "size"))
    return ratio_cluster(g.num.values, g.den.values)
print("verdict sample: n", len(S), "asset-days", S.groupby(["asset", "asset_day"]).ngroups, "cal days", S.cal.max(),
      "losing", int((S.result < 0).sum()), "total", round(S.result.sum(), 2), "ratio_cluster", est(S))
print("stop row:", S.iloc[-1][["t_d", "slug", "result"]].to_dict(), pd.to_datetime(S.iloc[-1].t_d, unit="ms"))
print("whole: n", len(F), "asset-days", F.groupby(["asset", "asset_day"]).ngroups, "losing", int((F.result < 0).sum()),
      "total", round(F.result.sum(), 2), est(F))
# recompute cost/fee/result from shares and price levels where single level
chk = F[abs(F.avg_price - F.limit) < 1e-9]
fee = 0.01 * chk.avg_price * (1 - chk.avg_price) * chk.shares
res = chk.shares * chk.won - chk.shares * chk.avg_price - fee
print("single-level tickets", len(chk), "fee max abs diff", float(abs(fee - chk.fee).max()), "result max abs diff", float(abs(res - chk.result).max()))
print("violations: ask out of range", int(((F.ask < 0.95) | (F.ask >= 0.98)).sum()), "size<10USD", int((F.ask * F.ask_size < 10 - 1e-9).sum()),
      "wide", int((F.bid.round(4) < (F.ask - 0.03).round(4)).sum()), "avg>limit", int((F.avg_price > F.limit + 1e-9).sum()),
      "dup markets", int(F.cid.duplicated().sum()), "t_d>=close", int((F.t_d >= F.close_ms).sum()))
# without the worst asset-day / first two days
for lab, sub in [("from 2026-08-20 (drop first 2 days)", F[F.cal >= 3])]:
    l = 0; k = None
    for j, (_, r) in enumerate(sub.iterrows()):
        l += r.result < 0
        if l >= 4: k = j; break
    print(lab, "4th loss at ticket", k + 1 if k is not None else None, pd.to_datetime(sub.iloc[k].t_d, unit="ms") if k is not None else "")
if len(sys.argv) > 4:
    tags = [l.split()[0] for l in open(sys.argv[4])]
    B = pd.concat([pd.read_csv(f"{sys.argv[3]}/{t}.csv") for t in tags]); B = B[(B.status == "filled")].sort_values("t")
    B = B[B.t <= 1787152535000 + 0]
    print("audit replay, tickets up to 2026-08-19 15:15:35:", len(B), "losing", int((B.result < 0).sum()), "total", round(B.result.sum(), 2))
