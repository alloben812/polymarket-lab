"""Recover witnessed opening depth from contiguous, verified sports archive hours."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from urllib.error import HTTPError

import pyarrow as pa
import pyarrow.compute as pc

from .frames import receive_key

WARMUP_MS = 100_000
HOUR_MS = 3_600_000
ORDER = ("received_ms", "sequence", "row_ordinal")


def validate_book(row):
    """An empty side is observed depth. A missing side or ambiguous level is unknown."""
    for side in ("bids", "asks"):
        levels = row.get(side)
        if not isinstance(levels, list):
            raise ValueError(f"full book lacks {side}")
        seen = set()
        for level in levels:
            try:
                price = Decimal(level["price"])
                size = Decimal(level["size"])
            except (KeyError, TypeError, ValueError, InvalidOperation) as exc:
                raise ValueError(f"invalid {side} depth") from exc
            if (
                not price.is_finite()
                or not size.is_finite()
                or not 0 <= price <= 1
                or size < 0
                or price in seen
            ):
                raise ValueError(f"invalid {side} depth")
            seen.add(price)


def _latest_books(rows, mapping, cutoff):
    """Inspect only the newest eligible snapshot of each exact market/token pair."""
    if not mapping:
        return {}, {}
    mask = pc.and_(
        pc.equal(rows["event_type"], "book"), pc.less_equal(rows["received_ms"], cutoff)
    )
    fields = ["market", "asset_id", *ORDER, "bids", "asks", "timestamp", "recv_lag_ms"]
    books = rows.select(fields).filter(mask)
    keys = books.select(["market", "asset_id", *ORDER])
    latest, errors = {}, {}
    for idx, row in enumerate(keys.to_pylist()):
        cid = row["market"]
        if cid not in mapping or row["asset_id"] != mapping[cid]["canonical_token"]:
            continue
        key = tuple(row[field] for field in ORDER)
        if None in key:
            errors[cid] = "incomplete snapshot provenance"
            continue
        if cid not in latest or key > latest[cid][0]:
            latest[cid] = (key, idx)
    result = {}
    for cid, (key, idx) in latest.items():
        [row] = books.slice(idx, 1).to_pylist()
        try:
            if receive_key(row) != key:
                raise ValueError(
                    "snapshot receipt does not match its timestamp and lag"
                )
            validate_book(row)
        except (ValueError, TypeError) as exc:
            errors[cid] = str(exc)
        if cid not in errors:
            result[cid] = key
    return result, errors


def _target_markets(rows, mapping, start):
    cols = rows.select(["market", "asset_id", "received_ms", "event_type"])
    within = pc.and_(
        pc.greater_equal(cols["received_ms"], start),
        pc.less(cols["received_ms"], start + HOUR_MS),
    )
    updates = pc.is_in(cols["event_type"], value_set=pa.array(["book", "price_change"]))
    pairs = cols.filter(pc.and_(within, updates)).group_by(
        ["market", "asset_id"], use_threads=False
    )
    return {
        row["market"]
        for row in pairs.aggregate([]).to_pylist()
        if row["market"] in mapping
        and row["asset_id"] == mapping[row["market"]]["canonical_token"]
    }


def check_partition(doc, label):
    if doc["hour"] != label.replace("T", "/") or doc["layout_check"] != "PASS":
        raise ValueError(f"incomplete historical partition {label}")
    sports = [f for f in doc["files"] if f.get("category") == "sports"]
    lean = [f["file"] for f in sports if f["role"] == "lean"]
    partners = [f["file"] for f in sports if f["role"] == "provenance"]
    required = []
    for unit, count in doc["layout_split"]["parts"].items():
        if unit == "sports" or unit.startswith("sports."):
            if not isinstance(count, int) or count < 1:
                raise ValueError(f"invalid sports part count in {label}")
            parts = [""] if count == 1 else [f".p{i}" for i in range(1, count + 1)]
            required.extend(f"{label}.{unit}{p}.parquet" for p in parts)
    expected = [f.removesuffix(".parquet") + ".provenance.parquet" for f in required]
    if (
        not lean
        or sorted(lean) != sorted(required)
        or sorted(partners) != sorted(expected)
    ):
        raise ValueError(f"historical sports shards incomplete for {label}")


def from_seed(rows, key):
    """Retain the seed itself, excluding other updates tied before it on receipt time."""
    received, sequence, ordinal = key
    after_tie = pc.or_(
        pc.greater(rows["sequence"], sequence),
        pc.and_(
            pc.equal(rows["sequence"], sequence),
            pc.greater_equal(rows["row_ordinal"], ordinal),
        ),
    )
    keep = pc.or_(
        pc.greater(rows["received_ms"], received),
        pc.and_(pc.equal(rows["received_ms"], received), after_tie),
    )
    return rows.filter(keep)


def extend_opening_history(
    arc, hour, all_rows, mapping, *, warmup_hours, max_extra_hours
):
    """Return extra raw observations for recovered markets, plus a JSON-ready audit.

    The caller has already read every hour from target minus warmup through its
    valuation tail. Archive.hour checks file hashes and joins provenance. Earlier
    hours are read once, newest first, and only for markets still missing a seed.
    A missing partition or a change of canonical asset breaks that market's chain.
    """
    if not 1 <= warmup_hours <= 24 or not 0 <= max_extra_hours <= 24 - warmup_hours:
        raise ValueError("total opening history must be between 1 and 24 hours")
    target = datetime.fromisoformat(hour).replace(tzinfo=UTC)
    start = int(target.timestamp()) * 1000
    active = _target_markets(all_rows, mapping, start)
    initial, reasons = _latest_books(
        all_rows, {cid: mapping[cid] for cid in active}, start - WARMUP_MS
    )
    pending = active - initial.keys()
    candidates = len(pending)
    pending -= reasons.keys()
    chunks = {cid: [] for cid in pending}
    seeds, generations, extra = {}, {}, []
    for n in range(warmup_hours + 1, warmup_hours + max_extra_hours + 1):
        if not pending:
            break
        stamp = target - timedelta(hours=n)
        label = stamp.strftime("%Y-%m-%dT%H")
        try:
            rows, doc = arc.hour(label, sorted(pending))
        except HTTPError as exc:
            if exc.code not in (404, 410):
                raise
            reasons.update({cid: f"missing partition {label}" for cid in pending})
            break
        check_partition(doc, label)
        generations[label] = doc["generation"]
        q = pa.array(sorted(pending), type=pa.binary(32))
        cmap = arc.canonical(doc)
        subset = cmap.filter(pc.is_in(cmap["market"], value_set=q)).to_pylist()
        actual = {r["market"]: r for r in subset}
        if len(actual) != len(subset):
            raise ValueError("duplicate historical canonical map entry")
        present = (
            set(pc.unique(rows["market"]).to_pylist()) if rows is not None else set()
        )
        begin = int(stamp.timestamp()) * 1000
        for cid in sorted(pending):
            if cid not in actual or any(
                actual[cid][k] != mapping[cid][k]
                for k in ("canonical_token", "complement_token")
            ):
                reasons[cid] = f"canonical pair unavailable or changed in {label}"
                pending.remove(cid)
                chunks.pop(cid)
                continue
            if cid not in present:
                continue
            market_rows = rows.filter(pc.equal(rows["market"], cid))
            # A receipt outside its source hour invalidates the assumed join to
            # adjacent partitions. Do not certify this market across an overlap.
            clock = market_rows["received_ms"]
            if (
                clock.null_count
                or pc.min(clock).as_py() < begin
                or pc.max(clock).as_py() >= begin + HOUR_MS
            ):
                reasons[cid] = f"receipt outside historical partition {label}"
                pending.remove(cid)
                chunks.pop(cid)
                continue
            found, invalid = _latest_books(
                market_rows, {cid: mapping[cid]}, start - WARMUP_MS
            )
            if cid in invalid:
                reasons[cid] = f"{label}: {invalid[cid]}"
                pending.remove(cid)
                chunks.pop(cid)
                continue
            if cid not in found:
                chunks[cid].append(market_rows)
                continue
            key = found[cid]
            extra.append(from_seed(market_rows, key))
            extra.extend(chunks.pop(cid))
            pending.remove(cid)
            seeds[cid.hex()] = dict(
                hour=label, received_ms=key[0], sequence=key[1], row_ordinal=key[2]
            )
    for cid in pending:
        reasons.setdefault(cid, "history limit reached without a witnessed snapshot")
    audit = dict(
        searched_hours=list(generations),
        partition_generations=generations,
        candidate_markets=candidates,
        recovered_markets=len(seeds),
        unresolved_markets=len(reasons),
        seed_by_market=seeds,
        unresolved_reasons={cid.hex(): why for cid, why in sorted(reasons.items())},
    )
    if not extra:
        return None, audit
    order = [(k, "ascending") for k in ("market", *ORDER)]
    return pa.concat_tables(extra).sort_by(order), audit
