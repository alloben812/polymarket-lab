"""Select rule-supported markets before observing the corresponding source transitions."""

from datetime import datetime
from hashlib import sha256
import re

from latency.market_capture import gamma_pair, is_open
from pmlab.fees import market_rate

# Weather markets below specify station-local dates. Extend only after checking the station.
ZONES = {
    "RKSI": "Asia/Seoul",
    "LFPB": "Europe/Paris",
    "RJTT": "Asia/Tokyo",
    "RJAA": "Asia/Tokyo",
    "ZBAA": "Asia/Shanghai",
    "ZSPD": "Asia/Shanghai",
    "VHHH": "Asia/Hong_Kong",
    "WSSS": "Asia/Singapore",
    "EGLL": "Europe/London",
    "EGLC": "Europe/London",
    "LFPG": "Europe/Paris",
    "LFPO": "Europe/Paris",
    "EDDF": "Europe/Berlin",
    "EDDM": "Europe/Berlin",
    "LEMD": "Europe/Madrid",
    "LIMC": "Europe/Rome",
    "LTAC": "Europe/Istanbul",
    "CYYZ": "America/Toronto",
    "CYVR": "America/Vancouver",
    "NZAA": "Pacific/Auckland",
    "EIDW": "Europe/Dublin",
    "EHAM": "Europe/Amsterdam",
    "ESSA": "Europe/Stockholm",
}
SPORTS = {
    "nba",
    "wnba",
    "nhl",
    "mlb",
    "nfl",
    "cfb",
    "cbb",
    "cwbb",
    "epl",
    "lal",
    "sea",
    "bun",
    "fl1",
    "ucl",
    "uel",
    "mls",
    "atp",
    "wta",
    "ufc",
    "mma",
    "cs2",
    "lol",
    "dota2",
    "val",
    "valorant",
    "ipl",
    "cricket",
}
SPOT = {"BTC", "ETH", "SOL", "XRP", "DOGE", "BNB"}


def instant(s):
    return int(datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp() * 1000)


def binding(e, m, *, soccer=False):
    if not is_open(m) or not is_open(e) or not m.get("enableOrderBook", True):
        return
    cond = m.get("conditionId") or ""
    if not re.fullmatch(r"0x[0-9a-fA-F]{64}", cond):
        return
    try:
        ids = gamma_pair(m)
        if (
            len(ids) != 2
            or not all(t.isdecimal() for t in ids.values())
            or len(set(ids.values())) != 2
        ):
            return
        end = instant(m.get("endDate") or e["endDate"])
    except (KeyError, TypeError, ValueError, AttributeError):
        return
    rules = m.get("description") or ""
    family = e["slug"].split("-")[0]
    base = {
        "slug": m["slug"],
        "event": e["slug"],
        "condition_id": cond,
        "tokens": ids,
        "rules": rules,
        "rules_sha256": sha256(rules.encode()).hexdigest(),
        "end_ms": end,
        "fee_rate": market_rate(m),
        "min_order_size": m.get("orderMinSize"),
        "delay_s": m.get("secondsDelay"),
        "question": m["question"],
    }
    if soccer:
        if (
            family not in {"epl", "lal", "sea", "bun", "fl1", "ucl", "uel", "mls"}
            or m.get("sportsMarketType") != "moneyline"
            or not e.get("gameId")
            or set(ids) != {"Yes", "No"}
        ):
            return
        teams = str(e.get("title", "")).split(" vs. ")
        if len(teams) != 2 or not all(team and team in rules for team in teams):
            return
        label = m.get("groupItemTitle")
        if (
            label not in teams
            or f'If {label} wins, this market will resolve to "Yes".' not in rules
        ):
            return
        start = m.get("gameStartTime") or e.get("startTime")
        if not start:
            return
        return dict(
            base,
            kind="sports",
            family=family,
            game=str(e["gameId"]),
            scheduled_ms=instant(start),
            source="Polymarket Sports, relay",
            independent=False,
            teams=teams,
            target_team=label,
        )
    from latency.sources.extra import bind

    from latency.sources.quakes import bind as quake

    extra = bind(e, m, base) or quake(e, m, base)
    if extra:
        return extra
    if (
        m.get("sportsMarketType") == "moneyline"
        and family in SPORTS
        and e.get("gameId")
        and not (set(ids) & {"Yes", "No", "Draw"})
    ):
        if not all(name.casefold() in rules.casefold() for name in ids):
            return
        start = m.get("gameStartTime") or e.get("startTime")
        if not start:
            return
        return dict(
            base,
            kind="sports",
            family=family,
            game=str(e["gameId"]),
            scheduled_ms=instant(start),
            source="Polymarket Sports, relay",
            independent=False,
        )
    if set(ids) != {"Yes", "No"}:
        return
    match = re.search(
        r"Binance 1 minute candle for (\w+)/USDT closing at 12:00 in the ET timezone .*?final \"Close\" price higher than",
        rules,
        re.I | re.S,
    )
    if match and match[1].upper() in SPOT and "above" in m["question"].lower():
        strike = re.search(r"above \$([\d,]+(?:\.\d+)?)", m["question"], re.I)
        if strike:
            return dict(
                base,
                kind="binance",
                family="crypto-strike",
                symbol=match[1].upper() + "USDT",
                threshold=strike[1].replace(",", ""),
                scheduled_ms=end,
                source="Binance Spot closed 1m candle",
                independent=True,
            )
    if (
        "hourly temperature remark" in rules
        and "routine" in rules
        and "nearest whole degree" in rules
        and "Celsius" in rules
    ):
        station = re.search(r"\(([A-Z]{4})\) on (\d{1,2} [A-Za-z]{3} '\d{2})", rules)
        threshold = re.search(
            r"be ([-−]?\d+)°C( or (?:above|below))? on ", m["question"]
        )
        if station and threshold and station[1] in ZONES:
            day = datetime.strptime(station[2], "%d %b '%y").date().isoformat()
            return dict(
                base,
                kind="metar",
                family="weather",
                station=station[1],
                local_day=day,
                zone=ZONES[station[1]],
                threshold=int(threshold[1].replace("−", "-")),
                op=(threshold[2] or "exact").strip(),
                scheduled_ms=end,
                source="NOAA Aviation Weather Center METAR",
                independent=True,
            )


def bindings(e, m):
    return [item for item in (binding(e, m), binding(e, m, soccer=True)) if item]
