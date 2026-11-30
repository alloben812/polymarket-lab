"""Market table of RND1-04 from the lab gamma listing (no book is read here).
usage: python3 -I build_markets.py <repo_root> <data_dir>
Classification rule (written in NOTES_IMPL.md before any book is read): raw_family startswith 'soccer-' and sportsMarketType in
  totals -> total (side outcome 'Over'), both_teams_to_score -> btts (side 'Yes'), soccer_team_totals -> team_total (side 'Over').
Everything else of a soccer event is listed as not classified (by sportsMarketType)."""
import sys, gzip, json, glob, collections
import pandas as pd
root, D = sys.argv[1:3]
sys.path.insert(0, f"{root}/studies/gaps/exchange_sweep_tapes")
from families import raw_family
rows = {}
for p in sorted(glob.glob(f"{root}/data/gaps_calibration_map/listing/*.jsonl.gz")):
    for l in gzip.open(p, "rt"):
        r = json.loads(l); rows[r["cid"]] = r
TYPE = {"totals": ("total", "Over"), "both_teams_to_score": ("btts", "Yes"), "soccer_team_totals": ("team_total", "Over")}
M = []; unc = collections.Counter(); bad = []
for r in rows.values():
    f = raw_family(r)
    if not f.startswith("soccer-"):
        continue
    smt = r.get("sportsMarketType")
    gs = r.get("gameStartTime") or r.get("eventStartTime")
    ev = r.get("event")
    if smt not in TYPE:
        unc[str(smt)] += 1
        continue
    lt, side = TYPE[smt]
    if r["outcomes"][0] != side or len(r["tokens"]) != 2 or not gs or not ev:
        bad.append((r["slug"], smt, r["outcomes"], gs)); continue
    st = pd.Timestamp(gs); st = st.tz_convert("UTC") if st.tzinfo else st.tz_localize("UTC")
    op = r.get("op") or []
    res0 = float(op[0]) if len(op) == 2 and op[0] in ("0", "1", "0.0", "1.0") and op[1] in ("0", "1", "0.0", "1.0") and float(op[0]) + float(op[1]) == 1 else None
    M.append({"cid": r["cid"], "slug": r["slug"], "event": ev, "fam": f, "ltype": lt, "start_mkt": st, "token0": r["tokens"][0],
              "token1": r["tokens"][1], "result0": res0, "fee_rate": float(r["feeRate"]) if r.get("feeRate") is not None else 0.05,
              "fee_from_listing": r.get("feeRate") is not None, "closed": r.get("closedTime"), "vol": r.get("vol"), "uma": r.get("uma")})
G = pd.DataFrame(M)
G["start"] = G.event.map(G.groupby("event").start_mkt.min())
G.to_parquet(f"{D}/markets_r04.parquet", index=False)
print("classified", len(G), "events", G.event.nunique(), G.ltype.value_counts().to_dict())
print("result not 0/1:", int(G.result0.isna().sum()), " fee from listing:", int(G.fee_from_listing.sum()))
print("not classified (soccer sportsMarketType):", dict(unc.most_common()))
print("classified-type but malformed (left out):", len(bad), bad[:5])
print("events with differing market start:", int((G.groupby("event").start_mkt.nunique() > 1).sum()))
json.dump({"classified": len(G), "events": int(G.event.nunique()), "by_type": G.ltype.value_counts().to_dict(), "unclassified": dict(unc), "malformed": len(bad), "no_result": int(G.result0.isna().sum())}, open(f"{D}/markets_r04.summary.json", "w"))
