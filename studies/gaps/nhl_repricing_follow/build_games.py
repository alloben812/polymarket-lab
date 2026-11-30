"""Build the out-of-sample NHL match-winner game list and the planned hours.
usage: python3 -I build_games.py <gamma_events_json> <listing_dir> <espn_dir> <out_dir> <study_out_dir>
Writes <out_dir>/games.parquet, <out_dir>/meta_nhl.parquet (cid, slug, smt for every NHL market seen in gamma, used by
the family rule), <out_dir>/planned_hours.json and a small copy <study_out_dir>/games.csv.
"""
import sys, json, glob, gzip, re, hashlib, os
import pandas as pd

ev_path, listing_dir, espn_dir, out_dir, sout = sys.argv[1:6]
E = json.load(open(ev_path))
FIRST_ARCHIVE = pd.Timestamp("2026-08-18", tz="UTC")
LAST_DAY = pd.Timestamp("2026-11-20", tz="UTC")  # games with scheduled start date (UTC) <= 2026-11-19


def fam_of(slug, smt):  # identical to audit/recompute.py for nhl
    s = slug if isinstance(slug, str) else ""
    if s.startswith("nhl-"):
        if smt == "moneyline" or ((smt is None) and not re.search(r"spread|total|handicap|o-u|pt5", s)):
            return "nhl_ml"
    return None


meta = []
games = []
for e in E:
    for m in e.get("markets", []):
        smt = m.get("sportsMarketType")
        meta.append({"cid": m.get("conditionId"), "slug": m.get("slug"), "smt": smt})
        if fam_of(m.get("slug"), smt) != "nhl_ml":
            continue
        gst = m.get("gameStartTime") or e.get("startTime")
        if not gst:
            continue
        st = pd.Timestamp(gst)
        st = st.tz_convert("UTC") if st.tzinfo else st.tz_localize("UTC")
        toks = json.loads(m["clobTokenIds"]) if isinstance(m.get("clobTokenIds"), str) else m.get("clobTokenIds")
        outs = json.loads(m["outcomes"]) if isinstance(m.get("outcomes"), str) else m.get("outcomes")
        op = json.loads(m["outcomePrices"]) if isinstance(m.get("outcomePrices"), str) else m.get("outcomePrices")
        fs = m.get("feeSchedule") or {}
        games.append({"game_key": e["slug"], "market_slug": m.get("slug"), "start": st, "cid": m.get("conditionId"),
                      "token0": toks[0], "token1": toks[1], "outcome0": outs[0], "outcome1": outs[1],
                      "result0": float(op[0]) if op else None, "result1": float(op[1]) if op else None,
                      "fee_rate": float(fs.get("rate")) if fs.get("rate") is not None else 0.05,
                      "fee_from_gamma": fs.get("rate") is not None,
                      "taker_delay": float(m["secondsDelay"]) if m.get("secondsDelay") is not None else 1.0,
                      "delay_from_gamma": m.get("secondsDelay") is not None,
                      "uma": m.get("umaResolutionStatus"), "closed_time": m.get("closedTime"), "title": e.get("title")})
G = pd.DataFrame(games).drop_duplicates("cid")
GALL = G.copy()
G = G[(G.start >= FIRST_ARCHIVE) & (G.start < LAST_DAY)].sort_values("start").reset_index(drop=True)

# pre-season flag: ESPN scoreboard season type (1 = preseason); the slug date is the local (ET) game date
pre_dates = set()
reg_dates = set()
for f in glob.glob(f"{espn_dir}/*.json"):
    j = json.load(open(f))
    for ev in j.get("events", []):
        d = os.path.basename(f)[:8]
        (pre_dates if ev["season"]["type"] == 1 else reg_dates).add(f"{d[:4]}-{d[4:6]}-{d[6:]}")
first_reg = min(reg_dates)
G["slug_date"] = G.game_key.str[-10:]
G["preseason"] = G.slug_date < first_reg

# cross-check against the lab's cached gamma listing
lst = {}
for f in glob.glob(f"{listing_dir}/*.jsonl.gz"):
    for l in gzip.open(f):
        r = json.loads(l)
        if str(r.get("slug", "")).startswith("nhl-") and r.get("sportsMarketType") == "moneyline":
            lst[r["cid"]] = r
G["in_listing"] = G.cid.isin(set(lst))
lst_oos = {c for c, r in lst.items() if pd.Timestamp(r["gameStartTime"]).tz_convert("UTC") < LAST_DAY}
missing_from_gamma = sorted(lst_oos - set(G.cid))

# planned hours: hour files overlapping [start - 1 h, start + 4 h)
hours = set()
G["hours"] = None
hl = []
for st in G.start:
    a = (st - pd.Timedelta(hours=1)).floor("h"); b = st + pd.Timedelta(hours=4)
    hs = []
    h = a
    while h < b:
        hs.append(h.strftime("%Y-%m-%dT%H")); h += pd.Timedelta(hours=1)
    hl.append(hs); hours.update(hs)
G["hours"] = [",".join(x) for x in hl]
H = sorted(hours)
blocks = []
cur = [H[0]]
for x in H[1:]:
    if pd.Timestamp(x.replace("T", " ") + ":00", tz="UTC") - pd.Timestamp(cur[-1].replace("T", " ") + ":00", tz="UTC") == pd.Timedelta(hours=1):
        cur.append(x)
    else:
        blocks.append(cur); cur = [x]
blocks.append(cur)
order = sorted(blocks, key=lambda b: hashlib.sha1(b[0].encode()).hexdigest())
os.makedirs(out_dir, exist_ok=True)
G.to_parquet(f"{out_dir}/games.parquet", index=False)
GALL.to_parquet(f"{out_dir}/allgames.parquet", index=False)
pd.DataFrame(meta).dropna(subset=["cid"]).drop_duplicates("cid").to_parquet(f"{out_dir}/meta_nhl.parquet", index=False)
json.dump({"hours": H, "blocks_in_processing_order": order, "first_regular_season_date": first_reg,
           "listing_oos_cids_missing_from_gamma": missing_from_gamma}, open(f"{out_dir}/planned_hours.json", "w"), indent=0)
os.makedirs(sout, exist_ok=True)
G.drop(columns=["hours"]).assign(start=G.start.dt.strftime("%Y-%m-%d %H:%M")).to_csv(f"{sout}/games.csv", index=False)
print("games", len(G), "preseason", int(G.preseason.sum()), "first", G.start.min(), "last", G.start.max())
print("in listing", int(G.in_listing.sum()), "listing OOS cids missing from gamma", len(missing_from_gamma))
print("fee from gamma", int(G.fee_from_gamma.sum()), G.fee_rate.value_counts().to_dict(), "delay", G.taker_delay.value_counts().to_dict())
print("results", G.result0.value_counts(dropna=False).to_dict())
print("planned hours", len(H), "blocks", len(blocks), "first regular", first_reg)
