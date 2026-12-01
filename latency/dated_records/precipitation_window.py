"""Compare an observed Central Park CLI with the nearest before/after direct C-12 books."""

import argparse
from collections import Counter
from decimal import Decimal, InvalidOperation
import gzip
from hashlib import sha256
import io
import json
from pathlib import Path
import sqlite3
from types import SimpleNamespace

import zstandard
from .iem import product_rows
from .precipitation_registry import canonical, stamp, utc
from latency.run import DATA, write_json

CODE = Path(__file__).resolve().parent
REGISTRY = CODE / "precipitation_registry_20261201.json"
PRODUCT = "202611302154-KOKX-CDUS41-CLINYC"
LIMIT = Decimal("0.985")
CENT = Decimal("0.05")


def millis(text):
    return round(stamp(text) * 1000)


def manifest(cutoff_ms, iem):
    c = sqlite3.connect(
        (iem / "evidence.sqlite").resolve().as_uri() + "?mode=ro", uri=True
    )
    try:
        c.execute("BEGIN")
        rows = []
        for p in product_rows(SimpleNamespace(conn=c)):
            if (
                p["pil"] != "CLINYC"
                or not p["station_checked"]
                or p["station"] != "CENTRAL PARK NY"
                or not p["november"]
                or millis(p["first_text_seen_utc"]) > cutoff_ms
            ):
                continue
            raw = (iem / "products" / (p["text_sha256"] + ".txt")).read_bytes()
            if sha256(raw).hexdigest() != p["text_sha256"]:
                raise ValueError("IEM text hash changed")
            rows.append(
                {
                    k: p[k]
                    for k in (
                        "product_id",
                        "station",
                        "pil",
                        "period",
                        "issued_utc",
                        "decision_protocol_utc",
                        "first_text_seen_utc",
                        "text_sha256",
                        "precip_inches",
                        "value_status",
                        "correction",
                    )
                }
            )
        return sorted(
            rows,
            key=lambda r: (r["issued_utc"], r["first_text_seen_utc"], r["text_sha256"]),
        )
    finally:
        c.close()


def label_history(leg, rows, target):
    hi = leg["upper_exclusive"]
    if hi is None:
        return {
            "state": "no_upper_bound",
            "dead_by_publication": False,
            "dead_known_on_mac": False,
        }
    threshold = Decimal(hi) + CENT
    prior = [r for r in rows if r["issued_utc"] <= target["issued_utc"]]
    if any(r["station"] != "CENTRAL PARK NY" or r["pil"] != "CLINYC" for r in prior):
        raise ValueError("wrong weather series")
    # A disagreement between versions of the same bulletin cannot establish an
    # earlier threshold crossing unless all observed versions meet it.
    groups = {}
    for r in prior:
        groups.setdefault(r["product_id"], []).append(r)

    def qualifies(r):
        return (
            r["value_status"] == "numeric" and Decimal(r["precip_inches"]) >= threshold
        )

    uncertain = [
        k
        for k, v in groups.items()
        if any(qualifies(r) for r in v) and not all(qualifies(r) for r in v)
    ]
    crossings = [x for v in groups.values() if all(qualifies(r) for r in v) for x in v]
    first = (
        min(crossings, key=lambda r: (r["issued_utc"], r["first_text_seen_utc"]))
        if crossings
        else None
    )
    locally_known = [
        r
        for r in crossings
        if r["first_text_seen_utc"] <= target["first_text_seen_utc"]
        and r["decision_protocol_utc"] <= target["first_text_seen_utc"]
    ]
    local = min((r["first_text_seen_utc"] for r in locally_known), default=None)
    return {
        "threshold_inches": str(threshold),
        "state": "conflicting_revisions"
        if uncertain
        else "crossed_in_retained_history"
        if first
        else "no_observed_crossing",
        "conflicting_bulletins": uncertain,
        "first_qualifying_issuance": first,
        "dead_by_publication": None if uncertain else bool(first),
        "dead_known_on_mac": None if uncertain else bool(locally_known),
        "mac_knew_at_protocol_mark": any(
            r["first_text_seen_utc"] <= target["decision_protocol_utc"]
            for r in locally_known
        )
        if not uncertain
        else None,
        "first_local_receipt_utc": local,
        "first_local_product_ids": sorted(
            {
                r["product_id"]
                for r in locally_known
                if r["first_text_seen_utc"] == local
            }
        ),
    }


def depth(book, cid, token, packet, tick):
    if book.get("asset_id") != token or book.get("market") != cid:
        raise ValueError("direct CLOB identity mismatch")
    sent, received = packet["sent_ms"], packet["received_ms"]
    if not tick * 60000 <= sent <= received <= (tick + 1) * 60000:
        raise ValueError("receipt outside capture minute")
    venue = int(book["timestamp"])
    if venue <= 0:
        raise ValueError("missing venue timestamp")
    sides = {}
    for key in ("bids", "asks"):
        if not isinstance(book.get(key), list):
            raise ValueError("incomplete direct book")
        levels = {}
        for entry in book[key]:
            if not isinstance(entry, list) or len(entry) != 2:
                raise ValueError("bad CLOB level")
            price, qty = map(Decimal, entry)
            if (
                not price.is_finite()
                or not qty.is_finite()
                or not (0 < price < 1)
                or qty <= 0
                or price in levels
            ):
                raise ValueError("invalid or duplicate CLOB level")
            levels[price] = qty
        sides[key] = levels
    if sides["bids"] and sides["asks"] and max(sides["bids"]) >= min(sides["asks"]):
        raise ValueError("crossed direct depth")
    asks = sorted(sides["asks"].items())
    allowed = [(p, z) for p, z in asks if p <= LIMIT]
    return {
        "cid": cid,
        "token": token,
        "source": "CLOB /books direct",
        "sent_ms": sent,
        "received_ms": received,
        "venue_ms": venue,
        "book_sha256": sha256(canonical(book)).hexdigest(),
        "clob_hash": book.get("hash"),
        "best_ask": str(asks[0][0]) if asks else None,
        "best_ask_shares": str(asks[0][1]) if asks else None,
        "all_ask_levels": len(asks),
        "all_bid_levels": len(sides["bids"]),
        "levels_at_or_below_limit": [[str(p), str(z)] for p, z in allowed],
        "shares_at_or_below_limit": str(sum((z for _, z in allowed), Decimal(0))),
        "cost_usd_at_or_below_limit": str(sum((p * z for p, z in allowed), Decimal(0))),
        "request_elapsed_ms": received - sent,
        "venue_age_at_receipt_ms": received - venue,
        "sent_utc": utc(sent),
        "received_utc": utc(received),
        "venue_utc": utc(venue),
    }


def c12_minute(path, tick, assets):
    raw = path.read_bytes()
    rows = []
    faults = {}
    start = end = None
    token_bytes = [t.encode() for t in assets]
    seen = set()
    with (
        zstandard.ZstdDecompressor().stream_reader(io.BytesIO(raw)) as reader,
        io.BufferedReader(reader) as lines,
    ):
        for line in lines:
            if line.startswith(b'{"type":"start",'):
                if start is not None:
                    raise ValueError("duplicate minute header")
                start = json.loads(line)
            elif line.startswith(b'{"type":"end",'):
                if end is not None:
                    raise ValueError("duplicate minute footer")
                end = json.loads(line)
            elif line.startswith(b'{"type":"books",') and any(
                t in line for t in token_bytes
            ):
                if end is not None:
                    raise ValueError("books after sealed minute")
                packet = json.loads(line)
                for book in packet["books"]:
                    t = book.get("asset_id")
                    if t not in assets:
                        continue
                    if t in seen:
                        faults[t] = "duplicate token in minute"
                        continue
                    seen.add(t)
                    try:
                        obs = depth(book, assets[t], t, packet, tick)
                    except (KeyError, InvalidOperation, ValueError, TypeError) as exc:
                        faults[t] = str(exc)
                        continue
                    rows.append(obs)
    if not start or not end or start["minute"] != tick or end["minute"] != tick:
        raise ValueError("unsealed or mismatched C12 minute")
    for t, cid in assets.items():
        if cid in end.get("routing_conflict_cids", ()):
            faults[t] = "routing conflict"
    for r in rows:
        if r["received_ms"] > end["finished_ms"]:
            faults[r["token"]] = "response after minute footer"
    return {
        "minute": tick,
        "bytes": len(raw),
        "sha256": sha256(raw).hexdigest(),
        "books_complete": end.get("books_complete"),
        "routing_or_depth_faults": faults,
        "books": [r for r in rows if r["token"] not in faults],
    }


def capture(start_ms, stop_ms, source_cutoff, root=DATA):
    reg = json.loads(REGISTRY.read_bytes())
    event = next(e for e in reg["events"] if e["event_id"] == "1283559")
    legs = event["markets"]
    # Direct YES and NO are independent observations. Neither is reconstructed from the opposite bid.
    assets = {
        m[key]: m["condition_id"] for m in legs for key in ("yes_token", "no_token")
    }
    scans = []
    missing = []
    for tick in range(start_ms // 60000, (stop_ms + 59999) // 60000):
        path = root / "rewards/minutes" / f"{tick}.jsonl.zst"
        if not path.exists():
            missing.append(tick)
            continue
        scans.append(c12_minute(path, tick, assets))
    return {
        "scan_start_utc": utc(start_ms),
        "scan_end_exclusive_utc": utc(stop_ms),
        "source_cutoff_utc": utc(source_cutoff),
        "registry_sha256": sha256(REGISTRY.read_bytes()).hexdigest(),
        "legs": [
            {
                k: m[k]
                for k in (
                    "market_id",
                    "condition_id",
                    "yes_token",
                    "no_token",
                    "group_item_title",
                    "upper_exclusive",
                )
            }
            for m in legs
        ],
        "publications": manifest(source_cutoff, root / "dated-records/iem"),
        "scans": scans,
        "missing_minutes": missing,
    }


def nearest(observations, mark):
    before = max(
        (x for x in observations if x["received_ms"] <= mark),
        key=lambda x: x["received_ms"],
        default=None,
    )
    after = min(
        (x for x in observations if x["received_ms"] > mark),
        key=lambda x: x["received_ms"],
        default=None,
    )

    def signed(row):
        if row is None:
            return None
        return {
            **row,
            "receipt_minus_mark_ms": row["received_ms"] - mark,
            "venue_minus_mark_ms": row["venue_ms"] - mark,
            "request_straddles_mark": row["sent_ms"] <= mark < row["received_ms"],
        }

    return {
        "before_or_at": signed(before),
        "strictly_after": signed(after),
        "direct_receipt_at_mark": bool(before and before["received_ms"] == mark),
    }


def report(bundle, product, revision=None):
    if sha256(REGISTRY.read_bytes()).hexdigest() != bundle["registry_sha256"]:
        raise ValueError("registry changed")
    rows = bundle["publications"]
    selected = [
        r
        for r in rows
        if r["product_id"] == product
        and (revision is None or r["text_sha256"] == revision)
    ]
    if len(selected) != 1:
        raise ValueError(
            "unseen or ambiguous bulletin revision; specify the retained text SHA"
        )
    target = selected[0]
    marks = {
        "protocol": millis(target["decision_protocol_utc"]),
        "mac_first_text": millis(target["first_text_seen_utc"]),
    }
    a, b = millis(bundle["scan_start_utc"]), millis(bundle["scan_end_exclusive_utc"])
    books = {}
    for s in bundle["scans"]:
        for r in s["books"]:
            if a <= r["received_ms"] < b:
                books.setdefault(r["token"], []).append(
                    {**r, "minute": s["minute"], "minute_sha256": s["sha256"]}
                )
    result = []
    for leg in bundle["legs"]:
        sides = {}
        for side in ("no", "yes"):
            obs = books.get(leg[side + "_token"], [])
            sides[side] = {
                "observed_direct_snapshots": len(obs),
                "at": {k: nearest(obs, v) for k, v in marks.items()},
            }
        result.append(
            {**leg, "cli_label": label_history(leg, rows, target), "books": sides}
        )
    return {
        "target": target,
        "marks_utc": {k: utc(v) for k, v in marks.items()},
        "eligible_price_limit": str(LIMIT),
        "scan_start_utc": bundle["scan_start_utc"],
        "scan_end_exclusive_utc": bundle["scan_end_exclusive_utc"],
        "sealed_c12_minutes": len(bundle["scans"]),
        "missing_c12_minutes": bundle["missing_minutes"],
        "market_routing_or_invalid_depth": sum(
            len(s["routing_or_depth_faults"]) for s in bundle["scans"]
        ),
        "source_cutoff_utc": bundle["source_cutoff_utc"],
        "recorded_november_cli_versions": len(rows),
        "recorded_november_dates": len({r["period"] for r in rows}),
        "value_status": dict(Counter(r["value_status"] for r in rows)),
        "observed_corrections": sum(r["correction"] for r in rows),
        "markets": result,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--capture", type=Path, help="save a new immutable offline subset")
    p.add_argument(
        "--inputs",
        type=Path,
        default=CODE / "precipitation_window_inputs_20261201.json.gz",
    )
    p.add_argument("--start", default="2026-11-30T20:45:00Z")
    p.add_argument("--end", default="2026-12-01T00:24:00Z")
    p.add_argument("--source-cutoff", default="2026-12-01T00:24:00Z")
    p.add_argument("--product", default=PRODUCT)
    p.add_argument("--revision")
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    if args.capture:
        data = capture(millis(args.start), millis(args.end), millis(args.source_cutoff))
        with args.capture.open("xb") as f:
            f.write(gzip.compress(canonical(data), mtime=0))
    else:
        data = json.loads(gzip.decompress(args.inputs.read_bytes()))
    result = report(data, args.product, args.revision)
    if args.output:
        write_json(args.output, json.loads(canonical(result)))
    else:
        print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
