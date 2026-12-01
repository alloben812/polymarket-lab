"""Offline receipt for the first LTAC 1 °C crossing monitored on December 1."""

from collections import Counter
from hashlib import sha256
import json
from zoneinfo import ZoneInfo
from datetime import datetime

from latency.clock_quality import ClockSeries, bound
from latency.sources.analyze import read_feed, top, update
from latency.sources.first_reaction import Tape
from latency.sources.reports.beijing_8c_check import ROOT, utc

CHUNKS = ("1796112730632", "1796113371834", "1796114001910")
SLUG = "highest-temperature-in-ankara-on-december-1-2026-1c"


def digest(path):
    with path.open("rb") as f:
        h = sha256()
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
        return h.hexdigest()


def inspect(chunk, marks, slug=SLUG, *, include_quotes=False):
    folder = ROOT / chunk
    reduced = json.loads((ROOT / "reduced" / (chunk + ".json")).read_bytes())
    hashes = {"manifest.json": reduced["manifest_sha256"]}
    for name in ("book.jsonl.gz", "metar.jsonl.gz"):
        hashes[name] = reduced["files"][name]
    if any(digest(folder / name) != h for name, h in hashes.items()):
        raise ValueError("sealed inputs differ from reduction")
    manifest = json.loads((folder / "manifest.json").read_bytes())
    (market,) = [m for m in manifest["markets"] if m["slug"] == slug]
    if sha256(market["rules"].encode()).hexdigest() != market["rules_sha256"]:
        raise ValueError("source rules hash differs")
    tokens = {t: side for side, t in market["tokens"].items()}
    tape = Tape(tokens)
    books, sizes = {}, {t: [] for t in tokens}
    reversals, prints, boundaries = [], [], []
    counts = {side: Counter() for side in tokens.values()}
    prior = first_wire = None
    for r in read_feed(folder / "book.jsonl.gz"):
        now = r["ms"]
        if prior is not None and now < prior:
            reversals.append([prior, now])
        prior = now
        tape.accept(r)
        if r["t"] in ("gap", "segment"):
            books.clear()
            for rows in sizes.values():
                rows.append((now, None))
            boundaries.append([r["t"], now])
        if r["t"] in ("market", "heartbeat") and first_wire is None:
            first_wire = now
        e = r.get("e", {})
        token = e.get("asset_id")
        if token not in tokens:
            continue
        tag = e["event_type"]
        side = tokens[token]
        counts[side][tag] += 1
        if tag == "last_trade_price":
            prints.append([now, side, e["side"], e["price"], e["size"]])
        if tag == "book":
            books[token] = {"bid": {}, "ask": {}}
        if tag in ("price_change", "book") and token in books:
            book = books[token]
            update(book, e)
            best = [
                [p, book[direction][p]] if p is not None else None
                for direction, p in zip(("bid", "ask"), top(book), strict=True)
            ]
            if not sizes[token] or sizes[token][-1][1] != best:
                sizes[token].append((now, best))
    observations = {}
    for label, at in marks.items():
        views = {}
        for token, side in tokens.items():
            quote = next(
                (
                    x
                    for x in reversed(tape.rows[token])
                    if x[0] <= at and x[1] in ("quote", "gap")
                ),
                None,
            )
            size = next((x for x in reversed(sizes[token]) if x[0] <= at), None)
            if not quote or quote[1] == "gap" or quote[2] is None:
                views[side] = None
                continue
            levels = size[1] if size else None
            if levels is None or [v[0] if v else None for v in levels] != list(
                quote[2]
            ):
                raise ValueError("depth and observed best prices disagree at anchor")
            views[side] = dict(
                bid_ask=levels, bbo_since=utc(quote[0]), sized_top_since=utc(size[0])
            )
        observations[label] = dict(
            time=utc(at),
            sides=views,
            prints_next_60s=[p for p in prints if at < p[0] <= at + 60_000],
        )
    result = dict(
        sha256=hashes,
        observed=observations,
        counts=counts,
        prints=prints,
        connection_markers=boundaries,
        first_frame=first_wire,
        last_frame=tape.confirmed,
        file_order_reversals=reversals,
    )
    if include_quotes:
        result["bbo_changes"] = {
            side: [row for row in tape.rows[token] if row[1] == "quote"]
            for token, side in tokens.items()
        }
    return market, result


def measure():
    current = ROOT / CHUNKS[1]
    metar = list(read_feed(current / "metar.jsonl.gz"))
    (f,) = [
        r["f"]
        for r in metar
        if r["t"] == "fact"
        and r["f"]["event"] == "highest-temperature-in-ankara-on-december-1-2026"
    ]
    previous, nominal, received = (
        f[k] for k in ("previous_ms", "source_ms", "received_ms")
    )
    cuts = (
        {"nominal": nominal},
        {"previous_station_read": previous, "station_received": received},
        {},
    )
    chunks = {}
    binding = None
    for chunk, marks in zip(CHUNKS, cuts, strict=True):
        m, chunks[chunk] = inspect(chunk, marks)
        frozen = {
            k: m.get(k)
            for k in (
                "condition_id",
                "tokens",
                "rules_sha256",
                "station",
                "local_day",
                "zone",
                "threshold",
                "op",
                "source",
                "end_ms",
                "delay_s",
            )
        }
        if binding is not None and binding != frozen:
            raise ValueError("market binding changed")
        binding = frozen
    if not (
        f["outcome"] == "No"
        and f["token"] == binding["tokens"]["No"]
        and f["condition_id"] == binding["condition_id"]
        and f["source"] == binding["source"]
    ):
        raise ValueError("fact not bound to direct NO")
    matches = []
    reductions = sorted(
        p
        for p in (ROOT / "reduced").glob("*.json")
        if p.stem.isdigit() and int(p.stem) <= int(CHUNKS[-1])
    )
    for p in reductions:
        for fact in json.loads(p.read_bytes())["facts"]:
            if fact["event"] == f["event"]:
                matches.append((p.stem, fact))
    if (
        len(matches) != 1
        or matches[0][0] != CHUNKS[1]
        or any(matches[0][1].get(k) != v for k, v in f.items())
    ):
        raise ValueError(
            "raw municipal-event facts differ from the archived reductions"
        )
    reduced = matches[0][1]
    checks = {
        k: reduced[k]
        for k in (
            "quality",
            "first_reaction",
            "poll_interval_ms",
            "receipt_baseline_diagnostic",
            "missing_inputs",
            "paper",
        )
    }
    clock_files = [ROOT.parent / "mac-clock" / f"{i}.json" for i in (2993522, 2993523)]
    clock = [json.loads(p.read_bytes()) for p in clock_files]
    return dict(
        binding=binding,
        source_fact=f,
        clock_checks=checks,
        observation_station_local=datetime.fromtimestamp(
            nominal / 1000, ZoneInfo(binding["zone"])
        ).isoformat(),
        observed_reductions_through_last_chunk=len(reductions),
        target_poll_bounds=[
            [r["sent"], r["ms"]]
            for r in metar
            if r["t"] == "poll" and previous <= r["ms"] <= received
        ],
        clock_utc_20ms=ClockSeries(clock).classify(previous, received),
        external_clock_samples=[
            dict(
                file=p.name,
                sha256=digest(p),
                end=utc(r["end_ms"]),
                bound_ms=round(bound(r), 3),
            )
            for p, r in zip(clock_files, clock, strict=True)
        ],
        chunks=chunks,
    )


if __name__ == "__main__":
    print(json.dumps(measure(), default=str, indent=2, sort_keys=True))
