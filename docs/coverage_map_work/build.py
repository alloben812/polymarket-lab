"""Coverage map: merge the 90-day universe with both exchange sweeps and their audits.
Usage: python3 -I docs/coverage_map_work/build.py <repo_root>
Reads only lab files (listing written 2026-11-27, study outputs 2026-11-30). Writes docs/coverage_map_work/out.json."""
import collections, glob, gzip, json, sys
from pathlib import Path

R = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(R / "studies/gaps/exchange_sweep_tapes"))
from families import raw_family, parent  # pure function of slug/tags (read, not downloaded code)

G = R / "studies/gaps"
LO, HI, SPLIT = "2026-09-01", "2026-11-29", "2026-10-16"
BW = ("2026-11-20", "2026-11-29")  # book sweep window


def closed_day(r):
    return (r.get("closedTime") or r.get("endDate") or "")[:10]


rows = {}
for p in sorted(glob.glob(str(R / "data/gaps_calibration_map/listing/*.jsonl.gz"))):
    for l in gzip.open(p, "rt"):
        r = json.loads(l)
        rows[r["cid"]] = r
uni = [r for r in rows.values() if LO <= closed_day(r) <= HI and r.get("cid")]
for r in uni:
    r["fam"] = raw_family(r)
for _ in range(4):
    cnt = collections.Counter(r["fam"] for r in uni)
    small = {f for f, n in cnt.items() if n < 200}
    if not small:
        break
    for r in uni:
        if r["fam"] in small:
            r["fam"] = parent(r["fam"]) if parent(r["fam"]) != r["fam"] else "other"

status = [json.loads(l) for l in open(R / "data/exchange_sweep_tapes/raw/cache_tapes/status.jsonl")]
tape_cids = {s["cid"] for s in status}

# coverage row = merged group; tape families -> group
TG = {
    "tennis-ml": "tennis match winner", "tennis-spread": "tennis lines/props/futures", "tennis-total": "tennis lines/props/futures",
    "tennis-prop": "tennis lines/props/futures", "tennis-futures": "tennis lines/props/futures",
    "soccer-top-ml": "soccer match result", "soccer-other-ml": "soccer match result", "soccer-intl-ml": "soccer match result",
    "soccer-top-total": "soccer totals", "soccer-other-total": "soccer totals", "soccer-intl-total": "soccer totals",
    "soccer-top-spread": "soccer spreads", "soccer-other-spread": "soccer spreads", "soccer-intl-spread": "soccer spreads",
    "soccer-top-prop": "soccer props", "soccer-other-prop": "soccer props", "soccer-intl-prop": "soccer props",
    "soccer-other-futures": "sports futures (all leagues)", "nfl-futures": "sports futures (all leagues)",
    "mlb-futures": "sports futures (all leagues)",
    "nfl-ml": "NFL winner", "nfl-spread": "NFL spread", "nfl-total": "NFL total", "nfl-prop": "NFL props",
    "cfb-ml": "college football winner", "cfb-spread": "college football lines", "cfb-total": "college football lines",
    "nba-ml": "NBA winner", "nba-spread": "NBA spread/total", "nba-total": "NBA spread/total", "nba-prop": "NBA props",
    "cbb-ml": "college basketball winner", "cbb-spread": "college basketball lines", "cbb-total": "college basketball lines",
    "nhl-ml": "NHL winner", "nhl-spread": "NHL lines", "nhl-total": "NHL lines",
    "mlb-ml": "MLB (all)", "mlb-spread": "MLB (all)", "mlb-total": "MLB (all)", "mlb-prop": "MLB (all)",
    "mma-ml": "MMA/boxing", "mma-total": "MMA/boxing", "mma-prop": "MMA/boxing", "cricket-ml": "cricket",
    "f1-prop": "golf/F1/other sports", "sports-other": "golf/F1/other sports",
    "esports-cs2-ml": "esports CS2", "esports-cs2-other": "esports CS2", "esports-dota2-ml": "esports Dota 2",
    "esports-dota2-other": "esports Dota 2", "esports-lol-ml": "esports LoL", "esports-lol-other": "esports LoL",
    "esports-valorant": "esports Valorant/other", "esports-other": "esports Valorant/other",
    "crypto-updown-5m-btc": "BTC 5m up/down", "crypto-updown-5m-eth": "alt 5m up/down", "crypto-updown-5m-alt": "alt 5m up/down",
    "crypto-updown-15m-btc": "BTC 15m up/down", "crypto-updown-15m-eth": "alt 15m up/down", "crypto-updown-15m-alt": "alt 15m up/down",
    "crypto-updown-1h": "crypto 1h/4h/daily up/down", "crypto-updown-4h": "crypto 1h/4h/daily up/down",
    "crypto-updown-daily": "crypto 1h/4h/daily up/down", "crypto-hit": "crypto hit-price", "crypto-level": "crypto above/range",
    "crypto-other": "crypto other",
    "finance-updown-short": "stocks/commodities prices", "finance-prices": "stocks/commodities prices",
    "finance-earnings": "earnings", "finance-other": "finance other (CEO, IPO, company news)",
    "economics": "economics (macro, Fed)", "weather-temperature": "weather temperature", "weather-other": "weather other",
    "counters": "counters (tweets, views, box office)", "culture-other": "culture/awards", "culture-awards": "culture/awards",
    "elections": "elections", "geopolitics": "geopolitics/world", "politics": "politics", "mentions": "mentions",
    "tech-ai": "tech/AI/science", "other": "other",
}
# book families -> group
BG = {
    "sports_tennis_moneyline": "tennis match winner", "sports_tennis_spread": "tennis lines/props/futures",
    "sports_tennis_total": "tennis lines/props/futures", "sports_tennis_prop": "tennis lines/props/futures",
    "sports_soccer_other_moneyline": "soccer match result", "sports_soccer_other_total": "soccer totals",
    "sports_soccer_other_spread": "soccer spreads", "sports_soccer_other_prop": "soccer props",
    "sports_nfl_moneyline": "NFL winner", "sports_nfl_spread": "NFL spread", "sports_nfl_total": "NFL total",
    "sports_nfl_prop": "NFL props", "sports_cfb_moneyline": "college football winner",
    "sports_cfb_spread": "college football lines", "sports_cfb_total": "college football lines", "sports_cfb_prop": "college football lines",
    "sports_nba_moneyline": "NBA winner", "sports_nba_spread": "NBA spread/total", "sports_nba_total": "NBA spread/total",
    "sports_nba_prop": "NBA props", "sports_cbb_moneyline": "college basketball winner",
    "sports_cbb_spread": "college basketball lines", "sports_cbb_total": "college basketball lines", "sports_cbb_prop": "college basketball lines",
    "sports_nhl_moneyline": "NHL winner", "sports_nhl_spread": "NHL lines", "sports_nhl_total": "NHL lines", "sports_nhl_prop": "NHL lines",
    "sports_mlb_moneyline": "MLB (all)", "sports_mlb_spread": "MLB (all)", "sports_mlb_total": "MLB (all)", "sports_mlb_prop": "MLB (all)",
    "sports_combat": "MMA/boxing", "sports_cricket": "cricket", "sports_golf_motor": "golf/F1/other sports",
    "sports_futures": "sports futures (all leagues)", "sports_noslug": "(never traded, no slug)",
    "esports_cs2": "esports CS2", "esports_dota2": "esports Dota 2", "esports_lol": "esports LoL",
    "esports_valorant": "esports Valorant/other", "esports_other": "esports Valorant/other",
    "crypto_updown_5m_btc": "BTC 5m up/down", "crypto_updown_5m_alt": "alt 5m up/down",
    "crypto_updown_15m_btc": "BTC 15m up/down", "crypto_updown_15m_alt": "alt 15m up/down",
    "crypto_updown_1h": "crypto 1h/4h/daily up/down", "crypto_updown_4h": "crypto 1h/4h/daily up/down",
    "crypto_updown_daily": "crypto 1h/4h/daily up/down", "crypto_hit": "crypto hit-price", "crypto_above": "crypto above/range",
    "crypto_range": "crypto above/range", "crypto_other": "crypto other", "crypto_launch": "crypto other",
    "commodity_updown": "stocks/commodities prices", "finance_updown": "stocks/commodities prices",
    "finance_levels": "stocks/commodities prices", "earnings": "earnings", "finance_other": "finance other (CEO, IPO, company news)",
    "business": "finance other (CEO, IPO, company news)", "economy_macro": "economics (macro, Fed)", "economy_fed": "economics (macro, Fed)",
    "weather_temp_high": "weather temperature", "weather_temp_low": "weather temperature", "weather_other": "weather other",
    "culture_post_counts": "counters (tweets, views, box office)", "culture_movies": "counters (tweets, views, box office)",
    "culture_other": "culture/awards", "culture_awards": "culture/awards", "culture_music": "culture/awards", "culture_gaming": "culture/awards",
    "elections_other": "elections", "elections_global": "elections", "elections_us_midterms": "elections",
    "geopolitics": "geopolitics/world", "world": "geopolitics/world", "politics": "politics", "mentions": "mentions",
    "ai": "tech/AI/science", "tech": "tech/AI/science", "science": "tech/AI/science", "other": "other",
}

out = collections.defaultdict(lambda: collections.defaultdict(float))
for r in uni:
    g = TG.get(r["fam"], "other")
    o = out[g]
    v = r.get("vol") or 0
    o["mk90"] += 1; o["vol90"] += v
    if BW[0] <= closed_day(r) <= BW[1]:
        o["mk_bw"] += 1; o["vol_bw"] += v
    if r["cid"] in tape_cids:
        o["mk_tape"] += 1; o["vol_tape"] += v
        if closed_day(r) < SPLIT:
            o["mk_tape_early"] += 1
        if BW[0] <= closed_day(r) <= BW[1]:
            o["mk_tape_in_bw"] += 1; o["vol_tape_in_bw"] += v
    if r["cid"] in tape_cids or BW[0] <= closed_day(r) <= BW[1]:
        o["mk_union"] += 1; o["vol_union"] += v
    o["tape_fams"] = 0

# book families
bf = json.load(open(G / "exchange_sweep_books/out/families.json"))
fx = {f["family"]: f for f in json.load(open(G / "exchange_sweep_books/audit/fix_estimate.json"))["families"]}
mom = json.load(open(G / "exchange_sweep_books/audit/momentum_all.json"))["families"]
for f in bf:
    g = BG.get(f["family"])
    if g is None:
        g = "(never traded, no slug)" if f["family"].endswith("_noslug") else "other"
    o = out[g]
    o["b_markets"] += f["markets"]; o["b_traded"] += f["markets_traded"]; o["b_trade_usd"] += f["trade_usd_sample"]
    o["b_events_wk"] += f["events_per_week"]; o["b_conf"] += f["confirmed"]; o["b_clusters"] += f["clusters_confirmed"]
    sp = f["stale_profit_standing_per_week"]
    o["b_stale0"] += sp.get("0", 0); o["b_stale5"] += sp.get("5", 0); o["b_stale60"] += sp.get("60", 0)
    o["b_ub50_5"] += f["ub_per_week"]["50usd_5s"]; o["b_ub20_5"] += f["ub_per_week"]["20usd_5s"]
    o["b_rt50_5"] += f["rt_per_week"]["50usd_5s"]; o["b_rt20_5"] += f["rt_per_week"]["20usd_5s"]
    x = fx.get(f["family"])
    if x:
        o["b_ub50_5_est"] += (x["ub50_5_est_early"] + x["ub50_5_est_late"]) / 2
        o["b_ref60_est"] += (x["ref60_ub50_5_est_early"] + x["ref60_ub50_5_est_late"]) / 2
        cf = x["confirmed_early"] + x["confirmed_late"]; cw = x["conf_with_cols_early"] + x["conf_with_cols_late"]
        o["b_conf_fix"] += cf; o["b_conf_withcols"] += cw
    m = mom.get(f["family"])
    if m:
        o["a_mom_early"] += m.get("early", {}).get("per_week", 0); o["a_mom_late"] += m.get("late", {}).get("per_week", 0)

# tape families
tf = {f["family"]: f for f in json.load(open(G / "exchange_sweep_tapes/out/families.json"))}
a2 = json.load(open(G / "exchange_sweep_tapes/audit/a2_out.json"))
for fam, f in tf.items():
    g = TG.get(fam, "other")
    o = out[g]
    o["t_markets"] += f["markets"]; o["t_conf"] += f["confirmed"]; o["t_rev"] += f["reverted"]
    o["t_after5_pw"] += f["stale_profit_after5s_per_week"]
    s = f["sims"]
    o["t_ub50_5"] += s.get("UB|5|50|1", {}).get("per_week", 0)
    o["t_r1_50_5"] += s.get("R1|5|50|1", {}).get("per_week", 0)
    a = a2.get(fam)
    if a:
        vs = a["vol_share"] or 0
        if vs > 0:
            o["t_ub50_5_fam"] += a["protocol"]["UB5_pw"] / vs
            o["t_r1_fam"] += a["protocol"]["R1rt5_pw"] / vs
            o["t_ub_thin_fam"] += a["thin"]["UB5_pw"] / vs
            o["t_r1_thin_fam"] += a["thin"]["R1rt5_pw"] / vs
        o["t_early_mk"] += a["early_markets"]
        o["t_thin_conf"] += a["thin"]["confirmed"]
        o["tape_fams"] += 1
        if a["markets"] >= 10 and a["early_markets"] >= 2:
            o["tape_fams_testable"] += 1

res = {g: {k: round(v, 2) for k, v in o.items()} for g, o in out.items()}
tot = collections.defaultdict(float)
for o in out.values():
    for k, v in o.items():
        tot[k] += v
res["_total"] = {k: round(v, 2) for k, v in tot.items()}
res["_meta"] = {"universe_markets": len(uni), "universe_volume": round(sum((r.get("vol") or 0) for r in uni)),
                "tape_cids": len(tape_cids), "tape_cids_in_universe": sum(1 for r in uni if r["cid"] in tape_cids)}
json.dump(res, open(R / "docs/coverage_map_work/out.json", "w"), indent=1)
keys = ["mk90", "vol90", "mk_bw", "vol_bw", "mk_tape", "vol_tape", "mk_tape_early", "vol_union", "b_traded", "b_events_wk",
        "b_stale5", "b_ub50_5_est", "b_ref60_est", "b_rt50_5", "a_mom_early", "a_mom_late", "t_markets", "t_conf",
        "t_ub50_5_fam", "t_r1_fam", "t_r1_thin_fam"]
print("group|" + "|".join(keys))
for g in sorted(res, key=lambda g: -res[g].get("vol90", 0)):
    print(g + "|" + "|".join(str(round(res[g].get(k, 0))) for k in keys))
