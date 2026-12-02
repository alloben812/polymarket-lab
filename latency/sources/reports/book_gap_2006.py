"""Compare sealed local feeds across C5's 20:05–20:06 book interruption."""

import json
from collections import Counter
from hashlib import file_digest

from latency.book_gate.part_b_net import transfer_lock
from latency.dated_records.recorder import entries
from latency.forward_paper.minute_io import read_minute
from latency.postgame.capture import WIRE, read_segment
from latency.run import DATA
from latency.sources.analyze import read_feed

OLD, NEW = "1796241311308", "1796241977388"
DATED = "01796241900025021000.jsonl.zst"
SPORT = (
    "01796241900184247000.jsonl.zst",
    "01796241930009273000.jsonl.zst",
    "01796241960017466000.jsonl.zst",
    "01796241990012343000.jsonl.zst",
)
MS = 1_000_000
# Conservative intersection at the receipt precisions of the three capture formats.
COMMON = (1796241985988725000, 1796241989728000000)


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def sources(hashes):
    root = DATA / "sources"
    times = []
    scopes = []
    controls = []
    first_tokens = set()
    for name in (OLD, NEW):
        folder = root / name
        reduction = json.loads((root / "reduced" / (name + ".json")).read_bytes())
        path = folder / "manifest.json"
        assert digest(path) == reduction["manifest_sha256"]
        hashes[str(path.relative_to(DATA))] = reduction["manifest_sha256"]
        manifest = json.loads(path.read_bytes())
        scopes.append({t for m in manifest["markets"] for t in m["tokens"].values()})
        path = folder / "book.jsonl.gz"
        source_sha = digest(path)
        assert source_sha == reduction["files"][path.name]
        hashes[str(path.relative_to(DATA))] = source_sha
        last = first = None
        for row in read_feed(path):
            kind, ms = row["t"], row["ms"]
            if name == NEW and first is not None and ms > first[0]:
                break
            if kind == "market":
                event = row["e"]
                if first is None:
                    first = ms, event["event_type"]
                if name == NEW and ms == first[0] and event["event_type"] == "book":
                    first_tokens.add(event["asset_id"])
                last = ms, event["event_type"]
            elif name == NEW:
                controls.append(row)
        times.append(
            dict(
                first=first,
                last=last,
                manifest_start=manifest["start"],
                sealed_end=reduction["end"],
            )
        )
    left, left_kind = times[0]["last"]
    right, right_kind = times[1]["first"]
    assert (left, left_kind, right, right_kind) == (
        1796241911317,
        "price_change",
        1796242007048,
        "book",
    )
    assert [(r["t"], r["ms"]) for r in controls] == [
        ("segment", 1796241978818),
        ("gap", 1796241997097),
        ("segment", 1796242003278),
    ]
    polls = Counter()
    facts = []
    for name in (OLD, NEW):
        reduction = json.loads((root / "reduced" / (name + ".json")).read_bytes())
        for feed in ("sports", "metar", "usgs", "xtracker"):
            p = root / name / (feed + ".jsonl.gz")
            hashes[str(p.relative_to(DATA))] = digest(p)
            assert hashes[str(p.relative_to(DATA))] == reduction["files"][p.name]
            for r in read_feed(p):
                if left < r["ms"] < right:
                    polls[(feed, r["t"])] += 1
                    if r["t"] == "fact":
                        facts.append([feed, r["ms"], r["f"]["key"]])
    assert first_tokens == scopes[1]
    return (
        left,
        right,
        dict(
            old_sealed_end=times[0]["sealed_end"],
            new_manifest_start=times[1]["manifest_start"],
            controls=controls,
            registered_tokens=list(map(len, scopes)),
            common_tokens=len(scopes[0] & scopes[1]),
            first_ms_book_tokens=len(first_tokens),
            other_source_rows={f"{f}/{k}": v for (f, k), v in polls.items()},
            facts=facts,
        ),
    )


def span(timestamps):
    a, b = max(zip(timestamps, timestamps[1:]), key=lambda pair: pair[1] - pair[0])
    return dict(
        first=timestamps[0],
        last=timestamps[-1],
        maximum_internal_spacing=b - a,
        longest_interval=[a, b],
    )


def btc(left, right, hashes):
    frames, ids, event_counts, prints, kinds, edges = (
        [],
        [],
        Counter(),
        set(),
        Counter(),
        Counter(),
    )
    binance_ms, seconds_ms = [], []
    for minute in range(left // 60_000, right // 60_000 + 1):
        (p,) = (DATA / "forward-paper/raw").glob(f"{minute}.*.jsonl.zst")
        hashes[str(p.relative_to(DATA))] = digest(p)
        with read_minute(p) as stream:
            for line in stream:
                r = json.loads(line)
                ms, kind = r["ts_ms"], r["type"]
                if ms in (left, right):
                    edges[kind] += 1
                if not left < ms < right:
                    continue
                kinds[kind] += 1
                if kind == "market":
                    frames.append(ms)
                    for ev in r["data"]:
                        typ = ev["event_type"]
                        event_counts[typ] += 1
                        if typ == "last_trade_price":
                            prints.add(
                                tuple(
                                    ev.get(k)
                                    for k in (
                                        "asset_id",
                                        "timestamp",
                                        "side",
                                        "price",
                                        "size",
                                    )
                                )
                            )
                elif kind == "binance":
                    ids.append(r["data"]["t"])
                    binance_ms.append(ms)
                elif kind == "second":
                    seconds_ms.append(ms)
    assert len(ids) == len(set(ids)) and all(b == a + 1 for a, b in zip(ids, ids[1:]))
    return dict(
        rows=kinds,
        common_binance_ids=[
            i
            for t, i in zip(binance_ms, ids, strict=True)
            if COMMON[0] < t * MS and (t + 1) * MS <= COMMON[1]
        ],
        common_second_marks_ms=[
            t for t in seconds_ms if COMMON[0] < t * MS and (t + 1) * MS <= COMMON[1]
        ],
        binance_spacings_ms=span(binance_ms),
        second_spacings_ms=span(seconds_ms),
        market_frames_ms=span(frames),
        market_events=event_counts,
        distinct_print_fingerprints=len(prints),
        binance_id_range=[ids[0], ids[-1]],
        boundary_rows=edges,
    )


def dated(left, right, hashes):
    p = DATA / "dated-records/recorder/segments" / DATED
    hashes[str(p.relative_to(DATA))] = digest(p)
    frames, events, ids, tx, control = [], Counter(), set(), set(), Counter()
    edge = Counter()
    marked = 0
    prints = set()
    common_controls = Counter()
    monos = []
    for kind, wall, mono, row in entries(p):
        if COMMON[0] < wall < COMMON[1]:
            common_controls[kind] += 1
        ms = wall // MS
        if ms in (left, right):
            edge[kind] += 1
        if not left < ms < right:
            continue
        control[kind] += 1
        if kind != "frame":
            continue
        frames.append(wall)
        monos.append(mono)
        for ev in row:
            events[ev[0]] += 1
            if ev[0] == "t":
                prints.add(tuple(ev[1:6]))
                marked += bool(ev[-1].get("transaction_hash"))
                if tag := ev[-1].get("trade_id"):
                    ids.add(tag)
                if tag := ev[-1].get("transaction_hash"):
                    tx.add(tag)
    return dict(
        rows=control,
        common_rows=common_controls,
        market_mono_spacing_ns=span(monos)["maximum_internal_spacing"],
        distinct_print_fingerprints=len(prints),
        trade_messages_with_tx=marked,
        market_frames_ns=span(frames),
        events=events,
        trade_ids=len(ids),
        transaction_ids=len(tx),
        boundary_rows=edge,
    )


def sport(left, right, hashes):
    rows, frames, ids, tx, prints, edges = Counter(), [], set(), set(), set(), Counter()
    marked = 0
    common_controls = Counter()
    for name in SPORT:
        p = DATA / "postgame/segments" / name
        hashes[str(p.relative_to(DATA))] = digest(p)
        for r in read_segment(p):
            kind, ns = r["kind"], r["recv_ns"]
            if COMMON[0] < ns < COMMON[1]:
                common_controls[kind] += 1
            if ns // MS in (left, right):
                edges[kind] += 1
            if not left < ns // MS < right:
                continue
            rows[kind] += 1
            if kind not in WIRE or kind in ("heartbeat", "connected"):
                continue
            pair = ns, r["monotonic_ns"]
            if not frames or frames[-1] != pair:
                frames.append(pair)
            if kind == "last_trade_price":
                marked += bool(r.get("transaction_hash"))
                prints.add(
                    tuple(
                        r.get(k)
                        for k in ("asset_id", "venue_ms", "side", "price", "size")
                    )
                )
                if tag := r.get("trade_id"):
                    ids.add(tag)
                if tag := r.get("transaction_hash"):
                    tx.add(tag)
    assert len(frames) == len(set(frames))
    return dict(
        rows=rows,
        common_rows=common_controls,
        market_mono_spacing_ns=span([m for _, m in frames])["maximum_internal_spacing"],
        market_frames=len(frames),
        trade_messages_with_tx=marked,
        market_frames_ns=span([n for n, _ in frames]),
        trade_ids=len(ids),
        transaction_ids=len(tx),
        distinct_print_fingerprints=len(prints),
        boundary_rows=edges,
    )


def report():
    hashes = {}
    left, right, source = sources(hashes)
    b, d, s = (
        btc(left, right, hashes),
        dated(left, right, hashes),
        sport(left, right, hashes),
    )
    a, z = b["market_frames_ms"]["longest_interval"]
    intervals = [
        ((a + 1) * MS, z * MS),
        d["market_frames_ns"]["longest_interval"],
        s["market_frames_ns"]["longest_interval"],
    ]
    assert (max(a for a, _ in intervals), min(z for _, z in intervals)) == COMMON
    ids = b.pop("common_binance_ids")
    b["common_binance_trades"] = len(ids)
    b["common_binance_id_range"] = [ids[0], ids[-1]] if ids else []
    assert all(c == p + 1 for p, c in zip(ids, ids[1:]))
    return dict(
        common_market_silence_ns=COMMON,
        left_ms=left,
        right_ms=right,
        duration_ms=right - left,
        c5=source,
        btc=b,
        dated=d,
        sport=s,
        hashes=hashes,
    )


if __name__ == "__main__":
    with transfer_lock(DATA):
        result = report()
    print(json.dumps(result, sort_keys=True, indent=2))
