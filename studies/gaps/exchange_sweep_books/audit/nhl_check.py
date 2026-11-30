"""NHL moneyline lead from the approximate event-follower: robustness (own code, author tables as data).
usage: python3 -I nhl_check.py <author_hours_dir> <meta_markets_parquet>"""
import sys, glob
import numpy as np, pandas as pd
hd, mp = sys.argv[1:3]
M = pd.read_parquet(mp, columns=["cid", "family", "event_key", "slug"]).drop_duplicates("cid").set_index("cid")
L = []
for f in sorted(glob.glob(f"{hd}/2026-11-2*.sports.ev.parquet")):
    d = pd.read_parquet(f, columns=["cid", "t0", "m0", "sgn", "dmove", "ref", "ref_src"]); d["tag"] = f.split("/")[-1][:13]; L.append(d)
ev = pd.concat(L); ev = ev[ev.ref.notna()].copy()
ev["family"] = ev.cid.map(M.family); ev = ev[ev.family == "sports_nhl_moneyline"].copy()
ev["ek"] = ev.cid.map(M.event_key); ev["day"] = ev.tag.str[:10]
mid = ev.m0 + ev.dmove; up = ev.sgn > 0
val = np.where(up, ev.ref, 1 - ev.ref)
for slip in (0.01, 0.02, 0.03):
    cost = np.clip(np.where(up, mid + slip, 1 - mid + slip), 0.01, 0.99)
    ev[f"p{slip}"] = (50 / cost) * (val - cost - 0.05 * cost * (1 - cost))
sc = 604800 / (240 * 2960)
print("events", len(ev), "games", ev.ek.nunique(), "ref from resolution", int((ev.ref_src == "res").sum()))
for slip in (0.01, 0.02, 0.03):
    c = f"p{slip}"; g = ev.groupby("ek")[c].sum().sort_values()
    print(f"slip {slip}: per week {ev[c].sum()*sc:.0f}; without top game {(ev[c].sum()-g.iloc[-1])*sc:.0f}; without top 3 games {(ev[c].sum()-g.iloc[-3:].sum())*sc:.0f}; games positive {int((g>0).sum())}/{len(g)}")
print(ev.groupby("day")["p0.01"].sum().round(0).to_dict())
# by direction and by entry price band
ev["band"] = pd.cut(np.where(up, mid, 1 - mid), [0, 0.3, 0.5, 0.7, 1.0])
print(ev.groupby(["band"], observed=True)["p0.01"].agg(["count", "sum"]).round(0))
# blind control: same events, opposite side (fade)
cost = np.clip(np.where(up, 1 - mid + 0.01, mid + 0.01), 0.01, 0.99)
fade = (50 / cost) * ((1 - val) - cost - 0.05 * cost * (1 - cost))
print("fade per week", round(fade.sum() * sc))
# calibration: approximate vs exact (auditor's book replay) on the hours the auditor replayed
for tg in ("2026-11-26T02", "2026-11-27T20", "2026-11-27T22"):
    print(tg, "approx slip0.01", round(float(ev[ev.tag == tg]["p0.01"].sum()), 1), "slip0.03", round(float(ev[ev.tag == tg]["p0.03"].sum()), 1), "n", int((ev.tag == tg).sum()))
