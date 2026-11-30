"""Public Gamma candidates for the three forward tests, including rejected metadata."""

from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import re
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from latency.market_capture import gamma_pair, is_open, parse_array

GAMMA = "https://gamma-api.polymarket.com"
NY = ZoneInfo("America/New_York")
MONTH = r"(?:january|february|march|april|may|june|july|august|september|october|november|december)"
DATE = MONTH + r"-\d{1,2}(?:-20\d\d)?"
PERIOD = re.compile(
    r"this-week|this-month|headlines|week-of|(?:^|-)by-|this-year|in-2026|in-" + MONTH
)
QUOTED = re.compile(r'["“][^"”]+["”]')


def stamp(value):
    if not value:
        return None
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.utcoffset() is None:
        raise ValueError("timezone absent")
    return int(dt.timestamp() * 1000)


def iso(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).isoformat()


def classify(lead, event, market):
    es, slug = event["slug"], market["slug"]
    tags = {t["slug"] for t in event.get("tags", [])}
    start = stamp(event.get("startTime"))
    end = stamp(market.get("endDate"))
    if not end:
        return
    if lead == 1:
        match = re.fullmatch(r"btc-updown-5m-(\d+)", slug)
        if not match or es != slug:
            return
        sec = int(match[1])
        if sec % 300 or start != sec * 1000 or end != start + 300000:
            return
        return start, end, "BTC", market["conditionId"]
    if lead == 2:
        created = stamp(event.get("createdAt"))
        q = market["question"]
        if (
            "mention-markets" not in tags
            or ("earnings" not in es and PERIOD.search(es))
            or not start
            or not created
            or start < created + 3600000
            or not QUOTED.search(q)
            or re.search(r"\d+\+\s*times", q, re.I)
        ):
            return
        return start, end, None, str(event["id"])
    if "crypto" not in tags and "crypto-prices" not in tags:
        return
    # A unique daily outcome can be listed in advance. Weekly and hourly series
    # are explicitly excluded in v1.3 even when the slug contains one date.
    series = str(event.get("seriesSlug") or "")
    if tags & {"weekly", "monthly", "1H", "4H", "15M", "5M"} or re.search(
        r"hourly|weekly|monthly", series
    ):
        return
    updown = (
        "up-or-down" in tags
        or "-updown-" in es
        or "-up-or-down-" in es
        or set(parse_array(market.get("outcomes", []))) == {"Up", "Down"}
    )
    if updown:
        if not start or end - start != 86400000:
            return
        asset = None
        for text in (es, event.get("title", ""), series, market.get("question", "")):
            m = re.match(
                r"^([a-z0-9]+(?:[ -](?:cash|classic|coin))?)[ -]+(?:up[ -]+or[ -]+down|updown)\b",
                text,
                re.I,
            )
            if m:
                asset = m[1].upper().replace("-", " ")
                break
        if asset is None:
            # Preserve otherwise eligible unknown labels in discovery diagnostics.
            raise ValueError("unidentified asset for a daily Up/Down event")
        match = None
    elif "multi-strikes" in tags:
        match = re.fullmatch(r"([a-z0-9]+)-(?:above|price)-on-" + DATE, es)
        if not re.search(r"-(above|between|less-than|greater-than)-", slug):
            return
    elif "hit-price" in tags:
        match = re.fullmatch(r"what-price-will-([a-z0-9]+)-hit-on-" + DATE, es)
        if not re.search(r"-(reach|dip-to)-", slug):
            return
    else:
        return
    if not updown and not match:
        return
    name = asset if updown else match[1].upper()
    name = {
        "BITCOIN": "BTC",
        "ETHEREUM": "ETH",
        "BITCOIN CASH": "BCH",
        "ETHEREUM CLASSIC": "ETC",
        "SOLANA": "SOL",
        "DOGECOIN": "DOGE",
        "RIPPLE": "XRP",
        "HYPERLIQUID": "HYPE",
    }.get(name, name)
    return (
        end - 86400000,
        end,
        name,
        f"{name} {datetime.fromtimestamp(end / 1000, NY).date()}",
    )


def market_row(lead, event, m):
    match = classify(lead, event, m)
    if not match or not is_open(m):
        return
    start, end, asset, cluster = match
    tokens = gamma_pair(m)
    if (
        len(parse_array(m["outcomes"])) != 2
        or len(set(tokens.values())) != 2
        or not all(isinstance(t, str) and t for t in tokens.values())
        or set(tokens) not in ({"Yes", "No"}, {"Up", "Down"})
        or (lead == 1 and "Up" not in tokens)
        or (lead == 2 and "No" not in tokens)
    ):
        return
    rules = {
        k: m.get(k)
        for k in (
            "feeSchedule",
            "feeType",
            "secondsDelay",
            "orderMinSize",
            "orderPriceMinTickSize",
            "resolutionSource",
            "feesEnabled",
            "takerDelayMs",
        )
    }
    rules["secondsDelay_present"] = (
        "secondsDelay" in m and m["secondsDelay"] is not None
    )
    tags = sorted(t["slug"] for t in event.get("tags", []))
    fee = m.get("feeSchedule") or {}
    expected = Decimal("0.05") if lead == 1 else Decimal("0.01")
    eligible = (
        Decimal(str(fee.get("rate", -1))) == expected
        and fee.get("exponent") == 1
        and fee.get("takerOnly") is True
        and m.get("feesEnabled") is True
        and not rules["secondsDelay_present"]
        and float(m.get("orderMinSize") or 0) > 0
    )
    return dict(
        lead=lead,
        condition_id=m["conditionId"],
        slug=m["slug"],
        tokens=tokens,
        start_ms=start,
        end_ms=end,
        cluster=cluster,
        asset=asset,
        event=event["slug"],
        tags=tags,
        series=event.get("seriesSlug"),
        rules=rules,
        eligible=eligible,
        question=m["question"],
        created_at=event.get("createdAt"),
        rules_sha256=hashlib.sha256((m.get("description") or "").encode()).hexdigest(),
    )


def discover(lead, now, fetch):
    found = {}
    counts = Counter()
    failures = []
    if lead == 1:
        sec = (now // 300000) * 300
        visits = [
            (None, {"slug": "btc-updown-5m-" + str(sec + delta)})
            for delta in (0, 300, 600)
        ]
    elif lead == 2:
        # endDate need not equal the scheduled startTime for mentions.
        visits = [("mention-markets", {})]
    else:
        visits = [
            (tag, {"end_date_min": iso(now), "end_date_max": iso(now + 26 * 3600000)})
            for tag in ("multi-strikes", "hit-price", "daily", "up-or-down")
        ]
    for tag, params in visits:
        if tag is None:
            url = GAMMA + "/events/slug/" + params["slug"]
            ev = fetch(url)
            events = [ev] if ev else []
            if not events:
                failures.append(params["slug"])
            pages = [events]
        else:
            pages = event_pages(tag, params, fetch)
        for events in pages:
            counts["pages"] += 1
            for ev in events:
                counts["events"] += 1
                for m in ev.get("markets", []):
                    try:
                        row = market_row(lead, ev, m)
                    except (ValueError, KeyError, TypeError, ArithmeticError):
                        failures.append(m.get("slug", "unknown"))
                        continue
                    if not row or (
                        lead == 2 and not now <= row["start_ms"] <= now + 30 * 3600000
                    ):
                        continue
                    found[row["condition_id"]] = row
    return list(found.values()), {
        "lead": lead,
        "checked_ms": now,
        "counts": dict(counts),
        "missing_or_invalid": failures,
    }


def event_pages(tag, params, fetch):
    args = dict(
        params, tag_slug=tag, closed="false", limit=100, order="id", ascending="true"
    )
    seen = set()
    while True:
        data = fetch(GAMMA + "/events/keyset?" + urlencode(args))
        yield data["events"]
        cursor = data.get("next_cursor")
        if not cursor:
            return
        if cursor in seen:
            raise ValueError("repeating Gamma cursor")
        seen.add(cursor)
        args["after_cursor"] = cursor
