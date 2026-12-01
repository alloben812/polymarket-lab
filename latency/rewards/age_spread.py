"""Attribute paper rewards and fills to the market age and public spread at placement."""

import argparse
from collections import defaultdict
from contextlib import closing
from decimal import Decimal
from functools import lru_cache
import io
import json
from math import isfinite
from pathlib import Path
import re
import sqlite3

import zstandard

from .capture import ROOT
from .formula import SCALE, levels
from .quoter_engine import MINUTE
from .quoter_selection import _qualified
from .quoter_store import unpack
from .quoter_variants import STRATEGIES, account_home

HOUR = 60 * MINUTE
AGES = {
    "lt6h": "До 6 ч",
    "6h_to_24h": "6–24 ч",
    "1d_to_3d": "1–3 суток",
    "ge3d": "От 3 суток",
    "unknown": "Возраст неизвестен",
}
SPREADS = {
    "within_two_bands": "Не шире двух полос",
    "over_two_bands": "Шире двух полос",
    "unknown": "Разрыв неизвестен",
}
SELECT_SPREAD = """SELECT spread_micros FROM observations WHERE
    source_minute=? AND finished_ms=? AND cid=? AND yes_token=? AND no_token=?
    AND first_ms=? AND last_ms=? AND minimum=?"""


def age_bucket(placed_ms, created_ms):
    if created_ms is None or created_ms > placed_ms:
        return "unknown"
    age = placed_ms - created_ms
    for upper, bucket in (
        (6 * HOUR, "lt6h"),
        (24 * HOUR, "6h_to_24h"),
        (72 * HOUR, "1d_to_3d"),
    ):
        if age < upper:
            return bucket
    return "ge3d"


def spread_bucket(spread, band_cents):
    if not isinstance(spread, int) or not 0 < spread < SCALE:
        return "unknown"
    if not isinstance(band_cents, (int, float)) or not 0 < band_cents <= 100:
        return "unknown"
    return (
        "within_two_bands"
        if spread <= Decimal(str(band_cents)) * (SCALE // 50)
        else "over_two_bands"
    )


def identity(decision, row, placed_ms):
    tokens = row.get("tokens") or []
    tick, finished = decision.get("source_minute"), decision.get("source_finished_ms")
    first, last, minimum = row.get("book_first_ms"), row.get("book_ms"), row.get("size")
    if (
        tick is None
        or finished is None
        or first is None
        or last is None
        or not tick * MINUTE <= first <= last <= finished < placed_ms
        or placed_ms - last > 2 * MINUTE
        or len(tokens) != 2
        or tokens[0] == tokens[1]
        or not isinstance(minimum, (int, float))
        or not isfinite(minimum)
        or minimum <= 0
    ):
        return None
    return tick, finished, row["cid"], *tokens, first, last, minimum


def read_only(path):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)


def unpack_decisions(db, start, end):
    for tick, observed, raw in db.execute(
        "SELECT minute,observed_ms,payload FROM decisions "
        "WHERE minute>=? AND minute<? ORDER BY minute",
        (start, end),
    ):
        decision = unpack(raw)
        if max(observed, decision.get("evaluated_ms", observed)) >= tick * MINUTE:
            continue
        yield tick, decision


def archived_depths(path, tick, keys):
    """Read only the packets identified by both legs' local times in the sealed decision."""
    times = {v for k in keys for v in k[5:7]}
    assets = {(k[2], token) for k in keys for token in k[3:5]}
    books = defaultdict(list)
    seal = None
    with path.open("rb") as f, zstandard.ZstdDecompressor().stream_reader(f) as raw:
        for line in io.BufferedReader(raw):
            if line.startswith(b'{"type":"end",'):
                if seal is not None:
                    raise ValueError("duplicate source seal")
                seal = json.loads(line)
            elif line.startswith(b'{"type":"books",'):
                # The capture writer places this field before the (large) book array.
                match = re.search(rb'"received_ms":(\d+)', line[:180])
                if match and int(match[1]) not in times:
                    continue
                packet = json.loads(line)
                at = packet["received_ms"]
                if at in times:
                    for book in packet["books"]:
                        pair = book["market"], book["asset_id"]
                        if pair in assets:
                            books[pair].append((at, book))
    if not seal or seal["minute"] != tick:
        raise ValueError("wrong or missing source seal")
    for key in keys:
        _, finished, cid, yes, no, first, last, minimum = key
        if finished != seal["finished_ms"]:
            raise ValueError("decision and archive timestamps disagree")
        left, right = books[cid, yes], books[cid, no]
        spread = None
        if len(left) == len(right) == 1 and sorted([left[0][0], right[0][0]]) == [
            first,
            last,
        ]:
            public = left[0][1]
            bid, ask = _qualified(
                levels(public, "bids"), levels(public, "asks"), minimum
            )
            if bid is not None and ask is not None and bid < ask:
                spread = ask - bid
        yield (*key, spread)


def prepare(root, start=0, end=10**10):
    """Backfill the small spread cache from immutable local books outside the live loop."""
    home = root / "quoter"
    by_source = defaultdict(set)
    for name in ("A", *STRATEGIES):
        path = account_home(home, name) / "paper.sqlite"
        if not path.exists():
            continue
        with closing(read_only(path)) as db:
            for tick, decision in unpack_decisions(db, start, end):
                for row in decision["rows"]:
                    if row.get("eligible") and row.get("public_spread_micros") is None:
                        key = identity(decision, row, tick * MINUTE)
                        if key:
                            by_source[key[0]].add(key)
    added = missing_files = 0
    with closing(sqlite3.connect(home / "quote-spreads.sqlite", timeout=3)) as cache:
        cache.execute("""CREATE TABLE IF NOT EXISTS observations(
            source_minute INTEGER, finished_ms INTEGER, cid TEXT, yes_token TEXT, no_token TEXT,
            first_ms INTEGER, last_ms INTEGER, minimum REAL, spread_micros INTEGER,
            PRIMARY KEY(source_minute,finished_ms,cid,yes_token,no_token,first_ms,last_ms,minimum)
        ) WITHOUT ROWID""")
        for tick, keys in sorted(by_source.items()):
            needed = [
                key
                for key in keys
                if cache.execute(SELECT_SPREAD, key).fetchone() is None
            ]
            if not needed:
                continue
            source = root / "minutes" / f"{tick}.jsonl.zst"
            if not source.is_file():
                missing_files += 1
                continue
            observations = list(archived_depths(source, tick, needed))
            with cache:
                cache.executemany(
                    "INSERT OR IGNORE INTO observations VALUES (?,?,?,?,?,?,?,?,?)",
                    observations,
                )
            added += len(observations)
    return dict(
        source_minutes=len(by_source),
        added_market_snapshots=added,
        missing_files=missing_files,
    )


def counters():
    return dict(
        quotes=0,
        fills=0,
        filled_shares=0.0,
        known_reward_samples=0,
        unknown_reward_samples=0,
        gross_known_reward_usd=0.0,
    )


def add(row, record):
    kind = record["kind"]
    if kind == "quote":
        row["quotes"] += 1
    elif kind == "fill":
        row["fills"] += 1
        row["filled_shares"] += record["size"]
    elif record["reward_usd"] is None:
        row["unknown_reward_samples"] += 1
    else:
        row["known_reward_samples"] += 1
        row["gross_known_reward_usd"] += record["reward_usd"]


def breakdown(db, start, end, *, root=ROOT, created_ms=None):
    """Marginal and joint buckets; reports consume only receipts and prepared local metadata."""
    if created_ms is None:
        from .competition_age import load_created_ms

        created_ms = load_created_ms(root / "creation" / "markets.json")
    path = root / "quoter" / "quote-spreads.sqlite"
    cache = read_only(path) if path.is_file() else None
    models = {
        name: dict(
            total=counters(),
            age={k: counters() for k in AGES},
            spread={k: counters() for k in SPREADS},
            age_and_spread={},
        )
        for name in ("P", "O")
    }
    try:

        @lru_cache(maxsize=4)
        def placement_context(tick):
            inputs = {}
            for _, decision in unpack_decisions(db, tick, tick + 1):
                for row in decision["rows"]:
                    key = identity(decision, row, tick * MINUTE)
                    width = row.get("public_spread_micros") if key else None
                    if width is None and key and cache is not None:
                        result = cache.execute(SELECT_SPREAD, key).fetchone()
                        width = result[0] if result else None
                    inputs[row["cid"]] = (
                        spread_bucket(width, row.get("band_cents")),
                        row.get("created_ms"),
                    )
            return inputs

        for (raw,) in db.execute(
            "SELECT records FROM accounted WHERE minute>=? AND minute<? "
            "ORDER BY minute",
            (start, end),
        ):
            for record in unpack(raw):
                kind = record["kind"]
                if kind not in ("quote", "sample", "fill"):
                    continue
                placed = (
                    record["placed_ms"]
                    if kind == "fill"
                    else record["ts_ms"] - (30_000 if kind == "sample" else 0)
                )
                cid = record["cid"]
                spread, creation = placement_context(placed // MINUTE).get(
                    cid, ("unknown", None)
                )
                age = age_bucket(
                    placed, created_ms.get(cid) if creation is None else creation
                )
                model = models[record["model"]]
                joint = model["age_and_spread"].setdefault(age, {})
                if spread not in joint:
                    joint[spread] = counters()
                for bucket in (
                    model["total"],
                    model["age"][age],
                    model["spread"][spread],
                    joint[spread],
                ):
                    add(bucket, record)
    finally:
        if cache is not None:
            cache.close()
    return dict(
        models=models,
        age_source="Gamma market.createdAt at paper placement (UTC)",
        spread_source="public minimum-size bid and ask in the decision source before placement",
        reward_basis="observed paper minute samples, before daily payout threshold",
    )


def markdown(result):
    lines = [
        "### Возраст рынка и разрыв на момент бумажной постановки",
        "",
        "Возраст отсчитан от времени создания рынка. Разрыв измерен по ближайшим публичным уровням "
        "с достаточным размером в исходном стакане решения. Награда указана до суточного порога. "
        "Столбец «Без оценки» показывает число проб с неизвестной наградой.",
        "",
        "| Счёт | Группа | Постановки | Исполнения | Акции | Пробы с оценкой | Без оценки | Известная награда, $ |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for name, model in result["models"].items():
        for dimension, labels in (("age", AGES), ("spread", SPREADS)):
            for key, label in labels.items():
                r = model[dimension][key]
                amount = (
                    f"{r['gross_known_reward_usd']:.4f}"
                    if r["known_reward_samples"]
                    else "—"
                )
                lines.append(
                    f"| {name} | {label} | {r['quotes']} | {r['fills']} | {r['filled_shares']:g} "
                    f"| {r['known_reward_samples']} | {r['unknown_reward_samples']} | {amount} |"
                )
    return "\n".join(lines)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("command", choices=["prepare"])
    cli.add_argument("--root", type=Path, default=ROOT)
    cli.add_argument("--start", type=int, default=0)
    cli.add_argument("--end", type=int, default=10**10)
    args = cli.parse_args()
    print(json.dumps(prepare(args.root, args.start, args.end)))


if __name__ == "__main__":
    main()
