"""Read-only, offline analysis of the winning YES token in a recorded release.

market_text() is for the daily result row, bucket_report() lists every bucket,
settlement_complete() says whether all requested events have a verified winner.
For example: python -m latency.market_report result.json --gamma-json event.json
"""
import argparse
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from functools import lru_cache
import json
from pathlib import Path


@lru_cache(maxsize=1)
def independent_events():
    events = {}
    folder = Path(__file__).resolve().parent / "mapping"
    for name in ("jolts", "employment", "fomc", "cpi"):
        data = json.loads((folder / (name + ".json")).read_text())
        for event in data["events"]:
            events[event["slug"]] = event
    return events


def pair(value, outcomes):
    value = json.loads(value) if isinstance(value, str) else value
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError("invalid binary pair")
    return dict(zip(outcomes, value, strict=True))


def numeric_id(value):
    if not isinstance(value, (str, int)) or isinstance(value, bool):
        raise ValueError("invalid market identifier")
    value = str(value)
    if not value.isascii() or not value.isdecimal():
        raise ValueError("invalid market identifier")
    return value


def gamma_winner(event, snapshot):
    """Return the unique settled winning ID, or None on incomplete or conflicting data."""
    if not isinstance(snapshot, dict) or snapshot.get("slug") != event["slug"]:
        return None
    known = {m["market_id"]: m for m in event["markets"]}
    if str(snapshot.get("id")) != str(event["event_id"]):
        return None
    # A multi-bucket event can be marked open while individual markets have closed.
    # Require each constituent market's own settlement and binary terminal prices.
    seen_ids, seen_conditions, seen_tokens, winners = set(), set(), set(), []
    try:
        for row in snapshot["markets"]:
            mid = numeric_id(row["id"])
            condition = row["conditionId"]
            if not condition or condition in seen_conditions or mid in seen_ids:
                return None
            if row.get("closed") is not True or row.get("umaResolutionStatus") not in (None, "", "resolved"):
                return None
            outcomes = row["outcomes"]
            outcomes = json.loads(outcomes) if isinstance(outcomes, str) else outcomes
            if not isinstance(outcomes, list) or len(outcomes) != 2 or set(outcomes) != {"Yes", "No"}:
                return None
            ids = pair(row["clobTokenIds"], outcomes)
            token_ids = {numeric_id(ids["Yes"]), numeric_id(ids["No"])}
            if len(token_ids) != 2 or token_ids & seen_tokens:
                return None
            prices = pair(row["outcomePrices"], outcomes)
            yes, no = (Decimal(str(prices[s])) for s in ("Yes", "No"))
            if not yes.is_finite() or not no.is_finite() or {yes, no} != {0, 1}:
                return None
            if mid in known:
                m = known[mid]
                if (condition != (m.get("condition_id") or m["conditionId"])
                        or ids != {"Yes": m["yes_token"], "No": m["no_token"]}):
                    return None
            elif yes != 0:
                return None
            if yes == 1:
                winners.append(mid)
            seen_ids.add(mid)
            seen_conditions.add(condition)
            seen_tokens.update(token_ids)
    except (KeyError, AttributeError, ValueError, TypeError, InvalidOperation):
        return None
    if known.keys() <= seen_ids and len(winners) == 1:
        return winners[0]
    return None


def observations(market, event):
    """Match both stored tokens to their audited outcome, condition, event and market."""
    records = market.get("tokens", {})
    result = {}
    for bucket in event["markets"]:
        mid = bucket["market_id"]
        expected_condition = bucket.get("condition_id") or bucket["conditionId"]
        for outcome in ("Yes", "No"):
            row = records.get(bucket[outcome.lower() + "_token"])
            if (not isinstance(row, dict) or row.get("event_slug") != event["slug"]
                    or row.get("outcome") != outcome or row.get("market_id") != mid
                    or row.get("condition_id") != expected_condition):
                break
        else:
            result[mid] = {s: records[bucket[s.lower() + "_token"]] for s in ("Yes", "No")}
    return result


def requested_slugs(market):
    slugs = market.get("event_slugs") or []
    if isinstance(slugs, str):
        slugs = [slugs]
    observed = [row["event_slug"] for row in market.get("tokens", {}).values()
                if isinstance(row, dict) and row.get("event_slug")]
    return list(dict.fromkeys([*slugs, *observed]))


def settlement_complete(market, settlements):
    """True only if all covered groups independently match settled Gamma results."""
    slugs = requested_slugs(market)
    known = independent_events()
    return bool(slugs) and all(
        slug in known and gamma_winner(known[slug], (settlements or {}).get(slug)) is not None
        for slug in slugs
    )


MISSING = {
    "no_pre_release_quote": "нет исходной цены перед T",
    "no_post_release_quote": "нет подтверждённой цены после T",
    "incomplete_coverage": "пропуск записи",
    "no_price_change_observed": "изменений не наблюдалось",
    "no_trade_observed": "покупок по исходной цене не наблюдалось",
}


def utc_ms(value):
    """ISO UTC with millisecond precision; leave a missing exchange stamp unknown."""
    try:
        stamp = Decimal(str(value))
        if not stamp.is_finite() or not 0 <= stamp <= 253402300799999 or stamp != stamp.to_integral_value():
            return "нет метки"
        seconds, millis = divmod(int(stamp), 1000)
        when = datetime.fromtimestamp(seconds, timezone.utc)
        return f"{when:%Y-%m-%dT%H:%M:%S}.{millis:03d}Z"
    except (InvalidOperation, ValueError, OverflowError, OSError):
        return "нет метки"


def clocks(mark):
    return f"приём {utc_ms(mark.get('received_ms'))}, биржа {utc_ms(mark.get('exchange_ms'))}"


def mark_text(row, key, status):
    mark = row.get(key)
    if not isinstance(mark, dict):
        return MISSING.get(row.get(status), "недостаточно данных")
    ms = mark.get("relative_ms")
    if type(ms) is not int or ms < 0:
        return "неизвестно время приёма"
    details = f"+{ms} мс"
    if mark.get("coverage") != "continuous":
        bounds = mark.get("possible_first_relative_ms")
        if (isinstance(bounds, list) and len(bounds) == 2 and type(bounds[0]) is int
                and 0 <= bounds[0] <= ms and bounds[1] == ms):
            reason = "пропуск" if mark.get("coverage") == "gap_before_or_at_receipt" else "неполные данные"
            details += f" ({reason}, возможно от +{bounds[0]} мс)"
        else:
            details += " (неполная запись)"
    if key == "first_old_ask_trade":
        old_ask = (row.get("baseline", {}).get("ask") or {}).get("price")
        try:
            price = Decimal(str(mark["price"]))
            size = Decimal(str(mark["size"]))
            exchange = Decimal(str(mark["exchange_ms"])) - (mark["received_ms"] - ms)
            if (mark.get("side") != "BUY" or not all(v.is_finite() for v in (price, size, exchange))
                    or exchange < 0 or size <= 0 or price != Decimal(str(old_ask))):
                return "цена исходной покупки не подтверждена"
        except (InvalidOperation, KeyError, TypeError, ValueError):
            return "цена исходной покупки не подтверждена"
        return f"{details} по {price} (размер {size}, биржа +{exchange} мс), {clocks(mark)}"
    old = mark.get("from_price")
    price = mark.get("price")
    if old is None:
        old = "пусто"
    if price is None:
        price = "пусто"
    return f"{details} ({old} → {price}), {clocks(mark)}"


def protocol_print(rows):
    """Earliest received qualifying trade across both complementary tokens.

    Each receipt time belongs to this Mac. The independently supplied CLOB
    timestamp is shown alongside it. Neither is a block or order-match clock.
    """
    prints = []
    uncertain_from = []
    for side, row in rows.items():
        trade = row.get("first_protocol_trade")
        if not trade:
            continue
        try:
            ms = trade["relative_ms"]
            arrival = trade["received_ms"]
            if type(ms) is not int or type(arrival) is not int or ms < 0:
                raise ValueError("missing receipt time")
            start = arrival - ms
            exchange = Decimal(str(trade["exchange_ms"])) - start
            price = Decimal(str(trade["price"]))
            size = Decimal(str(trade["size"]))
            effective = price if side == "Yes" else 1 - price
            direction = "BUY" if side == "Yes" else "SELL"
            if (not all(n.is_finite() for n in (exchange, price, size))
                    or trade["side"] != direction or not 0 <= price <= 1 or size <= 0
                    or effective >= Decimal(".95") or exchange < 0
                    or effective != Decimal(str(trade["effective_yes_price"]))):
                raise ValueError("unexpected trade")
            prints.append((side, trade, start, exchange, effective, size))
        except (KeyError, ValueError, TypeError, InvalidOperation):
            uncertain_from.append(0)
    if not prints:
        if not uncertain_from and all(r.get("protocol_trade_status") == "no_trade_observed" for r in rows.values()):
            return "подходящих сделок не наблюдалось"
        return "недостаточно данных"
    side, trade, start, exchange, effective, size = min(
        prints, key=lambda item: (item[1]["received_ms"], item[1].get("monotonic_ns", 0))
    )
    end, ms = trade["received_ms"], trade["relative_ms"]
    for row in rows.values():
        for lo, hi in row.get("coverage_gaps_ms", []):
            if hi > start and lo <= end:
                uncertain_from.append(max(0, lo - start))
        unknown = row.get("first_unclassified_protocol_trade")
        if unknown and 0 <= unknown["relative_ms"] <= ms:
            uncertain_from.append(unknown["relative_ms"])
        mark = row.get("first_protocol_trade") or {}
        if mark and mark.get("coverage") != "continuous":
            lower = (mark.get("possible_first_relative_ms") or [0])[0]
            if 0 <= lower <= ms:
                uncertain_from.append(lower)
        if not mark and not unknown and not row.get("coverage_gaps_ms") and row.get("protocol_trade_status") != "no_trade_observed":
            uncertain_from.append(0)
    quality = f", возможно от +{min(uncertain_from)} мс из-за неполной записи" if uncertain_from else ""
    return (f"приём +{ms} мс, биржа +{exchange} мс, {trade['side']} {side.upper()}, "
            f"экв. YES {effective}, размер {size}{quality}, цена {trade['price']}, {clocks(trade)}")


def volume_10s(rows):
    """Separate the directions: the public messages have no unique execution ID."""
    parts = []
    for outcome, direction in (("Yes", "BUY YES"), ("No", "SELL NO")):
        reading = rows[outcome].get("protocol_volume_10s")
        if not isinstance(reading, dict):
            parts.append(f"{direction} — данных нет")
            continue
        try:
            count, repeats, unknown = (reading[k] for k in ("messages", "repeat_signatures", "unclassified_messages"))
            shares = Decimal(str(reading["raw_shares"]))
            cost = Decimal(str(reading["raw_effective_yes_usd"]))
            if (not all(type(n) is int and n >= 0 for n in (count, repeats, unknown))
                    or not all(v.is_finite() and v >= 0 for v in (shares, cost))
                    or (count == 0) != (shares == 0) or cost > shares):
                raise ValueError("invalid volume")
        except (KeyError, TypeError, ValueError, InvalidOperation):
            parts.append(f"{direction} — данных нет")
            continue
        text = f"{direction} — {shares} акций, {cost} USD по экв. цене YES ({count} сообщ.)"
        if reading.get("coverage") != "continuous":
            text += ", неполная запись"
        if unknown:
            text += f", неопределённых сообщений {unknown}"
        if repeats:
            text += f", совпадений времени, цены и размера {repeats}"
        parts.append(text)
    return " / ".join(parts) + ". Общий уникальный объём не установлен."


def subscription_note(market):
    """Report planned opening and send separately from subsequent quote timings."""
    if "startup_late_ms" not in market:
        return ""
    subscriptions = market.get("subscriptions") or []
    if not subscriptions:
        return "Отправка подписки не зафиксирована."
    first = subscriptions[0]
    lateness = market["startup_late_ms"]
    times = f"Подписка запланирована на {utc_ms(first.get('planned_ms'))}, отправка {utc_ms(first.get('sent_ms'))}"
    if type(lateness) is not int:
        return times + ". Смещение старта неизвестно."
    if lateness > 2000:
        return times + f", опоздание старта {lateness} мс. До подписки рынок не наблюдался."
    return times + f", смещение {lateness:+d} мс."


def evidence(rows):
    if rows is None:
        return "нет записи с подтверждёнными идентификаторами обоих токенов"
    yes = rows["Yes"]
    return ", ".join((
        "bid " + mark_text(yes, "first_moved_bid", "bid_status"),
        "ask " + mark_text(yes, "first_moved_ask", "ask_status"),
        "BUY по дорелизному ask " + mark_text(yes, "first_old_ask_trade", "old_ask_trade_status"),
        "сделка по экв. цене YES < 0.95 — " + protocol_print(rows),
        "за первые 10 с по часам биржи " + volume_10s(rows),
    ))


def reports(market, settlements=None, published=None, source=None, detailed=False):
    known = independent_events()
    if published and not source:
        raise ValueError("published market IDs require a source")
    if source and ("\n" in source or "\r" in source or "|" in source):
        raise ValueError("invalid source annotation")
    events = requested_slugs(market)
    result = []
    if not events:
        return ["Нет записанных корзин. Статус захвата " + str(market.get("status", "неизвестен"))]
    market_groups = {b["market_id"]: s for s in events if s in known for b in known[s]["markets"]}
    per_group = {}
    for mid in published or ():
        if mid not in market_groups or market_groups[mid] in per_group:
            raise ValueError("expected one published market ID per covered event")
        per_group[market_groups[mid]] = mid
    for slug in events:
        if detailed and result:
            result.append("")
        event = known.get(slug)
        if not event:
            result.append("Неизвестное событие — нет проверенной карты")
            continue
        rows = observations(market, event)
        settled = gamma_winner(event, (settlements or {}).get(slug))
        announced = per_group.get(slug)
        chosen = settled or announced
        prefix = f"{slug} — "
        if chosen:
            bucket = next(b for b in event["markets"] if b["market_id"] == chosen)
            origin = "расчёт Gamma" if settled else "по предоставленной публикации " + source + ", расчёт Gamma ожидается"
            if settled and announced and settled != announced:
                origin += f", расхождение с публикацией {source} (рынок {announced})"
            result.append(prefix + f"{bucket['label']} (YES {chosen}, {origin}), " + evidence(rows.get(chosen)))
        else:
            result.append(prefix + f"победитель ожидает подтверждения, сопоставлены ID токенов "
                          f"для {len(rows)} из {len(event['markets'])} корзин")
        if detailed:
            result.append("")
            for b in event["markets"]:
                pair_rows = rows.get(b["market_id"])
                prefix = ""
                if pair_rows:
                    baseline = pair_rows["Yes"].get("baseline", {})
                    if baseline:
                        old = [(baseline.get(side) or {}).get("price") for side in ("bid", "ask")]
                        prefix = f"до T bid {old[0] or 'пусто'}, ask {old[1] or 'пусто'}, "
                result.append(f"- {b['label']} (YES рынка {b['market_id']}) — " + prefix + evidence(pair_rows))
    startup = subscription_note(market)
    if startup:
        result.append(startup)
    return result


def market_text(market, settlements=None):
    """One cell for results.md, with a separate winner for each provided indicator."""
    return " / ".join(reports(market, settlements))


def bucket_report(market, settlements=None, *, published=None, source=None):
    """Markdown evidence for every known YES bucket, including when the winner is pending."""
    return "\n".join(reports(market, settlements, published, source, detailed=True)) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path, help="result.json or raw market summary")
    parser.add_argument("--gamma-json", type=Path, action="append", default=[], help="saved Gamma event JSON")
    parser.add_argument("--published-market", action="append", help="manually verified market ID from a publication")
    parser.add_argument("--source", help="reference for --published-market (e.g. dated project journal entry)")
    args = parser.parse_args()
    data = json.loads(args.capture.read_text())
    market = data.get("sides", {}).get("market", data)
    snapshots = {}
    for path in args.gamma_json:
        event = json.loads(path.read_text())
        if event["slug"] in snapshots:
            parser.error("multiple snapshots for the same event")
        snapshots[event["slug"]] = event
    try:
        print(bucket_report(market, snapshots, published=args.published_market, source=args.source), end="")
    except ValueError as err:
        parser.error(str(err))


if __name__ == "__main__":
    main()
