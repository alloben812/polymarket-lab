"""C-13 offline half-band quotes, competition and hourly portfolio from sealed C-12 books."""

from collections import Counter
from datetime import datetime
from decimal import Decimal
from math import ceil, floor, isfinite

from .capture import records
from .formula import SCALE, levels, maker_score
from .protocol_report import classify, multi_rate

DAY_MS = 86_400_000
UNKNOWN_SCORE = dict(
    own=None,
    competitor=None,
    share=None,
    adjusted_mid=None,
    yes_inside=None,
    no_inside=None,
)


def _positive(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if isfinite(value) and value > 0 else None


def _timestamp_ms(value):
    if not isinstance(value, str):
        return None
    try:
        t = datetime.fromisoformat(value)
        return int(t.timestamp() * 1000) if t.tzinfo else None
    except ValueError:
        return None


def _score(bids, asks, abb, aba, size, band, bid, ask, quoted_size=None):
    # Bid/ask are our active YES bid and YES-equivalent ask, in integer-price units.
    own_size = size if quoted_size is None else quoted_size
    # A previous order can outlive a change in the minimum. For the adjusted
    # midpoint a price level qualifies on its combined depth; our order
    # itself can earn a reward only if its remaining size meets the minimum.
    bid_level = bid if bid is not None and own_size + bids.get(bid, 0) >= size else None
    ask_level = ask if ask is not None and own_size + asks.get(ask, 0) >= size else None
    bb = max((p for p in (abb, bid_level) if p is not None), default=None)
    ba = min((p for p in (aba, ask_level) if p is not None), default=None)
    if bb is None or ba is None:
        missing = UNKNOWN_SCORE.copy()
        if own_size < size:
            missing.update(own=0.0, share=0.0)
        return missing
    mid = (bb + ba) / 2
    central = 0.1 * SCALE <= mid <= 0.9 * SCALE

    def side(depth, buy):
        return sum(
            q * (1 - gap / band) ** 2
            for p, q in depth.items()
            if q >= size and 0 <= (gap := mid - p if buy else p - mid) < band
        )

    q1, q2 = side(bids, True), side(asks, False)
    comp = min(q1, q2) + (abs(q1 - q2) / 3 if central else 0)
    y = bid is not None and bid < ba and 0 <= mid - bid < band
    n = ask is not None and ask > bb and 0 <= ask - mid < band
    own = maker_score(
        own_size * (1 - (mid - bid) / band) ** 2 if y and own_size >= size else 0,
        own_size * (1 - (ask - mid) / band) ** 2 if n and own_size >= size else 0,
        central,
    )
    return dict(
        own=own,
        competitor=comp,
        share=own / (own + comp) if own else 0.0,
        adjusted_mid=mid / SCALE,
        yes_inside=y,
        no_inside=n,
    )


def _qualified(bids, asks, size):
    return (
        max((p for p, q in bids.items() if q >= size), default=None),
        min((p for p, q in asks.items() if q >= size), default=None),
    )


def score_resting(
    yes_book,
    size,
    band_cents,
    yes_bid,
    no_bid,
    yes_live=True,
    no_live=True,
    *,
    quoted_size=None,
):
    """Score only the supplied extant sides in the observed book; unavailable depths stay unknown."""
    size, band = _positive(size), _positive(band_cents)
    if quoted_size is not None:
        quoted_size = _positive(quoted_size)
        if quoted_size is None:
            return UNKNOWN_SCORE.copy()
    if size is None or band is None or band > 100:
        return UNKNOWN_SCORE.copy()
    try:
        bids, asks = levels(yes_book, "bids"), levels(yes_book, "asks")
        if max(bids) >= min(asks):
            return UNKNOWN_SCORE.copy()
        y = round(float(yes_bid) * SCALE) if yes_live else None
        n = SCALE - round(float(no_bid) * SCALE) if no_live else None
        if any(p is not None and not 0 < p < SCALE for p in (y, n)):
            return UNKNOWN_SCORE.copy()
        return _score(
            bids,
            asks,
            *_qualified(bids, asks, size),
            size,
            band * (SCALE / 100),
            y,
            n,
            quoted_size,
        )
    except (KeyError, ValueError, TypeError, OverflowError):
        return UNKNOWN_SCORE.copy()


def _depth(row, yes, no):
    bids, asks = levels(yes, "bids"), levels(yes, "asks")
    bb, ba = max(bids), min(asks)
    tick = round(float(yes["tick_size"]) * SCALE)
    if (
        bb >= ba
        or not 0 < tick < SCALE
        or bb % tick
        or ba % tick
        or round(float(no["tick_size"]) * SCALE) != tick
    ):
        return "invalid_tick_or_book"
    if max(levels(no, "bids")) != SCALE - ba or min(levels(no, "asks")) != SCALE - bb:
        return "mirror_mismatch"
    row["mid"] = (bb + ba) / (2 * SCALE)
    size, band = row["size"], row["band_cents"]
    if size is None or band is None or band > 100:
        return "unknown_parameters"
    v = band * (SCALE / 100)
    abb, aba = _qualified(bids, asks, size)
    if abb is None or aba is None:
        return "missing_size_qualified_side"
    row["public_spread_micros"] = aba - abb
    obs = _score(bids, asks, abb, aba, size, v, None, None)
    row["observed_competitor"] = obs["competitor"]
    mid = (abb + aba) / 2
    qb = floor((mid - v / 2) / tick + 1e-9) * tick
    qa = ceil((mid + v / 2) / tick - 1e-9) * tick
    if not (tick <= qb < ba and bb < qa <= SCALE - tick):
        return "crossing_or_outside_ticks"
    pair = _score(bids, asks, abb, aba, size, v, qb, qa)
    row.update({k: pair[k] for k in ("own", "competitor", "share", "adjusted_mid")})
    row.update(
        yes_bid=qb / SCALE,
        no_bid=(SCALE - qa) / SCALE,
        collateral=float(Decimal(str(size)) * Decimal(qb + SCALE - qa) / SCALE),
    )
    # Only side eligibility is needed here; its midpoint includes just that side.
    my = (max(abb, qb) + aba) / 2
    mn = (abb + min(aba, qa)) / 2
    row.update(
        yes_only_inside=qb < aba and 0 <= my - qb < v,
        no_only_inside=qa > abb and 0 <= qa - mn < v,
    )
    if not pair["yes_inside"] or not pair["no_inside"]:
        return "outside_band"
    row["rank_score"] = row["rate"] * pair["share"] / row["collateral"]
    return None


def _metadata(path, tick, asof_ms, *, families=False):
    current, multi, meta = {}, {}, {}
    bad = set()
    end = None

    def put(store, cid, spec):
        if cid in store and store[cid] != spec:
            bad.add(cid)
        store[cid] = spec

    date_tick = asof_ms // 60000
    same_day = date_tick // 1440 == tick // 1440
    with records(path, skip_books=True) as rows:
        for r in rows:
            kind = r["type"]
            if r.get("received_ms", 0) > asof_ms:
                raise ValueError("snapshot not available at decision time")
            if kind == "current":
                for x in r["configs"]:
                    rate = (
                        x["total_daily_rate"]
                        if same_day
                        else multi_rate(
                            {**x, "rewards_config": x.get("rewards_config", [])},
                            date_tick,
                        )
                    )
                    put(
                        current,
                        x["condition_id"],
                        (
                            float(rate),
                            _positive(x["rewards_min_size"]),
                            _positive(x["rewards_max_spread"]),
                        ),
                    )
            elif kind == "multi":
                for x in r["markets"]:
                    cid = x["condition_id"]
                    put(
                        multi,
                        cid,
                        (
                            multi_rate(x, date_tick),
                            _positive(x["rewards_min_size"]),
                            _positive(x["rewards_max_spread"]),
                        ),
                    )
                    m = meta.setdefault(cid, {})
                    m.setdefault("slug", x.get("market_slug"))
                    m.setdefault("endDate", x.get("end_date"))
                    m.setdefault("tokens", [a["token_id"] for a in x["tokens"]])
                    m.setdefault("outcomes", [a["outcome"] for a in x["tokens"]])
            elif kind in ("gamma", "fallback"):
                for x in r["markets"]:
                    cid = x["conditionId"]
                    m = meta.setdefault(cid, {})
                    if m.get("tokens") and set(m["tokens"]) != set(x.get("tokens", [])):
                        bad.add(cid)
                    if (
                        m.get("tokens")
                        and x.get("tokens")
                        and m.get("outcomes")
                        and x.get("outcomes")
                    ):
                        old_map = dict(
                            zip(m["tokens"], (str(v).casefold() for v in m["outcomes"]))
                        )
                        new_map = dict(
                            zip(x["tokens"], (str(v).casefold() for v in x["outcomes"]))
                        )
                        if old_map != new_map:
                            bad.add(cid)
                    if families:
                        m["family"] = classify(x)
                    m.update(
                        {
                            k: x[k]
                            for k in (
                                "slug",
                                "endDate",
                                "createdAt",
                                "active",
                                "closed",
                                "acceptingOrders",
                                "enableOrderBook",
                                "tokens",
                                "outcomes",
                            )
                            if x.get(k) is not None
                        }
                    )
            elif kind == "end":
                if end is not None:
                    raise ValueError("duplicate end marker")
                end = r
    if (
        not end
        or end["minute"] != tick
        or end["finished_ms"] > asof_ms
        or end["finished_ms"] < tick * 60000
    ):
        raise ValueError("unsealed or late snapshot")
    bad.update(end.get("routing_conflict_cids", []))
    return current | multi, meta, bad, end


def _active(meta):
    flags = (
        meta.get("active"),
        meta.get("acceptingOrders"),
        meta.get("enableOrderBook"),
    )
    if meta.get("closed") is True or False in flags:
        return False
    if meta.get("closed") is False and all(x is True for x in flags):
        return True
    return None


def _breadth(markets):
    out = Counter()
    for r in markets.values():
        rate = r["rate"]
        out["listed"] += 1
        out["pool_usd_day"] += rate
        observed = r["observed_competitor"]
        if observed is None:
            out["unknown"] += 1
        else:
            out["scored"] += 1
            for key, ok in (("zero", observed == 0), ("lt10", observed < 10)):
                if ok:
                    out[key] += 1
                    out[key + "_pool_usd_day"] += rate
        if r["share"] is not None and r["own"] and r["pair_inside"]:
            out["half_scored"] += 1
            for key, ok in (
                ("half_zero", r["competitor"] == 0),
                ("half_lt10", r["competitor"] < 10),
            ):
                if ok:
                    out[key] += 1
                    out[key + "_pool_usd_day"] += rate
        out["eligible"] += r["eligible"]
    return {
        k: out[k]
        for k in (
            "listed",
            "pool_usd_day",
            "scored",
            "unknown",
            "zero",
            "zero_pool_usd_day",
            "lt10",
            "lt10_pool_usd_day",
            "half_scored",
            "half_zero",
            "half_zero_pool_usd_day",
            "half_lt10",
            "half_lt10_pool_usd_day",
            "eligible",
        )
    }


def read_snapshot(path, tick, asof_ms, watch=(), *, families=False):
    """Reduce a sealed minute received by the cutoff. Keep raw depth only for watched CIDs."""
    cfg, meta, bad, end = _metadata(path, tick, asof_ms, families=families)
    watch = set(watch)
    markets = {}
    for cid, (rate, size, band) in cfg.items():
        if not isfinite(rate) or rate <= 0:
            continue
        m = meta.get(cid, {})
        names = [str(v).lower() for v in m.get("outcomes", [])]
        tokens = list(m.get("tokens", []))
        if names == ["no", "yes"]:
            tokens.reverse()
        if len(tokens) != 2 or len(set(tokens)) != 2 or len(names) != 2:
            tokens = []
        markets[cid] = dict(
            cid=cid,
            slug=m.get("slug"),
            tokens=tokens,
            rate=rate,
            size=size,
            band_cents=band,
            end_ms=_timestamp_ms(m.get("endDate")),
            active=_active(m),
            closed=m.get("closed"),
            book_ms=None,
            book_first_ms=None,
            mid=None,
            yes_bid=None,
            no_bid=None,
            collateral=None,
            own=None,
            competitor=None,
            share=None,
            adjusted_mid=None,
            observed_competitor=None,
            rank_score=None,
            eligible=False,
            book_valid=False,
            pair_inside=False,
            yes_only_inside=False,
            no_only_inside=False,
            reason="source_conflict" if cid in bad else "missing_pair",
        )
        if cid not in bad and m.get("createdAt"):
            markets[cid]["created_ms"] = _timestamp_ms(m["createdAt"])
        if families:
            markets[cid]["family"] = m.get("family", "unknown-metadata")
    pending = {}
    with records(path) as rows:
        for r in rows:
            if r["type"] != "books":
                continue
            at = r["received_ms"]
            if at > asof_ms:
                raise ValueError("late book packet")
            for book in r["books"]:
                cid = book["market"]
                item = markets.get(cid)
                if not item or cid in bad or book["asset_id"] not in item["tokens"]:
                    continue
                pair = pending.setdefault(cid, {})
                if item["book_ms"] is not None or book["asset_id"] in pair:
                    bad.add(cid)
                    pending.pop(cid, None)
                    for key in (
                        "book_ms",
                        "book_first_ms",
                        "mid",
                        "yes_bid",
                        "no_bid",
                        "collateral",
                        "own",
                        "competitor",
                        "share",
                        "adjusted_mid",
                        "observed_competitor",
                        "rank_score",
                    ):
                        item[key] = None
                    item.pop("yes_book", None)
                    item.pop("no_book", None)
                    item.update(
                        book_valid=False,
                        pair_inside=False,
                        eligible=False,
                        yes_only_inside=False,
                        no_only_inside=False,
                        reason="duplicate_book",
                    )
                    continue
                pair[book["asset_id"]] = (at, book)
                if len(pair) != 2:
                    continue
                a, b = [pair[k] for k in item["tokens"]]
                del pending[cid]
                item["book_first_ms"] = min(a[0], b[0])
                item["book_ms"] = max(a[0], b[0])
                if cid in watch:
                    item.update(yes_book=a[1], no_book=b[1])
                try:
                    problem = _depth(item, a[1], b[1])
                except (KeyError, ValueError, TypeError, OverflowError):
                    problem = "invalid_depth"
                item["book_valid"] = item["mid"] is not None
                item["pair_inside"] = problem is None
                if problem:
                    item["reason"] = problem
                elif item["rate"] < 50:
                    item["reason"] = "rate_below_50"
                elif item["collateral"] > 50:
                    item["reason"] = "pair_above_50"
                elif item["active"] is not True:
                    item["reason"] = "market_inactive_or_unknown"
                elif item["end_ms"] is None or item["end_ms"] <= asof_ms + DAY_MS:
                    item["reason"] = "end_under_24h_or_unknown"
                else:
                    item.update(eligible=True, reason=None)
    current_complete = bool(end.get("universe_closed"))
    multi_complete = bool(end.get("multi_closed"))
    return dict(
        tick=tick,
        completed_ms=end["finished_ms"],
        asof_ms=asof_ms,
        previous_utc_day=tick // 1440 != asof_ms // DAY_MS,
        markets=markets,
        breadth=_breadth(markets),
        list_complete=current_complete and multi_complete,
        books_complete=bool(end.get("books_complete")),
        list_clean=current_complete
        and multi_complete
        and not end.get("repeated_ids")
        and not end.get("multi_repeated_ids"),
        current_complete=current_complete,
        multi_complete=multi_complete,
        repeated_current=end.get("repeated_ids"),
        repeated_multi=end.get("multi_repeated_ids"),
    )


def select_portfolio(snapshot, available_usd=200, max_markets=10, excluded=()):
    """Take up to ten affordable markets in descending reward per actual quoted collateral."""
    cash = Decimal(str(available_usd))
    limit = min(int(max_markets), 10)
    if not cash.is_finite() or cash < 0 or limit < 0:
        raise ValueError("invalid portfolio budget")
    cash = min(cash, Decimal(200))
    skip = set(excluded)
    eligible = [
        r
        for r in snapshot["markets"].values()
        if r["eligible"] and r["cid"] not in skip
    ]
    chosen = []
    for r in sorted(eligible, key=lambda r: (-r["rank_score"], r["cid"])):
        if len(chosen) >= limit:
            break
        cost = Decimal(str(r["collateral"]))
        if cost <= cash:
            chosen.append(r)
            cash -= cost
    return chosen
