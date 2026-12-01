"""Part F candidate-hour list written BEFORE any row is read (protocol: Data). Hour = UTC hour containing S + G of at least one Part F market
(match-winner markets, sportsMarketType == moneyline, families other than soccer-top-ml and soccer-other-ml), 2026-08-18 .. 2026-11-30.
Order = sha1 hex of the tag YYYY-MM-DDTHH ascending."""
import hashlib, collections, json
import pandas as pd
D = "../../../../data/r02_sports_postgame_bid/"
U = pd.read_parquet(D + "universe_all.parquet")
U = U[U.smt == "moneyline"]
G = {"soccer-intl-ml": 105, "nba-ml": 130, "nfl-ml": 180, "cfb-ml": 180, "tennis-ml": 60, "esports-dota2-ml": 60, "esports-cs2-ml": 60}
F = U[U.fam.isin(G)].copy()
F["SG"] = F.S + pd.to_timedelta(F.fam.map(G), unit="m")
F = F[(F.SG >= "2026-08-18") & (F.SG < "2026-12-01")]
F["hour"] = F.SG.dt.strftime("%Y-%m-%dT%H")
cnt = F.groupby("hour").agg(markets=("cid", "size"), fams=("fam", lambda s: ",".join(f"{k}:{v}" for k, v in sorted(collections.Counter(s).items()))))
cnt["sha1"] = [hashlib.sha1(h.encode()).hexdigest() for h in cnt.index]
cnt = cnt.sort_values("sha1")
cnt.insert(0, "rank", range(1, len(cnt) + 1))
cnt.to_csv("out/candidate_hours_F.csv")
json.dump(list(cnt.index), open(D + "candidate_hours_F.json", "w"))
print(len(cnt), len(F)); print(cnt.head(45).to_string())
