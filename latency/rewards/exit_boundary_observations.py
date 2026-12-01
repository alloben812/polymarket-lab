"""Inspect the actual held-token books around the first B/V close, independent of strict exit eligibility."""

import argparse
from collections import defaultdict
from contextlib import closing
from datetime import UTC, datetime
from hashlib import sha256
import json
from math import fsum
from pathlib import Path

import zstandard

from .age_spread import read_only
from .capture import ROOT, records
from .exit_depth import sweep
from .formula import SCALE, levels
from .quoter_probe import read_receipt, read_sample, receipt_path
from .quoter_store import unpack
from .quoter_variants import account_home
from .trades import market_tokens, slot_path

END = 29935080
BOUNDARY_MS = END * 60_000
REPORTS = Path(__file__).with_name("reports")


def stamp(ms):
    return datetime.fromtimestamp(ms / 1000, UTC).isoformat(timespec="milliseconds")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def inventory(root, reports):
    """Map held outcome names to live tokens using the same condition ID in sealed decisions."""
    targets = {}
    strict = {}
    baselines = {}
    for strategy in ("B", "V"):
        path = reports / f"paper-{strategy.lower()}-6h.json"
        baselines[path.name] = digest(path)
        baseline = json.loads(path.read_bytes())
        detail = baseline["period_detail"]
        if (
            detail["accounted_minutes"] != 360
            or baseline["last_accounted_utc"] != "2026-12-01T06:00:00+00:00"
        ):
            raise ValueError("unexpected source report")
        for model, value in detail["exit_depth"].items():
            name = strategy + "/" + model
            strict[name] = dict(
                positions=len(value["positions"]),
                fully_priced=value["fully_priced_positions"],
                missing_book=sum(
                    p["status"] == "missing_book" for p in value["positions"]
                ),
                missing_book_subset_cost_usd=fsum(
                    p["cost_usd"]
                    for p in value["positions"]
                    if p["status"] == "missing_book"
                ),
            )
            for row in value["positions"]:
                if row["status"] != "missing_book":
                    continue
                for side in ("YES", "NO"):
                    quantity = row[f"{side.lower()}_shares"]
                    if quantity:
                        key = row["cid"], side
                        position = targets.setdefault(
                            key, {"accounts": {}, "side": side, "cid": row["cid"]}
                        )
                        position["accounts"][name] = quantity
    for strategy in ("B", "V"):
        with closing(
            read_only(account_home(root / "quoter", strategy) / "paper.sqlite")
        ) as db:
            for (raw,) in db.execute(
                "SELECT payload FROM decisions WHERE minute>=? AND minute<?",
                (END - 360, END),
            ):
                for row in unpack(raw)["rows"]:
                    for side, idx in (("YES", 0), ("NO", 1)):
                        position = targets.get((row["cid"], side))
                        if position is None:
                            continue
                        asset = row["tokens"][idx]
                        if position.setdefault("asset", asset) != asset:
                            raise ValueError("token identity changed between decisions")
                        position["slug"] = row["slug"]
    if any("asset" not in row for row in targets.values()):
        raise ValueError("held token unavailable in archived decisions")
    return targets, strict, baselines


def observations(root, targets):
    by_asset = {v["asset"]: key for key, v in targets.items()}
    books = defaultdict(list)
    trades = defaultdict(list)
    files = {}

    def add_book(book, source, sent, received, sealed):
        key = by_asset.get(book["asset_id"])
        if key is None:
            return
        if book["market"] != key[0] or not sent <= received <= sealed:
            raise ValueError("unexpected identity or receipt clock order")
        # The levels summarize displayed size aggregated at each price. A bid is not an individual order.
        bids = levels(book, "bids") if book["bids"] else {}
        best = max(bids, default=None)
        sizes = set(targets[key]["accounts"].values())
        coverage = {}
        for size in sorted(sizes):
            priced = sweep(book, size, None)
            coverage[str(size)] = {
                "shares_displayed_up_to_position": priced["priced_shares"],
                "full_position_displayed": priced["status"] == "complete",
                "displayed_vwap": priced["vwap"],
                "levels_needed": priced["depth_used"],
                "priced_gross_proceeds_usd": priced["priced_gross_proceeds_usd"],
            }
        books[key].append(
            dict(
                source=source,
                requested_utc=stamp(sent),
                received_utc=stamp(received),
                received_ms=received,
                venue_book_utc=stamp(int(book["timestamp"])),
                venue_book_hash=book["hash"],
                archive_sealed_utc=stamp(sealed),
                bid_price_levels=len(bids),
                best_bid=None if best is None else best / SCALE,
                size_at_best=bids.get(best, 0),
                total_displayed_bid_shares=fsum(bids.values()),
                by_position_shares=coverage,
            )
        )

    for tick in (END - 1, END):
        path = root / "minutes" / f"{tick}.jsonl.zst"
        receipt = root / "slots" / f"{tick}.json"
        seal = json.loads(receipt.read_bytes())
        if seal["minute"] != tick or path.stat().st_size != seal["bytes"]:
            raise ValueError("minute archive and receipt disagree")
        ends = []
        with records(path) as packets:
            for packet in packets:
                if packet["type"] == "end":
                    ends.append(packet["finished_ms"])
                if packet["type"] == "books":
                    for book in packet["books"]:
                        add_book(
                            book,
                            "minute_sweep",
                            packet["sent_ms"],
                            packet["received_ms"],
                            seal["finished_ms"],
                        )
        if ends != [seal["finished_ms"]]:
            raise ValueError("source archive has wrong seal")
        home = root / "quoter"
        probe = read_receipt(home, tick)
        for pair in read_sample(home, tick).values():
            for k in ("yes_book", "no_book"):
                add_book(
                    pair[k],
                    "targeted_probe",
                    probe["sent_ms"],
                    probe["received_ms"],
                    probe["finished_ms"],
                )
        trade_path = slot_path(root, tick)
        public = json.loads(
            zstandard.ZstdDecompressor().decompress(trade_path.read_bytes())
        )
        if public["minute"] != tick or not public["complete"]:
            raise ValueError("public trade interval incomplete")
        if (
            public["bracket_latest_s"] < (tick + 1) * 60
            or public["bracket_older_s"] >= tick * 60
        ):
            raise ValueError("public trade pages did not bracket the whole minute")
        routing = market_tokens(root, tick)
        routed = sum(
            routing.get(asset) == identity[0] for asset, identity in by_asset.items()
        )
        if routed != len(by_asset):
            raise ValueError(
                "not all held tokens map to their condition in public-trade routing"
            )
        for t, cid, asset, direction, price, volume in public["rewarded_prints"]:
            key = by_asset.get(asset)
            if key is not None:
                if cid != key[0] or not tick * 60 <= t < (tick + 1) * 60:
                    raise ValueError("unexpected public trade identity or timestamp")
                trades[key].append(
                    dict(
                        venue_trade_utc=stamp(t * 1000),
                        side=direction,
                        price=price,
                        shares=volume,
                        trade_slot_sealed_utc=stamp(public["sealed_at_ms"]),
                    )
                )
        files[stamp(tick * 60_000)] = {
            "minute_archive_sha256": digest(path),
            "minute_receipt_sha256": digest(receipt),
            "last_response_utc": stamp(seal["last_response_ms"]),
            "minute_seal_utc": stamp(seal["finished_ms"]),
            "probe_sha256": digest(receipt_path(home, tick)),
            "probe_state": probe["status"],
            "probe_seal_utc": stamp(probe["finished_ms"]),
            "public_trades_sha256": digest(trade_path),
            "public_trades_seal_utc": stamp(public["sealed_at_ms"]),
            "trade_bracket_older_utc": stamp(public["bracket_older_s"] * 1000),
            "trade_bracket_latest_utc": stamp(public["bracket_latest_s"] * 1000),
            "trade_global_rows_traversed": public["processed_global_rows"],
            "held_tokens_mapped_to_condition": routed,
            "matched_reward_market_prints": len(public["rewarded_prints"]),
            "other_unresolved_trade_rows": public["unresolved_other_rows"],
        }
    return books, trades, files


def build(root=ROOT, reports=REPORTS):
    targets, strict, baselines = inventory(root, reports)
    books, trades, sources = observations(root, targets)
    rows = []
    totals = {}
    for key, value in sorted(targets.items()):
        candidates = books[key]
        prev = max(
            (x for x in candidates if x["received_ms"] < BOUNDARY_MS),
            key=lambda x: x["received_ms"],
            default=None,
        )
        after = min(
            (x for x in candidates if x["received_ms"] >= BOUNDARY_MS),
            key=lambda x: x["received_ms"],
            default=None,
        )
        # The two adjacent minute archives and targeted probes form a full bracket for every held token in this case.
        if prev is None or after is None:
            raise ValueError(f"no two-sided receipt bracket for {key}")
        row = {
            **value,
            "last_before": prev,
            "first_at_or_after": after,
            "matched_public_trades_in_two_minutes": trades[key],
        }
        rows.append(row)
        for account, shares in value["accounts"].items():
            for name, obs in (("before", prev), ("after", after)):
                bucket = totals.setdefault(account, {}).setdefault(
                    name,
                    dict(
                        positions=0,
                        with_bids=0,
                        with_full_displayed_size=0,
                        full_at_best=0,
                        quoted_price_levels=0,
                        displayed_proceeds=[],
                    ),
                )
                bucket["positions"] += 1
                bucket["with_bids"] += obs["bid_price_levels"] > 0
                bucket["with_full_displayed_size"] += obs["by_position_shares"][
                    str(shares)
                ]["full_position_displayed"]
                bucket["full_at_best"] += obs["size_at_best"] >= shares
                bucket["quoted_price_levels"] += obs["bid_price_levels"]
                bucket["displayed_proceeds"].append(
                    obs["by_position_shares"][str(shares)]["priced_gross_proceeds_usd"]
                )
    for by_side in totals.values():
        for bucket in by_side.values():
            parts = bucket.pop("displayed_proceeds")
            bucket["gross_full_subset_usd"] = (
                fsum(parts)
                if bucket["positions"] == bucket["with_full_displayed_size"]
                else None
            )
    return dict(
        boundary_utc=stamp(BOUNDARY_MS),
        scope="strict missing_book positions, actual held outcome token",
        model_report_sha256=baselines,
        strict_at_boundary=strict,
        surrounding_observations=totals,
        source_receipts=sources,
        positions=rows,
    )


def markdown(report):
    groups = report["surrounding_observations"]
    strict = report["strict_at_boundary"]
    a = groups["B/P"]["before"]
    b = groups["B/P"]["after"]
    lines = [
        "# Наблюдаемые заявки на покупку по позициям без оценки выхода в 06:00 UTC",
        "",
        f"Для всех {a['positions']} таких позиций Б/P в ближайшей публичной книге до 06:00 UTC и в первой "
        f"после этой границы были заявки на покупку именно купленного исхода. В каждой книге "
        f"объёма хватало для 20 долей. В обоих наборах уровни дали бы в сумме "
        f"${a['gross_full_subset_usd']:.2f} / ${b['gross_full_subset_usd']:.2f} до комиссии при себестоимости "
        f"${strict['B/P']['missing_book_subset_cost_usd']:.2f}. Эти снимки по разным рынкам получены в разные моменты. "
        "Одновременная продажа всей корзины и исполнение ровно в 06:00 не наблюдались.",
        "",
        "В исходном шестичасовом отчёте по Б/P три из десяти позиций получили оценку выхода, "
        "семь имеют статус `missing_book`. Общий обход 05:59 принял последний ответ в 05:59:59.763, "
        "а запечатан в 06:00:00.106 UTC. Для оценки на границе исходное правило требует уже "
        "запечатанный файл. Адресный запрос за ту же минуту этих семи книг не содержит. "
        "Так объясняется отсутствие оценки. [Исходный отчёт Б](paper-b-6h.md) · [Исходный отчёт В](paper-v-6h.md)",
        "",
        "| Счёт | Без книги в строгой оценке | Позиции с полным видимым объёмом, до / после | "
        "Из них полные на лучшей цене | Ценовых уровней покупок, до / после | Сумма по уровням до / после, $ | Себестоимость этих позиций, $ |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for account in ("B/P", "B/O", "V/O"):
        x, y = (groups[account][k] for k in ("before", "after"))
        lines.append(
            f"| {account} | {strict[account]['missing_book']} | {x['with_full_displayed_size']} / {y['with_full_displayed_size']} "
            f"| {x['full_at_best']} / {y['full_at_best']} | {x['quoted_price_levels']} / {y['quoted_price_levels']} "
            f"| {x['gross_full_subset_usd']:.2f} / {y['gross_full_subset_usd']:.2f} "
            f"| {strict[account]['missing_book_subset_cost_usd']:.2f} |"
        )
    lines.extend(
        [
            "",
            "Б/P и Б/O — альтернативные модели с общими рынками. Рынки из обеих моделей в таблице ниже "
            "занимают одну строку. У В/P открытых позиций не было. Ценовой уровень агрегирует опубликованный объём заявок по одной цене.",
            "",
            "| Рынок · исход | Счёт | Получено на Mac, UTC, до / после | Уровней до / после | Лучшая цена до / после, $ "
            "| Объём на лучшей цене до / после, долей |",
            "|---|---|---|---:|---:|---:|",
        ]
    )
    for r in report["positions"]:
        x, y = r["last_before"], r["first_at_or_after"]
        lines.append(
            f"| {r['slug']} · {r['side']} | {', '.join(r['accounts'])} | "
            f"{x['received_utc'][11:23]} / {y['received_utc'][11:23]} | {x['bid_price_levels']} / {y['bid_price_levels']} "
            f"| {x['best_bid']:g} / {y['best_bid']:g} | {x['size_at_best']:g} / {y['size_at_best']:g} |"
        )
    coincident = sum(
        len(p["matched_public_trades_in_two_minutes"]) for p in report["positions"]
    )
    lines.extend(
        [
            "",
            "Для рынка Coinbase/WLFI на лучшей цене $0,15 было пять долей. Для продажи 20 долей по "
            "объёму снимка требовались ещё 15 по $0,05. Итого $1,50, средняя цена $0,075, в обоих наборах.",
            "",
            "Поле времени книги на стороне биржи, время отправки запроса, получение ответа на Mac и "
            "запечатывание файла приведены отдельно в JSON. У Upbit/WLFI биржевая метка в обоих ответах "
            "05:43:35.482 UTC, хотя Mac получил их по разные стороны 06:00. Частные заявки, число "
            "участников и изменения между снимками из этой записи определить нельзя.",
            "",
            f"За интервал 05:59–06:01 UTC, без правой границы, в сохранённой публичной ленте совпадений "
            f"по этим токенам — {coincident}. В каждой минуте проверена связь каждого из десяти токенов с его рынком "
            "и охват обеих границ лентой. Несопоставленные строки указаны в квитанции. Все суммы приведены до комиссии.",
            "",
            "[Квитанция по исходам и ценовым уровням](paper-bv-6h-exit-books.json). "
            "Повтор из корня рабочего клона использует сохранённые файлы на Mac.",
            "",
            "```sh",
            "latency/.venv/bin/python -m latency.rewards.exit_boundary_observations | cmp - latency/rewards/reports/paper-bv-6h-exit-books.json",
            "latency/.venv/bin/python -m latency.rewards.exit_boundary_observations --format md | cmp - latency/rewards/reports/paper-bv-6h-exit-books.md",
            "```",
        ]
    )
    return "\n".join(lines) + "\n"


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=ROOT)
    cli.add_argument("--reports", type=Path, default=REPORTS)
    cli.add_argument("--format", choices=("md", "json"), default="json")
    args = cli.parse_args()
    report = build(args.root, args.reports)
    if args.format == "md":
        print(markdown(report), end="")
    else:
        print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
