"""Universe of match-winner markets from the lab gamma listing, and the Part F candidate-hour list (sha1 order).
Writes data/r02_sports_postgame_bid/universe.parquet and out/candidate_hours_F.csv. Reads no book or tape row."""
import sys, json, gzip, glob, hashlib, collections
import pandas as pd
sys.path.insert(0, "../../exchange_sweep_tapes")
from families import raw_family
D = "../../../../data/r02_sports_postgame_bid/"
rows = []
for fn in sorted(glob.glob("../../../../data/gaps_calibration_map/listing/*.jsonl.gz")):
    for line in gzip.open(fn, "rt"):
        r = json.loads(line)
        if not r.get("gameStartTime"):
            continue
        fam = raw_family(r)
        slug = r.get("slug") or ""
        smt = r.get("sportsMarketType")
        nfl = slug.startswith("nfl-") and smt == "moneyline"
        if fam in ("soccer-top-ml", "soccer-other-ml", "soccer-intl-ml", "nba-ml", "cfb-ml", "tennis-ml", "esports-dota2-ml", "esports-cs2-ml") or nfl:
            rows.append(dict(cid=r["cid"], slug=slug, event=r.get("event"), fam="nfl-ml" if nfl else fam, smt=smt, S=r["gameStartTime"], closed=r.get("closedTime"),
                             op=json.dumps(r.get("op")), outcomes=json.dumps(r.get("outcomes")), tok0=r["tokens"][0], tok1=r["tokens"][1], fee=r.get("feeRate"), vol=r.get("vol")))
U = pd.DataFrame(rows).drop_duplicates("cid")
U["S"] = pd.to_datetime(U["S"], utc=True, format="mixed"); U["closed"] = pd.to_datetime(U["closed"], utc=True, format="mixed")
U.to_parquet(D + "universe_all.parquet")
print(len(U)); print(U.groupby(["fam", "smt"]).size())
