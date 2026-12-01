"""Value open paper inventory against observed bids on its actual outcome token."""

from datetime import UTC, datetime
from math import fsum, isfinite

from pmlab.fees import market_rate, taker_fee
from .capture import records
from .formula import SCALE, levels
from .quoter import read
from .quoter_engine import MINUTE
from .quoter_probe import read_receipt, read_sample
from .quoter_selection import read_snapshot


def exit_books(root, end, watched):
    """Use sealed observations from the last report minute, with no prior-minute fallback."""
    tick = end - 1
    cutoff = end * MINUTE
    books = {}
    fees = {}
    path = root / "minutes" / f"{tick}.jsonl.zst"
    slot = read(root / "slots" / f"{tick}.json", {})
    if path.exists() and tick * MINUTE <= slot.get("finished_ms", 0) < cutoff:
        snap = read_snapshot(path, tick, slot["finished_ms"], watch=watched)
        for cid in watched:
            row = snap["markets"].get(cid, {})
            if "yes_book" in row and row["book_first_ms"] >= tick * MINUTE:
                books[cid] = dict(
                    yes_book=row["yes_book"],
                    no_book=row["no_book"],
                    # Earliest receipt of the pair bounds the age of either side.
                    first_ms=row["book_first_ms"],
                    book_ms=row["book_ms"],
                    valid=row["book_valid"],
                    source="minute_sweep",
                )
        with records(path, skip_books=True) as packets:
            for packet in packets:
                if packet["type"] != "gamma":
                    continue
                for row in packet["markets"]:
                    cid = row["conditionId"]
                    if cid in watched:
                        rate = market_rate(row)
                        if rate is not None and isfinite(rate) and 0 <= rate <= 1:
                            fees.setdefault(cid, set()).add(rate)
    home = root / "quoter"
    receipt = read_receipt(home, tick) or {}
    sealed = receipt.get("finished_ms")
    samples = (
        read_sample(home, tick)
        if sealed is not None and tick * MINUTE <= sealed < cutoff
        else {}
    )
    for cid, pair in samples.items():
        if (
            cid in watched
            and books.get(cid, {}).get("book_ms", -1) < pair["book_ms"] <= sealed
        ):
            books[cid] = dict(
                **pair, first_ms=pair["book_ms"], valid=True, source="half_minute_probe"
            )
    return books, {
        cid: next(iter(rates)) for cid, rates in fees.items() if len(rates) == 1
    }


def sweep(book, shares, fee_rate):
    """Consume displayed bid depth once in descending price order."""
    bids = levels(book, "bids") if book["bids"] else {}
    remaining = shares
    fills = []
    for key in sorted(bids, reverse=True):
        quantity = min(bids[key], remaining)
        price = key / SCALE
        fills.append(dict(price=price, shares=quantity))
        remaining -= quantity
        if remaining <= 1e-9:
            remaining = 0.0
            break
    shown = shares - remaining
    proceeds = fsum(level["price"] * level["shares"] for level in fills)
    fee = (
        fsum(taker_fee(level["shares"], level["price"], fee_rate) for level in fills)
        if fee_rate is not None
        else None
    )
    return dict(
        status="complete" if not remaining else "insufficient_bids",
        requested_shares=shares,
        priced_shares=shown,
        unpriced_shares=remaining,
        depth_used=fills,
        vwap=proceeds / shown if shown else None,
        priced_gross_proceeds_usd=proceeds,
        priced_taker_fee_usd=fee,
    )


def value_position(position, book, fee_rate, last_fill):
    cid = position["cid"]
    row = dict(
        cid=cid,
        cost_usd=position["cost_usd"],
        yes_shares=position["yes_shares"],
        no_shares=position["no_shares"],
        source=None,
        book_ms=None,
        first_ms=None,
        fee_rate=fee_rate,
        outcomes={},
        gross_proceeds_usd=None,
        gross_pnl_usd=None,
        taker_fee_usd=None,
        net_proceeds_usd=None,
        net_pnl_usd=None,
    )
    if position["uncertain"]:
        return dict(row, status="uncertain_position")
    if not book:
        return dict(row, status="missing_book")
    row.update(
        source=book["source"], book_ms=book["book_ms"], first_ms=book["first_ms"]
    )
    if last_fill is not None and book["first_ms"] <= last_fill:
        return dict(row, status="book_before_or_at_last_fill")
    for side in ("yes", "no"):
        quantity = position[side + "_shares"]
        if quantity <= 0:
            continue
        side_book = book[side + "_book"]
        # A returned empty bid ladder shows zero sellable shares. Other invalid
        # pairs (crossed, inconsistent outcomes, malformed prices) cannot be valued.
        if not book["valid"] and side_book.get("bids") != []:
            return dict(row, status="invalid_book")
        try:
            row["outcomes"][side] = sweep(side_book, quantity, fee_rate)
        except (TypeError, KeyError, ValueError, OverflowError):
            return dict(row, status="invalid_book")
    sides = row["outcomes"].values()
    if any(side["unpriced_shares"] for side in sides):
        return dict(row, status="insufficient_bids")
    gross = fsum(side["priced_gross_proceeds_usd"] for side in sides)
    pnl = gross - position["cost_usd"]
    fee = (
        fsum(side["priced_taker_fee_usd"] for side in sides)
        if fee_rate is not None
        else None
    )
    return dict(
        row,
        status="complete",
        gross_proceeds_usd=gross,
        gross_pnl_usd=pnl,
        taker_fee_usd=fee,
        net_proceeds_usd=gross - fee if fee is not None else None,
        net_pnl_usd=pnl - fee if fee is not None else None,
    )


def report_exit_depth(root, models, end_minute):
    """Return a separate closing valuation per model in build_report()['models']."""
    watched = {
        p["cid"]
        for model in models.values()
        for p in (model.get("open_inventory") or [])
    }
    books, fees = exit_books(root, end_minute, watched) if watched else ({}, {})
    out = {}
    for name, model in models.items():
        inventory = model.get("open_inventory")
        last_fills = {}
        for fill in model.get("fill_valuations", {}).get("current", []):
            cid = fill["cid"]
            last_fills[cid] = max(fill["fill_ms"], last_fills.get(cid, 0))
        positions = [
            value_position(
                p, books.get(p["cid"]), fees.get(p["cid"]), last_fills.get(p["cid"])
            )
            for p in inventory or []
        ]
        out[name] = dict(
            as_of_ms=end_minute * MINUTE,
            observation_window_ms=MINUTE,
            inventory_known=inventory is not None,
            positions=positions,
            fully_priced_positions=sum(p["status"] == "complete" for p in positions),
        )
        for k in (
            "gross_proceeds_usd",
            "gross_pnl_usd",
            "taker_fee_usd",
            "net_proceeds_usd",
            "net_pnl_usd",
        ):
            out[name][k] = (
                fsum(p[k] for p in positions)
                if inventory is not None and all(p[k] is not None for p in positions)
                else None
            )
    return out


def markdown(result):
    """Render the closing valuation with per-token depth and portfolio coverage."""

    def fmt(value, digits=2):
        return "н/д" if value is None else f"{value:.{digits}f}".replace(".", ",")

    statuses = {
        "complete": "объём покрыт",
        "insufficient_bids": "покупателей на весь объём нет",
        "missing_book": "нет стакана",
        "invalid_book": "несогласованный стакан",
        "uncertain_position": "остаток неизвестен",
        "book_before_or_at_last_fill": "стакан получен до исполнения или одновременно",
    }
    lines = [
        "### Выход из открытых позиций по стакану",
        "",
        "Для каждого купленного исхода использованы ближайшие по цене заявки покупателей "
        "из последнего доступного снимка в последнюю минуту периода. Средняя цена взвешена "
        "по доступному объёму. Комиссия считается по каждому уровню при известном на тот момент тарифе.",
        "",
        "| Счёт | Полностью оценено рынков | Выручка до комиссии, $ | Результат до комиссии, $ | Комиссия, $ | Выручка после комиссии, $ | Результат после комиссии, $ |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for name, account in result.items():
        count = (
            f"{account['fully_priced_positions']}/{len(account['positions'])}"
            if account["inventory_known"]
            else "н/д"
        )
        values = (
            account[k]
            for k in (
                "gross_proceeds_usd",
                "gross_pnl_usd",
                "taker_fee_usd",
                "net_proceeds_usd",
                "net_pnl_usd",
            )
        )
        lines.append(
            f"| {name} | {count} | " + " | ".join(fmt(v) for v in values) + " |"
        )
    lines.extend(
        [
            "",
            "| Счёт | Рынок | Исход | Долей в позиции | Долей с ценой выхода | Долей без оценки | Средняя цена выхода, $ | Время приёма стаканов, UTC | Покрытие |",
            "|---|---|---|---:|---:|---:|---:|---|---|",
        ]
    )
    for name, account in result.items():
        if not account["positions"]:
            reason = (
                "нет открытых позиций"
                if account["inventory_known"]
                else "остаток неизвестен"
            )
            lines.append(f"| {name} | — | — | — | — | — | — | — | {reason} |")
        for row in account["positions"]:
            moments = [
                datetime.fromtimestamp(t / 1000, UTC).strftime("%H:%M:%S.%f")[:-3]
                for t in dict.fromkeys((row["first_ms"], row["book_ms"]))
                if t is not None
            ]
            when = "–".join(moments) or "н/д"
            outcomes = [side for side in ("yes", "no") if row[side + "_shares"] > 0]
            for side in outcomes or [None]:
                quantity = row[side + "_shares"] if side else None
                if row["status"] == "uncertain_position":
                    quantity = None
                side_row = row["outcomes"].get(side, {})
                lines.append(
                    f"| {name} | {row['cid']} | {side.upper() if side else '—'} | {fmt(quantity, 3)} | "
                    f"{fmt(side_row.get('priced_shares'), 3)} | {fmt(side_row.get('unpriced_shares', quantity), 3)} | "
                    f"{fmt(side_row.get('vwap'), 4)} | {when} | {statuses[row['status']]} |"
                )
    return "\n".join(lines) + "\n"
