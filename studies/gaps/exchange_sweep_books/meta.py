"""Market metadata, families (protocol section 7), fee rates (section 8), taker delays (section 5), event keys (3).

usage: python3 -I meta.py <hours dir> [--gamma]
Reads <hours>/*.index.parquet, *.mk.parquet, *.nm.parquet, *.ev.parquet, the cached gamma listing; writes
data/exchange_sweep_books/meta/markets.parquet (one row per market seen in the sample).
"""
import glob, gzip, json, os, re, sys, collections
import pyarrow as pa, pyarrow.parquet as pq

ROOT = "/home/user/polymarket-lab"
D = f"{ROOT}/data/exchange_sweep_books"
LISTING = f"{ROOT}/data/gaps_calibration_map/listing"
FEE_CHANGE_MS = 1795219140 * 1000

DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
MENT = re.compile(r"(^|-)(say|says|said|mention|mentions)(-|$)")
UPD = re.compile(r"^([a-z]+)-updown-(5m|15m|1h|4h)")
CRICKET = {"cric", "ipl", "t20", "odi", "test", "bbl", "psl", "crint", "cricket"}
GOLFMOTOR = {"golf", "pga", "f1", "nascar", "motogp", "lpga", "liv", "dpw"}
ESP = {"cs2": "esports_cs2", "csgo": "esports_cs2", "dota2": "esports_dota2", "lol": "esports_lol", "val": "esports_valorant",
       "valorant": "esports_valorant"}
LEAGUES_T = {"nba": "nba", "wnba": "nba", "nfl": "nfl", "cfb": "cfb", "cbb": "cbb", "ncaab": "cbb", "nhl": "nhl", "mlb": "mlb",
             "atp": "tennis", "wta": "tennis", "itf": "tennis", "tennis": "tennis", "chall": "tennis"}
COMBAT = {"ufc", "boxing", "mma", "pfl", "bellator", "box"}


def sports_type(smt, slug):
    s = (smt or "").lower()
    if s:
        if s in ("moneyline", "child_moneyline", "first_half_moneyline", "tennis_completed_match", "tennis_first_set_winner",
                 "tennis_set_winner") or s.endswith("halftime_result"):
            return "moneyline"
        if "spread" in s or "handicap" in s:
            return "spread"
        if "total" in s or "corner" in s:
            return "total"
        return "prop"
    sl = slug or ""
    if "spread" in sl or "handicap" in sl:
        return "spread"
    if "total" in sl or "-ou-" in sl or "o-u" in sl or "corners" in sl:
        return "total"
    m = DATE.search(sl)
    if m and sl[m.end():] in ("", "-draw") or (m and re.fullmatch(r"-[a-z0-9]{2,5}", sl[m.end():] or "")):
        return "moneyline"
    return "prop"


def family(cat, sub, slug, smt, tags):
    cat = (cat or "unknown"); sub = (sub or ""); s = (slug or "").lower(); tags = tags or []
    if not s:
        return f"{cat.split('.')[0]}_noslug"
    if MENT.search(s) or any("mention" in str(t) for t in tags):
        return "mentions"
    m = UPD.match(s)
    if m:
        a, h = m.group(1), m.group(2)
        if a in ("xau", "xag", "wti", "natgas"):
            return "commodity_updown"
        if h in ("5m", "15m"):
            return f"crypto_updown_{h}_{'btc' if a == 'btc' else 'alt'}"
        return f"crypto_updown_{h}"
    pre = s.split("-")[0]
    if cat.startswith("crypto"):
        if "up-or-down" in s:
            return "crypto_updown_daily"
        if "above" in s:
            return "crypto_above"
        if "hit" in s or "reach" in s or "dip" in s:
            return "crypto_hit"
        if "between" in s or "range" in s or "price-of" in s:
            return "crypto_range"
        if sub == "pre-market" or any(k in s for k in ("fdv", "launch", "airdrop", "token")):
            return "crypto_launch"
        return "crypto_other"
    if cat == "esports" or pre in ESP or pre in ("ow", "hok", "r6"):
        return ESP.get(pre, "esports_other")
    if cat.startswith("sports"):
        if pre in LEAGUES_T:
            lg = LEAGUES_T[pre]
        elif pre in COMBAT:
            return "sports_combat"
        elif pre in CRICKET:
            return "sports_cricket"
        elif pre in GOLFMOTOR:
            return "sports_golf_motor"
        elif not DATE.search(s):
            return "sports_futures"
        else:
            lg = "soccer_other"
        if not DATE.search(s) and lg != "soccer_other":
            return "sports_futures"
        return f"sports_{lg}_{sports_type(smt, s)}"
    if cat == "weather":
        if sub == "highest-temperature" or "highest-temperature" in s:
            return "weather_temp_high"
        if sub == "lowest-temperature" or "lowest-temperature" in s:
            return "weather_temp_low"
        return "weather_other"
    if cat == "economy":
        return "economy_fed" if ("fed" in sub or "rate" in sub or "fed-" in s or "-fed" in s or "rates" in s) else "economy_macro"
    if cat == "finance":
        if "up-or-down" in s or "updown" in s:
            return "finance_updown"
        if any(k in s for k in ("above", "close", "hit", "reach", "high", "low")):
            return "finance_levels"
        return "finance_other"
    if cat == "elections":
        if sub == "midterms":
            return "elections_us_midterms"
        if sub == "global-elections":
            return "elections_global"
        return "elections_other"
    if cat == "pop-culture":
        if sub == "tweets-markets" or "tweets" in s or "posts" in s:
            return "culture_post_counts"
        if sub == "movies" or "box-office" in s or "opening-weekend" in s:
            return "culture_movies"
        if sub == "music":
            return "culture_music"
        if sub == "awards":
            return "culture_awards"
        if sub == "gaming":
            return "culture_gaming"
        return "culture_other"
    if cat in ("politics", "geopolitics", "world", "tech", "ai", "science", "business", "earnings"):
        return cat
    return "other"


RATE_NOW = {"crypto_updown_5m_btc": 0.05, "crypto_updown_15m_btc": 0.05, "geopolitics": 0.0, "politics": 0.01,
            "mentions": 0.01, "economy_fed": 0.01, "economy_macro": 0.01, "weather_temp_high": 0.01, "weather_temp_low": 0.01,
            "weather_other": 0.01}
RATE_OLD = {"crypto_updown_5m_btc": 0.07, "crypto_updown_15m_btc": 0.07, "weather_temp_high": 0.05, "weather_temp_low": 0.05,
            "weather_other": 0.05, "economy_fed": 0.04, "economy_macro": 0.04, "mentions": 0.04}


def rate_now(fam, listing_rate):
    if fam in RATE_NOW:
        return RATE_NOW[fam]
    if fam.startswith("crypto") or fam == "commodity_updown":
        return 0.01
    if fam.startswith("culture"):
        return 0.01
    if listing_rate is not None and not fam.startswith("crypto"):
        return float(listing_rate)
    return 0.05


def rate_at(fam, listing_rate, t_ms):
    if t_ms < FEE_CHANGE_MS:
        if fam in RATE_OLD:
            return RATE_OLD[fam]
        if fam.startswith("elections") or fam.startswith("finance") or fam in ("tech", "ai"):
            return 0.04
    return rate_now(fam, listing_rate)


def taker_delay(fam, cat, slug):
    s = slug or ""
    if fam.startswith("sports") or fam.startswith("esports") or (cat or "").startswith("sports") or cat == "esports":
        return 0.0 if s.startswith("nba-") or s.startswith("wnba-") else 1.0
    if "updown" in s or "up-or-down" in s:
        return 0.25 if (cat or "").startswith("crypto") or fam.startswith("crypto") else 0.0
    return 0.0


def event_key(ev_slug, slug, cid):
    if ev_slug:
        return ev_slug
    if slug:
        m = DATE.search(slug)
        if m:
            return slug[:m.end()]
        return slug
    return cid


def load_listing():
    L = {}
    for f in sorted(glob.glob(f"{LISTING}/*.jsonl.gz")):
        for line in gzip.open(f, "rt"):
            d = json.loads(line)
            fr = d.get("feeRate")
            try:
                fr = float(fr) if fr not in (None, "None", "") else None
            except Exception:
                fr = None
            L[d["cid"]] = (d.get("slug"), d.get("event"), d.get("sportsMarketType"), d.get("tags") or [], fr, d.get("family"))
    return L


def main():
    hdir = sys.argv[1]
    use_gamma = "--gamma" in sys.argv
    cat_c = collections.defaultdict(collections.Counter); sub_c = collections.defaultdict(collections.Counter)
    for f in sorted(glob.glob(f"{hdir}/*.index.parquet")):
        t = pq.read_table(f, columns=["market", "category", "sub_tag"]).to_pydict()
        for m, c, s in zip(t["market"], t["category"], t["sub_tag"]):
            cid = "0x" + m.hex()
            cat_c[cid][c] += 1
            if s:
                sub_c[cid][s] += 1
    print("markets in index", len(cat_c), flush=True)
    nm = {}
    for f in sorted(glob.glob(f"{hdir}/*.nm.parquet")):
        t = pq.read_table(f, columns=["cid", "slug", "question"]).to_pydict()
        for c, s, q in zip(t["cid"], t["slug"], t["question"]):
            if s:
                nm[c] = (s, q)
    evc = set()
    for f in sorted(glob.glob(f"{hdir}/*.ev.parquet")) + sorted(glob.glob(f"{hdir}/*.rt.parquet")):
        evc.update(pq.read_table(f, columns=["cid"])["cid"].to_pylist())
    L = load_listing()
    print("listing", len(L), "new_market slugs", len(nm), "event markets", len(evc), flush=True)
    gam = {}
    gpath = f"{D}/meta/gamma_extra.json"
    if os.path.exists(f"{D}/meta/gamma.jsonl"):
        for line in open(f"{D}/meta/gamma.jsonl"):
            g = json.loads(line)
            gam[g["cid"]] = g
    print("gamma rows", len(gam), flush=True)
    if use_gamma:
        sys.path.insert(0, ROOT)
        from pmlab import gamma
        miss = [c for c in sorted(evc) if c not in L and c not in gam]
        print("gamma lookups", len(miss), flush=True)
        for i in range(0, len(miss), 20):
            try:
                got = gamma.markets_by_condition(miss[i:i + 20], cache=True, batch=20)
            except Exception as ex:
                print("gamma error", ex, flush=True); break
            for c, m in got.items():
                ev = (m.get("events") or [{}])[0].get("slug") if m.get("events") else None
                fs = m.get("feeSchedule") or {}
                gam[c] = {"slug": m.get("slug"), "event": ev, "smt": m.get("sportsMarketType"),
                          "tags": [t.get("slug") for t in (m.get("tags") or []) if isinstance(t, dict)],
                          "rate": fs.get("rate") if isinstance(fs, dict) else None, "question": m.get("question")}
            for c in miss[i:i + 20]:
                gam.setdefault(c, {})
            if i % 400 == 0:
                print("gamma", i, len(gam), flush=True)
                json.dump(gam, open(gpath, "w"))
        json.dump(gam, open(gpath, "w"))
    rows = []
    for cid in set(cat_c) | evc:
        cat = cat_c[cid].most_common(1)[0][0] if cat_c[cid] else "unknown"
        sub = sub_c[cid].most_common(1)[0][0] if sub_c[cid] else ""
        if gam.get(cid, {}).get("slug"):
            g = gam[cid]; slug, evs, smt, tags, fr = g["slug"], g.get("event"), g.get("smt"), g.get("tags") or [], g.get("rate"); src = "gamma"
            q = g.get("question")
        elif cid in L:
            slug, evs, smt, tags, fr, lf = L[cid]; src = "listing"; q = None
        elif cid in nm:
            slug, q = nm[cid]; evs = smt = fr = None; tags = []; src = "new_market"
        else:
            slug = evs = smt = fr = q = None; tags = []; src = "none"
        if isinstance(tags, str):
            tags = [tags]
        fam = family(cat, sub, slug, smt, tags)
        try:
            fr = float(fr) if fr is not None else None
        except Exception:
            fr = None
        rows.append({"cid": cid, "cat": cat, "sub": sub, "slug": slug, "event_key": event_key(evs, slug, cid), "smt": smt,
                     "listing_rate": fr, "family": fam, "src": src, "L": taker_delay(fam, cat, slug), "question": q})
    os.makedirs(f"{D}/meta", exist_ok=True)
    pq.write_table(pa.Table.from_pylist(rows), f"{D}/meta/markets.parquet")
    fc = collections.Counter(r["family"] for r in rows)
    print(len(rows), "markets;", len(fc), "families", flush=True)
    for k, v in sorted(fc.items(), key=lambda x: -x[1]):
        print(f"  {k:32s} {v}")
    print("sources", collections.Counter(r["src"] for r in rows))


if __name__ == "__main__":
    main()
