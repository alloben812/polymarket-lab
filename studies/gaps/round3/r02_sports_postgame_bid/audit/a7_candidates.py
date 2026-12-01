"""Own recomputation of the Part F candidate hours from the universe file and the sha1 order; compare with the executor's list and the 40 fetched hours."""
import json, hashlib, os, pandas as pd
D = "/home/user/polymarket-lab/data/r02_sports_postgame_bid/"
G = {"soccer-intl-ml": 105, "nba-ml": 130, "nfl-ml": 180, "cfb-ml": 180, "tennis-ml": 60, "esports-dota2-ml": 60, "esports-cs2-ml": 60}
U = pd.read_parquet(D + "universe_all.parquet")
print(U.groupby(["fam", "smt"]).size().to_string())
F = U[(U.smt == "moneyline") & U.fam.isin(G)].dropna(subset=["S"])
sg = F.S + pd.to_timedelta(F.fam.map(G), unit="m")
sg = sg[(sg >= pd.Timestamp("2026-08-18", tz="UTC")) & (sg < pd.Timestamp("2026-12-01", tz="UTC"))]
mine = sorted({t.strftime("%Y-%m-%dT%H") for t in sg})
ex = sorted(json.load(open(D + "candidate_hours_F.json")))
print("mine", len(mine), "executor", len(ex), "same", mine == ex)
order = sorted(mine, key=lambda t: hashlib.sha1(t.encode()).hexdigest())[:40]
got = sorted(f[:13] for f in os.listdir(D + "exF"))
print("first 40 == fetched", sorted(order) == got, set(order) ^ set(got))
