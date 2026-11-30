"""Step 0 (metadata only, no outcome statistics): enumerate closed events (end 2026-08-01..2026-11-30) and open events
under tags that can hold scheduled-number markets. Saves raw events to data/gaps_sched_census/events_*.json.gz."""
import gzip, json, sys
from pmlab import gamma
OUT = "/home/user/polymarket-lab/data/gaps_sched_census"
TAGS = ["earnings", "nvidia-earnings", "revenue", "subscribers", "delivery", "box-office", "movie-gross", "billboard",
        "billboard-hot-100", "charts", "spotify", "top-netflix", "netflix", "nielsen", "ratings", "streaming", "top-10",
        "etfs", "etf", "tvl", "stablecoins", "crude-oil", "oil", "gas", "gas-price", "natural-gas", "mortgage",
        "mortgages", "housing", "initial-jobless-claims", "tsa", "measles", "cdc", "steam", "youtube", "app-store",
        "statistics", "labor-statistics", "pmi", "ism", "treasury", "yield", "weekly", "monthly", "retail", "tourism",
        "economy", "economics", "macro-indicators", "inflation", "fed-rates", "central-banks", "business", "culture",
        "tech", "science", "health", "crypto", "commodities", "stocks"]
mode = sys.argv[1]
seen = {}
for tag in TAGS:
    n = 0
    kw = dict(closed="true", end_date_min="2026-08-01T00:00:00Z", end_date_max="2026-11-30T23:59:59Z") if mode == "closed" \
        else dict(closed="false")
    try:
        for e in gamma.iter_events(max_pages=60, limit=50, tag_slug=tag, **kw):
            n += 1
            if e["slug"] in seen:
                seen[e["slug"]]["_tags"].append(tag); continue
            mk = [{k: m.get(k) for k in ("conditionId", "slug", "question", "outcomes", "clobTokenIds", "volumeNum", "feeType",
                                         "feeSchedule", "endDate", "closedTime", "umaResolutionStatus", "outcomePrices",
                                         "resolutionSource", "secondsDelay", "orderPriceMinTickSize")}
                  for m in e.get("markets") or []]
            seen[e["slug"]] = {"slug": e["slug"], "title": e.get("title"), "description": (e.get("description") or "")[:3000],
                               "startDate": e.get("startDate"), "endDate": e.get("endDate"), "closedTime": e.get("closedTime"),
                               "volume": e.get("volume"), "negRisk": e.get("negRisk"), "seriesSlug": e.get("seriesSlug"),
                               "series": [s.get("slug") for s in e.get("series") or []],
                               "tags_all": [t.get("slug") for t in e.get("tags") or []], "markets": mk, "_tags": [tag]}
    except Exception as ex:  # noqa
        print("ERR", tag, str(ex)[:200], file=sys.stderr)
    print(mode, tag, n, "total", len(seen), file=sys.stderr, flush=True)
with gzip.open(f"{OUT}/events_{mode}.json.gz", "wt") as f:
    json.dump(list(seen.values()), f)
