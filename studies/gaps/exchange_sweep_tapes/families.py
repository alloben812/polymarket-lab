"""Family rule for the exchange tape sweep (protocol.md, section 'Families'). Pure function of slug, tags, sportsMarketType."""
import re

UPDOWN = re.compile(r"^([a-z0-9]+)-updown-(5m|15m|1h|4h)-\d+$")
COMMOD = {"xau", "xag", "wti", "natgas", "brent", "spx", "ndx"}

SOCCER_TOP = {"epl", "premier-league", "la-liga", "bundesliga", "serie-a", "ligue-1", "ucl", "uel", "europa-conference-league"}
SOCCER_INTL = {"uefa-nations-league", "fifa-friendly", "concacaf-nations-league", "afcq", "world-cup-qualifiers",
               "fifa-world-cup-qualifiers", "wcq", "uefa-world-cup-qualifiers", "conmebol-world-cup-qualifiers"}
LEAGUES = [  # first match wins
    ("nfl", {"nfl"}), ("cfb", {"cfb", "college-football"}), ("nba", {"nba"}), ("cbb", {"ncaa-basketball", "cbb"}),
    ("wnba", {"wnba"}), ("mlb", {"mlb", "baseball"}), ("nhl", {"nhl", "hockey"}),
    ("soccer-top", SOCCER_TOP), ("soccer-intl", SOCCER_INTL), ("soccer-other", {"soccer"}),
    ("tennis", {"tennis"}), ("mma", {"ufc", "mma", "boxing"}), ("cricket", {"cricket"}), ("golf", {"golf"}),
    ("f1", {"formula1", "f1"}),
]
ESPORTS = [("cs2", {"counter-strike-2", "cs2", "csgo"}), ("lol", {"league-of-legends", "lol"}), ("dota2", {"dota-2", "dota2"}),
           ("valorant", {"valorant"})]


def sport_type(smt):
    if smt is None:
        return "futures"
    s = smt.lower()
    if s in ("moneyline", "child_moneyline", "tennis_completed_match"):
        return "ml"
    if "spread" in s or "handicap" in s:
        return "spread"
    if "total" in s or s in ("nrfi",):
        return "total"
    return "prop"


def raw_family(r):
    slug = r.get("slug") or ""
    tags = {(t or "").lower() for t in (r.get("tags") or [])}
    m = UPDOWN.match(slug)
    if m:
        a, h = m.group(1), m.group(2)
        if a in COMMOD:
            return "finance-updown-short"
        if h in ("5m", "15m"):
            return f"crypto-updown-{h}-" + (a if a in ("btc", "eth") else "alt")
        return f"crypto-updown-{h}"
    fam0 = r.get("family") or ""
    if fam0 == "crypto":
        if "up-or-down" in slug or "up-or-down" in tags:
            return "crypto-updown-daily"
        if "hit-price" in tags or re.search(r"-(reach|dip-to)-", slug):
            return "crypto-hit"
        if "multi-strikes" in tags or re.search(r"-(above|below|between|price-of)-", slug):
            return "crypto-level"
        return "crypto-other"
    if "esports" in tags:
        for g, keys in ESPORTS:
            if tags & keys:
                t = sport_type(r.get("sportsMarketType"))
                if g in ("cs2", "lol", "dota2"):
                    return f"esports-{g}-" + ("ml" if t == "ml" else "other")
                return f"esports-{g}"
        return "esports-other"
    if fam0 == "sports" or "sports" in tags:
        for lg, keys in LEAGUES:
            if tags & keys:
                return f"{lg}-{sport_type(r.get('sportsMarketType'))}"
        return "sports-other"
    if any("mention" in t for t in tags) or re.search(r"(^|-)(say|said|mention)(-|$)", slug):
        return "mentions"
    if "weather" in tags or fam0 == "weather":
        return "weather-temperature" if ("daily-temperature" in tags or "temperature" in slug) else "weather-other"
    if tags & {"tweets-markets", "box-office", "views"} or re.search(r"(tweets|posts|-views-|box-office|opening-weekend)", slug):
        return "counters"
    if tags & {"economy", "economics", "fed", "fed-rates", "macro-indicators", "inflation", "cpi", "gdp", "jobs-report"}:
        return "economics"
    if fam0 == "finance" or tags & {"finance", "stocks", "equities"}:
        if tags & {"earnings", "earnings-calls", "kpis"}:
            return "finance-earnings"
        if tags & {"pyth-finance", "finance-updown", "hit-price", "daily-close", "multi-strikes", "stock-prices", "commodities"}:
            return "finance-prices"
        return "finance-other"
    if tags & {"elections", "global-elections", "midterms", "election", "world-elections", "us-presidential-election"}:
        return "elections"
    if tags & {"geopolitics", "world", "military-action", "middle-east", "military", "ukraine", "iran", "israel", "russia"}:
        return "geopolitics"
    if fam0 == "politics" or "politics" in tags or "trump" in tags:
        return "politics"
    if fam0 == "tech" or tags & {"tech", "ai", "big-tech"}:
        return "tech-ai"
    if fam0 == "culture" or tags & {"pop-culture", "movies", "music", "awards", "celebrities"}:
        return "culture-awards" if tags & {"awards", "emmys", "grammys", "vmas", "cmas", "oscars"} else "culture-other"
    return "other"


def parent(f):
    """Where a family with too few markets is merged (protocol: < MIN_MARKETS in the window)."""
    if f.startswith("esports-"):
        return "esports-other"
    if f.startswith("crypto-"):
        return "crypto-other"
    for lg, _ in LEAGUES:
        if f.startswith(lg + "-"):
            return "sports-other" if lg not in ("nfl", "cfb", "nba", "cbb", "mlb", "nhl", "soccer-top", "soccer-other", "tennis") else f"{lg}-other"
    if f.startswith("culture-"):
        return "culture-other"
    if f.startswith("finance-"):
        return "finance-other"
    if f.startswith("weather-"):
        return "weather-temperature"
    return "other"
