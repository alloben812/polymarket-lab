"""2215Z extension. Compare two local receive clocks, preserving uncertainty and censored events."""

from collections import Counter, defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from statistics import median, quantiles

WINDOW = 60_000
EARLY = 3_000


def missing(quality, **extra):
    return dict(quality=quality, received_ms=None, lag_ms=None, **extra)


def bbo(value):
    return None if value is None or value in (0, 1) else value


class Tape:
    """A compact, ordered public BBO/print stream for tokens bound before their facts."""

    def __init__(self, tokens):
        self.rows = {t: [] for t in tokens}
        self.books = {}
        self.previous = {}
        self.confirmed = 0
        self.clock_reversal = False
        self.last_wall = None

    def accept(self, row):
        ts, kind = row["ms"], row["t"]
        if self.last_wall is not None and ts < self.last_wall:
            self.clock_reversal = True
        self.last_wall = ts
        if kind in ("gap", "segment"):
            since = row.get("uncertain_since", self.confirmed)
            at = (
                min(ts, since + 1)
                if kind == "gap" and type(since) is int and since
                else ts
            )
            for rows in self.rows.values():
                rows.append((at, "gap", None))
            self.books.clear()
            self.previous.clear()
            if kind == "segment":
                self.confirmed = ts
            return
        if kind in ("heartbeat", "market"):
            self.confirmed = ts
        if kind != "market":
            return
        e = row["e"]
        token = e["asset_id"]
        if token not in self.rows:
            return
        event = e["event_type"]
        if event == "last_trade_price":
            self.rows[token].append((ts, "print", e.get("side")))
            return
        if event not in ("book", "price_change", "best_bid_ask"):
            return
        # The exchange can send an authoritative BBO separately from the depth delta.
        # Never carry a stale reconstructed book across an authoritative disagreement.
        book = self.books.get(token)
        if event == "book":
            book = {
                s: {Decimal(x["price"]) for x in e[s] if Decimal(x["size"]) > 0}
                for s in ("bids", "asks")
            }
            self.books[token] = book
        if event == "price_change":
            for x in e["price_changes"]:
                if book is not None:
                    levels = book["bids" if x["side"] == "BUY" else "asks"]
                    price = Decimal(x["price"])
                    if Decimal(x["size"]) > 0:
                        levels.add(price)
                    else:
                        levels.discard(price)
            announcement = e["price_changes"][-1] if e["price_changes"] else {}
        else:
            announcement = e
        derived = (
            (max(book["bids"], default=None), min(book["asks"], default=None))
            if book is not None
            else None
        )
        if all(key in announcement for key in ("best_bid", "best_ask")):
            top = tuple(
                bbo(Decimal(announcement[key])) for key in ("best_bid", "best_ask")
            )
            if derived != top:
                self.books.pop(token, None)
        else:
            top = derived
        if (
            top is not None
            and top[0] is not None
            and top[1] is not None
            and top[0] >= top[1]
        ):
            top = None
        if top != self.previous.get(token, False):
            self.rows[token].append((ts, "quote", top))
            self.previous[token] = top


def anchor(m, f):
    at, src, old = f["received_ms"], f.get("source_ms"), f.get("previous_ms")
    if f.get("source_timing") == "binance_clock_bracket":
        b = f.get("source_time_bounds_ms")
        if (
            m.get("kind") == "binance"
            and f["source"] == "Binance Spot closed 1m candle"
            and f.get("final") is True
            and type(src) is int
            and src == m.get("end_ms")
            and src % 60000 == 0
            and isinstance(b, (list, tuple))
            and len(b) == 2
            and all(type(t) is int for t in b)
            and at - WINDOW <= b[0] <= b[1] <= at
        ):
            return "verified_clock", b[0], b[1]
        return "invalid_clock_bracket", None, None
    if type(src) is int and at - WINDOW <= src <= at:
        return "nominal_source_clock", src, src
    if type(old) is int and old < at:
        return "previous_source_reading", old, at
    return "missing_pre_event_anchor", None, None


def orient(top, reverse):
    if top is None or not reverse:
        return top
    b, a = top
    return (None if a is None else 1 - a, None if b is None else 1 - b)


def observe(m, f, tape, bound, end):
    basis, lo, hi = anchor(m, f)
    at = f["received_ms"]
    info = dict(
        anchor_basis=basis,
        anchor_bounds_ms=[lo, hi] if lo is not None else None,
        source_received_ms=at,
        window_end_ms=None,
        first_ask_withdrawal_before_quote_ms=None,
    )

    def stop(reason):
        return dict(info, quote=missing(reason), trade=missing(reason))

    if lo is None:
        return stop(basis)
    tokens = m.get("tokens") or {}
    direct = f["token"]
    others = set(tokens.values()) - {direct}
    if len(tokens) != 2 or len(others) != 1 or tokens.get(f["outcome"]) != direct:
        return stop("ambiguous_binary_binding")
    mirror = others.pop()
    if tape.clock_reversal:
        return stop("capture_clock_reversal")
    if bound <= at:
        return stop("overlapping_source_facts")
    if lo + WINDOW < at:
        return stop("source_interval_exceeds_60s")
    if tape.confirmed < at:
        return stop("capture_ends_before_source_receipt")
    limit = min(lo + WINDOW, bound - 1, end)
    info["window_end_ms"] = limit
    states = {}
    trusted = set()
    quote = trade = None
    initial = None

    def found(ts, token):
        return dict(
            quality="observed",
            received_ms=ts,
            lag_ms=at - ts,
            lag_bounds_ms=[at - ts - 1, at - ts + 1],
            leg="direct" if token == direct else "mirror",
        )

    # A gap backdated to the last heartbeat wins against a frame with the same millisecond.
    timeline = sorted(
        (
            (ts, k, v, token)
            for token in (direct, mirror)
            for ts, k, v in tape.rows[token]
            if ts <= limit
        ),
        key=lambda r: (r[0], r[1] != "gap"),
    )

    def baseline():
        d = states.get(direct)
        other = states.get(mirror)
        return d if d and None not in d and d == other else None

    for ts, kind, value, token in timeline:
        if quote is not None and trade is not None and ts != trade.get("received_ms"):
            break
        if ts < lo:
            if kind == "gap":
                states.clear()
                trusted.clear()
            else:
                trusted.add(token)
                if kind == "quote":
                    states[token] = orient(value, token == mirror)
            continue
        if initial is None:
            initial = baseline() or ()
            if not initial:
                quote = missing("missing_or_inconsistent_pre_event_bbo")
            if len(trusted) < 2:
                trade = missing("missing_pre_event_subscription")
        if kind == "gap":
            quote = quote or missing("market_feed_gap")
            trade = trade or missing("market_feed_gap")
        elif kind == "print":
            side = (
                ("toward" if (value == "BUY") == (token == direct) else "against")
                if value in ("BUY", "SELL")
                else "unknown"
            )
            if trade is None:
                trade = (
                    missing("print_inside_anchor_bounds")
                    if ts <= hi and basis == "verified_clock"
                    else {**found(ts, token), "aggressor": side}
                )
            elif trade["received_ms"] == ts and trade["aggressor"] != side:
                trade["aggressor"] = "ambiguous_same_ms"
        elif kind == "quote" and quote is None:
            new = orient(value, token == mirror)
            if new is None:
                quote = missing("unavailable_bbo")
            elif ts <= hi and basis == "verified_clock" and new != initial:
                quote = missing("bbo_changed_inside_anchor_bounds")
            else:
                old = states[token]
                if (
                    old[1] is not None
                    and new[1] is None
                    and info["first_ask_withdrawal_before_quote_ms"] is None
                ):
                    info["first_ask_withdrawal_before_quote_ms"] = ts
                if any(
                    p is not None and q is not None and q > p for p, q in zip(old, new)
                ):
                    quote = found(ts, token)
                    quote.update(
                        previous_bbo=[str(x) if x is not None else None for x in old],
                        new_bbo=[str(x) if x is not None else None for x in new],
                    )
                states[token] = new
    if initial is None:
        if not baseline():
            quote = missing("missing_or_inconsistent_pre_event_bbo")
        if len(trusted) < 2:
            trade = missing("missing_pre_event_subscription")
    observed_until = min(limit, tape.confirmed)
    reason = (
        "next_fact_cutoff"
        if bound - 1 < lo + WINDOW and bound - 1 <= observed_until
        else "capture_end"
        if observed_until < lo + WINDOW
        else "no_observation_within_60s"
    )
    return dict(
        info,
        quote=quote or missing(reason, clear_through_ms=observed_until),
        trade=trade or missing(reason, clear_through_ms=observed_until),
    )


def fact_id(f):
    return f["condition_id"], f["source"], f["key"]


def reductions(markets, facts, tape, end):
    by_cid = defaultdict(list)
    output = {}
    for f in facts:
        by_cid[f["condition_id"]].append(f)
    for cid, group in by_cid.items():
        group.sort(key=lambda f: f["received_ms"])
        times = Counter(f["received_ms"] for f in group)
        bound = end + 1
        for f in reversed(group):
            m = markets[(cid, f["source"])]
            cap = f["received_ms"] if times[f["received_ms"]] > 1 else bound
            output[fact_id(f)] = observe(m, f, tape, cap, end)
            _, lo, _ = anchor(m, f)
            bound = min(bound, lo if lo is not None else f["received_ms"])
    return output


def event_rows(facts):
    groups = defaultdict(dict)
    for f in facts:
        key = (
            f["family"],
            f["source"],
            f["independent"],
            f["event"],
            f.get("moment", f["key"]),
        )
        groups[key].setdefault(fact_id(f), f)
    out = []
    for (family, src, ind, event, moment), group in sorted(groups.items()):
        facts = list(group.values())
        stamps = {f["received_ms"] for f in facts}
        evidence = [f.get("first_reaction") or {} for f in facts]
        bases = {
            e.get("anchor_basis", "unavailable_in_legacy_reduction") for e in evidence
        }
        anchors = {tuple(e.get("anchor_bounds_ms") or ()) for e in evidence}
        one_time = len(stamps) == 1
        row = dict(
            family=family,
            source=src,
            independent=ind,
            event=event,
            moment=moment,
            contracts=len(facts),
            received_ms=next(iter(stamps)) if one_time else None,
            basis=next(iter(bases)) if len(bases) == 1 else "mixed_anchor_basis",
        )
        for kind in ("quote", "trade"):
            measures = [
                e.get(kind, missing("unavailable_in_legacy_reduction"))
                for e in evidence
            ]
            found = [m for m in measures if m["received_ms"] is not None]
            first = min((m["received_ms"] for m in found), default=None)
            problems = Counter(
                m["quality"]
                for m in measures
                if m["received_ms"] is None
                and (first is None or m.get("clear_through_ms", -1) < first)
            )
            if problems or not one_time or len(bases) > 1 or len(anchors) > 1:
                outcome = missing(
                    "unresolved_contracts"
                    if problems
                    else "ambiguous_source_receipt_or_basis",
                    reasons=dict(problems),
                )
            else:
                ties = [m for m in found if m["received_ms"] == first]
                outcome = ties[0].copy()
                if kind == "trade":
                    sides = {r["aggressor"] for r in ties}
                    outcome["aggressor"] = (
                        next(iter(sides)) if len(sides) == 1 else "ambiguous_same_ms"
                    )
            row[kind] = outcome
        out.append(row)
    return out


def coverage_counts(facts):
    rows = event_rows(facts)
    totals = dict(fact_rows=len(facts), source_moments=len(rows))
    for k in ("quote", "trade"):
        known = [r for r in rows if r[k]["lag_ms"] is not None]
        totals[k] = dict(
            observed=len(known),
            verified=sum(r["basis"] == "verified_clock" for r in known),
            missing=len(rows) - len(known),
        )
    return totals


def distributions(rows, kind):
    groups = defaultdict(list)
    for r in rows:
        groups[r["event"]].append(r[kind]["lag_ms"])
    values = []
    for v in groups.values():
        known = [x / 1000 for x in v if x is not None]
        if known:
            values.append(median(known))
    q = quantiles(values, n=4, method="inclusive") if len(values) > 1 else values * 3
    measured = sum(r[kind]["lag_ms"] is not None for r in rows)
    return dict(
        moments=len(rows),
        measured_moments=measured,
        missing_moments=len(rows) - measured,
        events=len(groups),
        measured_events=len(values),
        q25=q[0] if q else None,
        median=median(values) if values else None,
        q75=q[-1] if q else None,
        early_events=sum(v + 0.001 <= -EARLY / 1000 for v in values),
    )


def markdown(facts, active_groups):
    rows = event_rows(facts)
    lines = [
        "",
        "## Получение источника относительно первой котировки и первой сделки",
        "",
        "Разность в секундах равна времени получения источника на Mac минус время получения сообщения рынка. "
        "Отрицательное значение означает, что источник пришёл раньше. Окно — от нижней границы факта до 60 с, "
        "следующего факта или конца непрерывной записи. Для котировки нужен согласованный исходный bid/ask двух токенов. "
        "Первый числовой рост bid или ask отсчитывается от предыдущей котировки той же стороны, включая зеркальный токен. Снятие последнего ask само по себе не даёт нового значения цены.",
        "",
        "Первая сделка — первое наблюдавшееся сообщение о сделке в этом интервале на любом из двух токенов. "
        "Публикуем направление тейкера относительно исхода. Наблюдаемая близость по времени не устанавливает причину сделки. "
        "Номинальные часы и интервал опроса показаны как диагностика. При проверенных границах движение или сделка "
        "внутри неопределённой границы цензурируются. В исторических свёртках без обеих лент время неизвестно.",
        "",
        "Единица строки — момент источника внутри события. Из нескольких зарегистрированных контрактов берётся "
        "самая ранняя отметка, только если остальные не могли дать более раннюю. В распределении каждая игра или рынок-событие "
        "имеет один голос (медиана его измеренных моментов). Порог «несколько секунд» здесь — 3 с с запасом 1 мс на округление.",
        "",
        "| Семейство / источник | Привязка | Сравнение | Моменты известны / всего | Неизвестно | События с измерением / всего | p25 / медиана / p75, с | Источник раньше ≥3 с, n/N (%) |",
        "|---|---|---|---:|---:|---:|---|---:|",
    ]
    labels = {
        "verified_clock": "проверенные часы",
        "previous_source_reading": "от старого показания, диагностика",
        "nominal_source_clock": "номинальное время, диагностика",
        "unavailable_in_legacy_reduction": "старая свёртка",
    }

    def cell(v):
        return str(v).replace("|", "&#124;").replace("\n", " ")

    def line(*cells):
        lines.append("| " + " | ".join(cell(x) for x in cells) + " |")

    grouped = defaultdict(list)
    for r in rows:
        grouped[(r["family"], r["source"], r["independent"], r["basis"])].append(r)
    for g in sorted(active_groups):
        if not any(k[:3] == g for k in grouped):
            grouped[(*g, "без событий")] = []
    for (family, src, ind, basis), group in sorted(grouped.items()):
        for k, label in (("quote", "котировка"), ("trade", "сделка")):
            d = distributions(group, k)
            n = d["measured_events"]
            stats = (
                " / ".join(f"{d[key]:+.3f}" for key in ("q25", "median", "q75"))
                if n
                else "—"
            )
            num = d["early_events"]
            line(
                f"{family} / {src} ({'независимый' if ind else 'зависимый'})",
                labels.get(basis, basis),
                label,
                f"{d['measured_moments']}/{d['moments']}",
                d["missing_moments"],
                f"{n}/{d['events']}",
                stats,
                f"{num}/{n} ({100 * num / n:.1f}%)" if n else "0/0 (—)",
            )
    lines.extend(
        [
            "",
            "| Семейство / источник | Все моменты | Котировки проверены / только диагностика / нет | Сделки проверены / только диагностика / нет |",
            "|---|---:|---:|---:|",
        ]
    )
    families = defaultdict(list)
    for (family, src, ind, basis), records in grouped.items():
        families[(family, src, ind)].extend(records)
    for (family, src, ind), records in sorted(families.items()):
        counts = []
        for kind in ("quote", "trade"):
            known = [r for r in records if r[kind]["received_ms"] is not None]
            primary = sum(r["basis"] == "verified_clock" for r in known)
            counts.append(
                f"{primary} / {len(known) - primary} / {len(records) - len(known)}"
            )
        line(f"{family} / {src}", len(records), *counts)
    lines.extend(
        [
            "",
            "| Событие · момент | Источник | Контрактов | Получение источника, UTC | Котировка, с | Сделка, с | Сторона тейкера |",
            "|---|---|---:|---|---:|---:|---|",
        ]
    )

    def delta(m):
        if m["lag_ms"] is not None:
            return f"{m['lag_ms'] / 1000:+.3f}"
        return (
            ", ".join(f"{k} ×{n}" for k, n in sorted(m.get("reasons", {}).items()))
            or m["quality"]
        )

    for r in rows:
        at = r["received_ms"]
        line(
            f"{r['event']} · {r['moment']}",
            r["source"],
            r["contracts"],
            datetime.fromtimestamp(at / 1000, UTC).isoformat(timespec="milliseconds")
            if at is not None
            else "—",
            delta(r["quote"]),
            delta(r["trade"]),
            {
                "toward": "к исходу",
                "against": "против исхода",
                "unknown": "неизвестна",
                "ambiguous_same_ms": "разные в одну мс",
            }.get(r["trade"].get("aggressor"), "—"),
        )
    return lines
