"""Part 3: one snapshot of the books of the open December 2026 non-US release events (public CLOB, one POST per event).
Output: out/dec_books.json (best bid/ask per market and ask depth 0.20-0.95 in dollars)."""
import gzip, json, time
import requests

SLUGS = ["canada-gdp-september-2026-mom", "brazil-gdp-growth-in-q3-2026-qoq", "reserve-bank-of-india-decision-in-december-2026",
         "november-2026-unemployment-rate-canada", "reserve-bank-of-australia-decision-in-december-2026",
         "bank-of-canada-decision-in-december-20260908230600011", "reserve-bank-of-new-zealand-decision-in-december-20260908230600001",
         "november-inflation-china-monthly-20261209", "november-inflation-china-annual-20261209",
         "bank-of-brazil-decision-in-december-20260918", "swiss-national-bank-decision-in-december-2026",
         "central-bank-of-chile-decision-in-december-2026", "november-inflation-canada-monthly-20261214",
         "november-inflation-canada-annual-20261214", "south-korean-sa-unemployment-updown-in-november",
         "ecb-interest-rates-december-2026", "bank-of-england-decision-in-december-2026", "bank-of-mexico-decision-in-december-2026",
         "bank-of-japan-decision-in-december-20260918", "central-bank-of-colombia-decision-in-december-2026",
         "bank-of-russia-decision-in-december"]
ev = {e["slug"]: e for e in json.load(gzip.open("/home/user/polymarket-lab/data/gaps_sched_census/events_open.json.gz"))}
out = {"run_utc": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()), "events": []}
s = requests.Session()
for sl in SLUGS:
    e = ev[sl]
    mk = []
    toks = []
    for m in e["markets"] or []:
        t = json.loads(m["clobTokenIds"])
        toks.append(t[0]); mk.append(m)
    try:
        r = s.post("https://clob.polymarket.com/books", json=[{"token_id": t} for t in toks], timeout=10).json()
    except Exception as ex:
        out["events"].append({"slug": sl, "err": repr(ex)[:100]}); continue
    bmap = {b["asset_id"]: b for b in r}
    rows = []
    for m, t in zip(mk, toks):
        b = bmap.get(t, {})
        asks = [(float(x["price"]), float(x["size"])) for x in b.get("asks", [])]
        bids = [(float(x["price"]), float(x["size"])) for x in b.get("bids", [])]
        # No side: asks of No = 1 - bids of Yes
        rows.append({"q": m["question"][-70:], "vol": round(float(m.get("volumeNum") or 0)),
                     "yes_bid": max((p for p, z in bids), default=None), "yes_ask": min((p for p, z in asks), default=None),
                     "yes_ask_usd_20_95": round(sum(p * z for p, z in asks if 0.20 <= p <= 0.95), 1),
                     "no_ask_usd_20_95": round(sum((1 - p) * z for p, z in bids if 0.05 <= p <= 0.80), 1),
                     "min_order": b.get("min_order_size"), "tick": b.get("tick_size")})
    out["events"].append({"slug": sl, "endDate": e["endDate"], "volume": round(float(e["volume"] or 0)), "markets": rows})
    time.sleep(0.5)
json.dump(out, open("/home/user/polymarket-lab/studies/gaps/macro_nonus_race/out/dec_books.json", "w"), indent=0)
print("done", len(out["events"]))
