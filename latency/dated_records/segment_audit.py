"""Independently count observations on a sealed segment against the published Gamma snapshot.

From the checkout, run: latency/.venv/bin/python -m latency.dated_records.segment_audit
"""

import argparse
from collections import Counter, defaultdict
from datetime import UTC, datetime
from decimal import Decimal
import gzip
from hashlib import sha256
import io
import json
from pathlib import Path
import re

import zstandard

HERE = Path(__file__).resolve().parent
SEGMENT = (
    HERE.parent / "data/dated-records/recorder/segments/01796084479157989000.jsonl.zst"
)
CATALOG = HERE / "catalog-20261201T002203Z.json.gz"
PLACEHOLDER = re.compile(
    r"(?:[A-Z]{1,3}|(?:Person|Athlete|Game|Show|Movie|Song|Artist|Album|Placeholder) (?:[A-Z]{1,3}|[0-9]+))"
)


def utc(ns):
    return (
        datetime.fromtimestamp(ns // 10**9, UTC).strftime("%Y-%m-%dT%H:%M:%S")
        + f".{ns % 10**9:09d}Z"
    )


def labels(m):
    label = (m["group_item_title"] or "").strip('"')
    if label == "Other":
        return "other"
    return "serial_label" if PLACEHOLDER.fullmatch(label) else "other_named_label"


def top(levels, fn):
    return fn(
        ((Decimal(p), Decimal(q)) for p, q in levels if Decimal(q) > 0), default=None
    )


def audit(segment, catalog):
    if not segment.name.endswith(".jsonl.zst"):
        raise ValueError("a sealed segment is required")
    doc = json.loads(gzip.decompress(catalog.read_bytes()))
    by_cid = {r["condition_id"]: r for r in doc["markets"] if r["recordable"]}
    wire = Counter()
    events = Counter()
    by_kind = defaultdict(set)
    first_seed_shape = {}
    snaps = defaultdict(list)
    mirrors = []
    first = last = None
    previous = None
    recv_back = mono_back = max_pause = max_divergence = 0
    prev_token = {}
    prev_depth = {}
    venue_back = Counter()
    depth_back = 0
    subs = []
    trades = Counter()
    trade_sides = Counter()
    end = None
    data = segment.read_bytes()
    with zstandard.ZstdDecompressor().stream_reader(
        io.BytesIO(data), read_across_frames=True
    ) as stream:
        for line in io.TextIOWrapper(stream):
            typ, wall, mono, payload = json.loads(line)
            wire[typ] += 1
            if typ == "header":
                header_ns = wall
                markets = payload["markets"]
                if not markets or payload["checkpoints"] or payload["mirror"]:
                    raise ValueError(
                        "expected first segment with inline membership and empty carry-in"
                    )
                digest = sha256(
                    json.dumps(
                        markets, ensure_ascii=False, separators=(",", ":")
                    ).encode()
                ).hexdigest()
                if digest != payload["market_sha256"] or set(by_cid) != {
                    m["condition_id"] for m in markets
                }:
                    raise ValueError("unexpected segment/catalog membership")
                for market in markets:
                    reference = by_cid[market["condition_id"]]
                    if any(
                        market[key] != reference[key]
                        for key in (
                            "tokens",
                            "outcomes",
                            "family",
                            "event_slug",
                            "slug",
                        )
                    ):
                        raise ValueError("catalog token or event identity mismatch")
            elif typ == "end":
                end = payload
                end_ns = wall
            elif typ == "subscribe":
                subs.extend(payload)
                last_sub = wall
            elif typ in ("heartbeat", "frame"):
                if first is None:
                    first = wall
                last = wall
                if previous:
                    dw = wall - previous[0]
                    dm = mono - previous[1]
                    recv_back += dw < 0
                    mono_back += dm < 0
                    max_pause = max(max_pause, dm)
                    max_divergence = max(max_divergence, abs(dw - dm))
                previous = (wall, mono)
                if typ != "frame":
                    continue
                if not payload:
                    wire["empty_filtered_frames"] += 1
                for k, index, source_time, *values in payload:
                    market = markets[index // 2]
                    cid = market["condition_id"]
                    events[k] += 1
                    by_kind[k].add(cid)
                    if source_time is not None:
                        if index in prev_token and source_time < prev_token[index][1]:
                            venue_back[prev_token[index][0] + "_to_" + k] += 1
                        prev_token[index] = (k, source_time)
                        if k in ("s", "d"):
                            depth_back += (
                                index in prev_depth and source_time < prev_depth[index]
                            )
                            prev_depth[index] = source_time
                    if k == "s":
                        bid, ask = top(values[0], max), top(values[1], min)
                        first_seed_shape.setdefault(
                            cid, (bid is not None, ask is not None)
                        )
                        expected = (
                            (1 - ask[0], ask[1]) if ask else None,
                            (1 - bid[0], bid[1]) if bid else None,
                        )
                        snaps[cid, source_time].append((wall, wire["frame"], expected))
                    elif k == "m":
                        pair = tuple(
                            tuple(map(Decimal, x)) if x else None for x in values
                        )
                        mirrors.append((cid, source_time, wall, wire["frame"], pair))
                    elif k == "t":
                        trades[market["family"]] += 1
                        trade_sides[market["outcomes"][index % 2]] += 1
    if end is None or wire["header"] != 1 or wire["end"] != 1 or first is None:
        raise ValueError("incomplete sealed segment")
    if sorted(subs) != list(range(2 * len(markets))):
        raise ValueError("subscriptions do not cover both tokens exactly once")
    match = Counter(
        matched=0,
        mismatched=0,
        no_same_venue_ms=0,
        same_local_frame=0,
        different_local_frame=0,
    )
    for cid, source_time, wall, frame_no, observed in mirrors:
        candidates = snaps[cid, source_time]
        if not candidates:
            match["no_same_venue_ms"] += 1
            continue
        _, matched_frame, expected = min(
            candidates, key=lambda r: (abs(r[0] - wall), abs(r[1] - frame_no))
        )
        match["matched" if expected == observed else "mismatched"] += 1
        match[
            "same_local_frame" if matched_frame == frame_no else "different_local_frame"
        ] += 1
    families = {}
    for fam in sorted({m["family"] for m in markets}):
        ids = {cid for cid, r in by_cid.items() if r["family"] == fam}
        absent = ids - by_kind["s"]
        families[fam] = dict(
            markets=len(ids),
            seed_markets=len(ids & by_kind["s"]),
            first_seed_both_nonempty=sum(
                first_seed_shape.get(cid) == (True, True) for cid in ids
            ),
            first_seed_bid_only=sum(
                first_seed_shape.get(cid) == (True, False) for cid in ids
            ),
            first_seed_ask_only=sum(
                first_seed_shape.get(cid) == (False, True) for cid in ids
            ),
            first_seed_empty=sum(
                first_seed_shape.get(cid) == (False, False) for cid in ids
            ),
            direct_top_markets=len(ids & by_kind["m"]),
            trades=trades[fam],
            trade_markets=len(ids & by_kind["t"]),
            unseeded_labels=dict(
                sorted(Counter(labels(by_cid[cid]) for cid in absent).items())
            ),
            unseeded_accepting=sum(
                by_cid[cid]["accepting_orders"] is True for cid in absent
            ),
        )
    return dict(
        segment=segment.name,
        segment_bytes=len(data),
        segment_sha256=sha256(data).hexdigest(),
        catalog=catalog.name,
        catalog_sha256=sha256(catalog.read_bytes()).hexdigest(),
        membership_sha256=digest,
        header_utc=utc(header_ns),
        end_utc=utc(end_ns),
        first_wire_utc=utc(first),
        last_wire_utc=utc(last),
        last_confirmed_utc=utc(end["confirmed_ns"]),
        end_reason=end["reason"],
        last_subscribe_utc=utc(last_sub),
        markets=len(markets),
        subscribed_tokens=len(subs),
        families=families,
        records=dict(wire),
        events=dict(events),
        markets_per_event_type={k: len(v) for k, v in by_kind.items()},
        seed_and_direct_market_sets_equal=by_kind["s"] == by_kind["m"],
        direct_mirror_top_vs_nearest_yes_seed_same_market_and_venue_ms=dict(match),
        trade_sides=dict(trade_sides),
        wall_clock_reversals=recv_back,
        monotonic_clock_reversals=mono_back,
        max_wire_silence_ns=max_pause,
        max_wall_monotonic_difference_ns=max_divergence,
        per_token_venue_time_reversals=dict(venue_back),
        per_token_depth_time_reversals=depth_back,
        full_no_depth_recorded=False,
        venue_sequence_available=False,
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--segment", type=Path, default=SEGMENT)
    cli.add_argument("--catalog", type=Path, default=CATALOG)
    args = cli.parse_args()
    print(
        json.dumps(
            audit(args.segment, args.catalog),
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
