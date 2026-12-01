"""Receipt-clock L2 and trade tapes for the two dated market observations."""

import argparse
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
import hashlib
import re
import json
import time

import zstandard

from latency.market_capture import safe_events, WS
from latency.run import DATA

ROOT = DATA / "dated-records"
STUDIES = ("RND2-02", "RND2-04")
S = 1_000_000_000
ROTATE_NS = 300 * S


def utc(ns):
    return (
        datetime.fromtimestamp(ns / S, UTC)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
        if ns
        else None
    )


def raw(obj):
    return json.dumps(
        obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode()


def catalog(path):
    obj = json.loads(path.read_bytes())
    if obj.get("schema_version") != 1 or not isinstance(obj.get("markets"), list):
        raise ValueError("catalog_schema")
    found, used = {}, set()
    for m in obj["markets"]:
        if m.get("recordable") is not True:
            continue
        cid = m["condition_id"]
        pair = m["tokens"]
        outcomes = m.get("outcomes")
        if (
            m["study"] not in STUDIES
            or not isinstance(cid, str)
            or len(cid) != 66
            or not cid.startswith("0x")
            or not all(c in "0123456789abcdef" for c in cid[2:].lower())
            or cid in found
            or not isinstance(pair, list)
            or len(pair) != 2
            or len(set(pair)) != 2
            or set(pair) & used
            or not all(
                isinstance(t, str)
                and t.isascii()
                and t.isdigit()
                and 0 < int(t) < 2**256
                for t in pair
            )
            or not isinstance(outcomes, list)
            or len(outcomes) != 2
            or not all(isinstance(o, str) and o for o in outcomes)
        ):
            raise ValueError("catalog_identity")
        used.update(pair)
        y = [i for i, label in enumerate(outcomes) if label.casefold() == "yes"]
        found[cid] = {
            k: m.get(k)
            for k in (
                "condition_id",
                "tokens",
                "outcomes",
                "study",
                "event_slug",
                "slug",
                "family",
            )
        }
        found[cid]["canonical"] = y[0] if len(y) == 1 else 0
    return [found[cid] for cid in sorted(found)]


class Universe:
    def __init__(self, markets):
        self.markets = markets
        self.digest = hashlib.sha256(raw(markets)).hexdigest()
        self.tokens = {}
        self.canonical = {}
        self.ids = []
        self.studies = []
        self.market_index = []
        for mi, m in enumerate(markets):
            for side, t in enumerate(m["tokens"]):
                i = len(self.ids)
                self.ids.append(t)
                self.studies.append(m["study"])
                self.market_index.append(mi)
                self.tokens[t] = {"condition_id": m["condition_id"], "i": i}
                if side == m["canonical"]:
                    self.canonical[t] = self.tokens[t]

    def compact(self, data):
        result = []
        for event in data if isinstance(data, list) else [data]:
            all_assets = isinstance(event, dict) and event.get("event_type") in (
                "last_trade_price",
                "book",
                "best_bid_ask",
            )
            for e in safe_events(event, self.tokens if all_assets else self.canonical):
                kind = e["event_type"]
                i = self.tokens[e["asset_id"]]["i"]
                ts = e.get("timestamp")
                ts = int(ts) if ts and ts.isdigit() else None
                if e["asset_id"] not in self.canonical and kind in (
                    "book",
                    "best_bid_ask",
                ):
                    if kind == "book":

                        def top(side, choose):
                            pairs = [
                                (Decimal(x["price"]), x["price"], x["size"])
                                for x in e[side]
                                if x["size"] != "0"
                            ]
                            hit = choose(pairs, default=None)
                            return list(hit[1:]) if hit else None

                        result.append(["m", i, ts, top("bids", max), top("asks", min)])
                    else:
                        result.append(["b", i, ts, e["best_bid"], e["best_ask"]])
                elif kind == "book":
                    result.append(
                        [
                            "s",
                            i,
                            ts,
                            *[
                                [[r["price"], r["size"]] for r in e[side]]
                                for side in ("bids", "asks")
                            ],
                        ]
                    )
                elif kind == "price_change":
                    result.append(
                        [
                            "d",
                            i,
                            ts,
                            [
                                [
                                    r["side"],
                                    r["price"],
                                    r["size"],
                                    r.get("best_bid"),
                                    r.get("best_ask"),
                                ]
                                for r in e["price_changes"]
                            ],
                        ]
                    )
                elif kind == "last_trade_price":
                    result.append(
                        [
                            "t",
                            i,
                            ts,
                            e.get("side"),
                            e["price"],
                            e.get("size"),
                            e.get("fee_rate_bps"),
                            {
                                k: hashlib.sha256(
                                    str(event[k]).lower().encode()
                                ).hexdigest()
                                for k, pattern in (
                                    ("transaction_hash", r"0x[0-9a-fA-F]{64}"),
                                    (
                                        "trade_id",
                                        r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}",
                                    ),
                                )
                                if re.fullmatch(pattern, str(event.get(k, "")))
                            },
                        ]
                    )
                elif kind == "best_bid_ask":
                    result.append(["q", i, ts, e["best_bid"], e["best_ask"]])
                elif kind == "tick_size_change":
                    result.append(
                        ["x", i, ts, e.get("old_tick_size"), e.get("new_tick_size")]
                    )
        return result


@dataclass
class Depth:
    sides: list | None = None
    venue_ms: int | None = None
    last_ns: int | None = None
    top: list | None = None

    def apply(self, update, wall):
        kind, _, ts, *body = update
        if kind not in ("s", "d", "q"):
            return
        if kind == "q":
            return  # Separate BBO observation, never invents level size.
        if ts is None or self.venue_ms is not None and ts < self.venue_ms:
            self.sides = None
            self.top = None
            return
        self.venue_ms = ts
        self.last_ns = wall
        if kind == "s":
            sides = [{p: z for p, z in rows if z != "0"} for rows in body]
            if any(len({p for p, _ in rows}) != len(rows) for rows in body):
                self.sides = None
                return
            self.sides = sides
            self.top = None
        elif self.sides is not None:
            for side, p, z, b, a in body[0]:
                levels = self.sides[0 if side == "BUY" else 1]
                if z == "0":
                    levels.pop(p, None)
                else:
                    levels[p] = z
                self.top = [b, a] if b is not None and a is not None else None

    def levels(self, mirror=False):
        if self.sides is None:
            return None
        bids, asks = [
            sorted(((Decimal(p), z) for p, z in side.items()), reverse=i == 0)
            for i, side in enumerate(self.sides)
        ]
        b = bids[0][0] if bids else Decimal(0)
        a = asks[0][0] if asks else Decimal(1)
        if b >= a or self.top and [b, a] != [Decimal(x) for x in self.top]:
            return None
        if mirror:
            bids, asks = ([(1 - p, z) for p, z in asks], [(1 - p, z) for p, z in bids])
        return {
            name: [[format(p, "f"), z] for p, z in rows]
            for name, rows in (("bids", bids), ("asks", asks))
        }


@dataclass
class Ledger:
    universe: Universe
    depths: dict = field(default_factory=dict)
    counts: dict = field(default_factory=lambda: {s: Counter() for s in STUDIES})
    latest: dict = field(default_factory=dict)
    mirror: dict = field(default_factory=dict)

    def ingest(self, wall, updates):
        for event in updates:
            kind, i = event[:2]
            s = self.universe.studies[i]
            self.counts[s][kind] += 1
            self.latest[s] = wall
            if kind in ("m", "b"):
                self.mirror.setdefault(i, {})[kind] = [wall, *event[2:]]
            if kind in ("s", "d"):
                self.depths.setdefault(i, Depth()).apply(event, wall)

    def checkpoint(self):
        return [
            [i, d.venue_ms, d.last_ns, d.top, *[list(side.items()) for side in d.sides]]
            for i, d in self.depths.items()
            if d.sides is not None
        ]


def pack_block(rows):
    """Group fields for compression but preserve every receive clock, event and frame boundary."""
    if len(rows) == 1:
        return rows[0]
    tags = []
    clocks = []
    drifts = []
    payloads = []
    order = []
    columns = {}
    wall0 = mono0 = 0
    for typ, wall, mono, payload in rows:
        dw = wall - wall0
        tags.append(typ)
        clocks.append(dw)
        drifts.append(mono - mono0 - dw)
        wall0, mono0 = wall, mono
        if typ != "frame":
            payloads.append(payload)
            continue
        payloads.append(len(payload))
        for kind, i, venue, *values in payload:
            order.append(kind)
            indices, venue_offsets, fields = columns.setdefault(kind, ([], [], []))
            indices.append(i)
            venue_offsets.append(None if venue is None else venue - wall // 1_000_000)
            fields.append(values)
    return {
        "column_block": 1,
        "tags": tags,
        "clocks": clocks,
        "drifts": drifts,
        "payloads": payloads,
        "order": "".join(order),
        "columns": columns,
    }


def unpack_block(doc):
    if isinstance(doc, list):
        yield doc
        return
    if doc.get("column_block") != 1:
        raise ValueError("unknown tape block")
    order = iter(doc["order"])
    columns = {k: iter(zip(*v, strict=True)) for k, v in doc["columns"].items()}
    wall = mono = 0
    for typ, dw, drift, payload in zip(
        doc["tags"], doc["clocks"], doc["drifts"], doc["payloads"], strict=True
    ):
        wall += dw
        mono += dw + drift
        if typ == "frame":
            events = []
            for _ in range(payload):
                kind = next(order)
                i, offset, values = next(columns[kind])
                events.append(
                    [
                        kind,
                        i,
                        None if offset is None else wall // 1_000_000 + offset,
                        *values,
                    ]
                )
            payload = events
        yield [typ, wall, mono, payload]
    if next(order, None) is not None or any(
        next(col, None) is not None for col in columns.values()
    ):
        raise ValueError("tape block event count mismatch")


class Segment:
    """Each block is a complete checksummed zstd frame; a torn final block remains detectable."""

    def __init__(self, home, start, mono, ledger, session, last_confirmed):
        self.start = start
        directory = home / "universes"
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        mapping = directory / (ledger.universe.digest + ".json.zst")
        if not mapping.exists():
            tmp = mapping.with_suffix(".tmp")
            tmp.write_bytes(
                zstandard.ZstdCompressor(level=9, write_checksum=True).compress(
                    raw(ledger.universe.markets)
                )
            )
            tmp.replace(mapping)
        self.buffer = []
        self.buffer_events = 0
        self.z = zstandard.ZstdCompressor(level=6, write_checksum=True)
        folder = home / "segments"
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path = folder / f"{start:020d}.jsonl.zst.open"
        self.out = self.path.open("xb")
        self.bytes = 0
        self.clock = time.monotonic()
        self.add(
            [
                "header",
                start,
                mono,
                dict(
                    schema=1,
                    source=WS,
                    session=session,
                    market_sha256=ledger.universe.digest,
                    market_count=len(ledger.universe.markets),
                    checkpoints=ledger.checkpoint(),
                    mirror=ledger.mirror,
                    last_confirmed_ns=last_confirmed,
                ),
            ]
        )
        self.flush()

    def add(self, entry):
        self.buffer.append(entry)
        self.buffer_events += max(1, len(entry[3])) if entry[0] == "frame" else 1
        if self.buffer_events >= 2048 or time.monotonic() - self.clock >= 2:
            self.flush()

    def flush(self):
        if self.buffer:
            packed = self.z.compress(raw(pack_block(self.buffer)) + b"\n")
            self.out.write(packed)
            self.out.flush()
            self.bytes += len(packed)
            self.buffer.clear()
            self.buffer_events = 0
            self.clock = time.monotonic()

    def close(self, wall, mono, confirmed, why):
        self.add(["end", wall, mono, dict(reason=why, confirmed_ns=confirmed)])
        self.flush()
        self.out.close()
        self.path.rename(self.path.with_suffix(""))


def entries(path):
    # Decompress block-by-block so interrupted tails cannot become valid observations.
    obj = zstandard.ZstdDecompressor().decompressobj()
    buf = bytearray()
    partial_frame = False
    with path.open("rb") as f:
        while chunk := f.read(128_000):
            while chunk:
                partial_frame = True
                buf.extend(obj.decompress(chunk))
                if not obj.eof:
                    break
                for line in buf.splitlines():
                    yield from unpack_block(json.loads(line))
                buf.clear()
                partial_frame = False
                chunk = obj.unused_data
                obj = zstandard.ZstdDecompressor().decompressobj()
    if partial_frame and path.suffix == ".zst":
        raise ValueError("truncated sealed zstd frame")
    # A current or crash-interrupted frame may be incomplete; previous blocks remain usable.


def replay(home, token, at_ns):
    files = [
        p
        for p in (home / "segments").glob("*.jsonl.zst*")
        if p.name.split(".")[0].isdigit() and int(p.name.split(".")[0]) <= at_ns
    ]
    if not files:
        return {"state": "unknown", "reason": "no_segment_before_time"}
    path = max(files, key=lambda p: p.name)
    depth = Depth()
    token_i = None
    current = None
    confirmed = 0
    mirror = False
    seen_frame = False
    direct = {}
    for typ, wall, mono, payload in entries(path):
        if typ == "header":
            if "markets" in payload:
                markets = payload[
                    "markets"
                ]  # Initial live segments carried the mapping in their headers.
            else:
                sha = payload["market_sha256"]
                if not re.fullmatch("[0-9a-f]{64}", sha):
                    raise ValueError("invalid market digest")
                packed = (home / "universes" / (sha + ".json.zst")).read_bytes()
                markets = json.loads(
                    zstandard.ZstdDecompressor().decompress(
                        packed, max_output_size=12 << 20
                    )
                )
            u = Universe(markets)
            if u.digest != payload["market_sha256"]:
                raise ValueError("changed market mapping")
            meta = u.tokens.get(token)
            if not meta:
                return {"state": "unknown", "reason": "asset_not_subscribed"}
            m = u.markets[u.market_index[meta["i"]]]
            canonical = m["tokens"][m["canonical"]]
            token_i = u.tokens[canonical]["i"]
            mirror = token != canonical
            mirror_token = m["tokens"][1 - m["canonical"]]
            mirror_i = u.tokens[mirror_token]["i"]
            direct = dict(payload.get("mirror", {}).get(str(mirror_i), {}))
            current = payload["session"]
            confirmed = payload.get("last_confirmed_ns") or 0
            for i, ts, last, top, bids, asks in payload["checkpoints"]:
                if i == token_i:
                    depth = Depth([dict(bids), dict(asks)], ts, last, top)
        elif typ in ("frame", "heartbeat"):
            confirmed = max(confirmed, wall)
            if wall <= at_ns and typ == "frame":
                for item in payload:
                    if item[1] == mirror_i and item[0] in ("m", "b"):
                        direct[item[0]] = [wall, *item[2:]]
                    if item[1] == token_i:
                        depth.apply(item, wall)
            elif wall > at_ns:
                seen_frame = True
                break
        elif typ == "end":
            confirmed = payload.get("confirmed_ns") or confirmed
    if at_ns > confirmed and not seen_frame:
        return {
            "state": "unknown",
            "reason": "after_last_confirmed_receive",
            "confirmed_ns": confirmed,
        }
    levels = depth.levels(mirror)
    opposite = depth.levels(True)
    proof = direct.get("m")
    proof_summary = None
    if proof is not None:
        received, venue, bid, ask = proof
        top = (
            [(opposite[side] or [None])[0] for side in ("bids", "asks")]
            if opposite is not None
            else None
        )
        proof_summary = dict(
            asset_id=mirror_token,
            received_ns=received,
            venue_ms=venue,
            bid=bid,
            ask=ask,
            age_ns=at_ns - received,
            same_venue_time=venue is not None and venue == depth.venue_ms,
            same_receive_time=received == depth.last_ns,
            matches_derived_top_and_sizes=(
                all(
                    a is None
                    and b is None
                    or a is not None
                    and b is not None
                    and [Decimal(v) for v in a] == [Decimal(v) for v in b]
                    for a, b in zip(top, [bid, ask])
                )
                if top is not None
                else None
            ),
        )
    evidence = dict(
        session=current,
        mirror=mirror,
        mirror_asset_id=mirror_token,
        direct_mirror_top=proof_summary,
        direct_mirror_bbo_without_size=direct.get("b"),
        full_mirror_depth_observed=False,
    )
    if levels is None:
        return dict(state="unknown", reason="no_valid_depth_snapshot", **evidence)
    return dict(
        state="observed",
        depth_source="mirrored_canonical" if mirror else "canonical_ws_l2",
        book_updated_ns=depth.last_ns,
        venue_book_ms=depth.venue_ms,
        **evidence,
        **levels,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--token", required=True)
    parser.add_argument("--at-ns", required=True, type=int)
    args = parser.parse_args()
    print(json.dumps(replay(ROOT / "recorder", args.token, args.at_ns)))
