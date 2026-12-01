"""Check the receive-minute trade gap across the 17 Aug 26 categories and the previous hour."""

from functools import reduce
from hashlib import sha256
import json
from operator import or_

from .aug31_trade_gap import read_sources
from .stale_scan import OUT, REVISION


FULL = (1 << 60) - 1
TAIL = FULL ^ 7
FIELDS = {
    "trades_00_02": (3, 7),
    "trades_02": (3, 1 << 2),
    "trades_03": (3, 1 << 3),
    "trades_59": (3, 1 << 59),
    "trades_03_59": (3, TAIL),
    "quotes_02": (2, 1 << 2),
    "quotes_03": (2, 1 << 3),
    "quotes_03_59": (2, TAIL),
}


def inspect(hour):
    manifest = json.loads((OUT / "manifests" / (hour + ".json")).read_bytes())
    categories = [x["category"] for x in manifest["files"]]
    if len(set(categories)) != 17 or len(categories) != 17:
        raise ValueError(f"Expected 17 distinct published partitions at {hour}")
    unions = {key: set() for key in FIELDS}
    trade_minutes = quote_minutes = 0
    results, inputs = {}, {}
    for c in sorted(categories):
        _, summary, mask, ref = read_sources(hour, c)
        rows = mask["markets"]
        if (
            len(rows) != summary["markets"]
            or sum(v[0] for v in rows.values()) != ref["rows"]
            or reduce(or_, (v[1] for v in rows.values()), 0) != summary["category_mask"]
        ):
            raise ValueError(f"Inconsistent category summary: {hour}, {c}")
        trades = reduce(or_, (v[3] for v in rows.values()), 0)
        quotes = reduce(or_, (v[2] for v in rows.values()), 0)
        trade_minutes |= trades
        quote_minutes |= quotes
        counts = {}
        for label, (field, bits) in FIELDS.items():
            cids = {cid for cid, fields in rows.items() if fields[field] & bits}
            unions[label].update(cids)
            counts[label] = len(cids)
        results[c] = dict(
            last_trade_minute=trades.bit_length() - 1 if trades else None,
            trade_minutes=trades.bit_count(),
            **counts,
        )
        inputs[c] = ref
    return dict(
        hour=hour,
        category_counts=results,
        unique_cids={key: len(values) for key, values in unions.items()},
        minutes_with_trades=[n for n in range(60) if trade_minutes & (1 << n)],
        minutes_with_quotes=[n for n in range(60) if quote_minutes & (1 << n)],
        input_bundle_sha256=sha256(
            json.dumps(inputs, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
    )


def report():
    control = inspect("2026-08-26T03")
    gap = inspect("2026-08-26T04")
    if control["category_counts"].keys() != gap["category_counts"].keys():
        raise ValueError("Control and gap hours use different categories")
    return dict(revision=REVISION, control=control, gap=gap)


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
