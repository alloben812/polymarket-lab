"""Extend the frozen six-category receipt using 11 additional local minute masks per day."""

from collections import Counter
from functools import reduce
from hashlib import sha256
import json
from operator import or_
from pathlib import Path

from .aug31_six_categories import CATEGORIES, POST, PRE, category_counts, group
from .aug31_trade_gap import read_sources
from .stale_scan import OUT, REVISION


SIX = Path(__file__).with_name("aug31_six_categories.json")
SIX_SHA = "5860ae78679237cc07870b977bc3033b1284ff6c322ca3cae3dbfe375bce6d14"
FIELDS = {
    "pre_trade_markets": (3, PRE),
    "trade_markets_0044": (3, 1 << 44),
    "trade_markets_0045": (3, 1 << 45),
    "post_trade_markets": (3, POST),
    "post_quote_markets": (2, POST),
}


def inspect(six):
    hour = six["date_utc"] + "T00"
    raw = (OUT / "manifests" / f"{hour}.json").read_bytes()
    manifest = json.loads(raw)
    files = {r["category"]: r for r in manifest["files"]}
    if (
        manifest["hour"] != hour
        or manifest["revision"] != REVISION
        or len(files) != len(manifest["files"])
        or len(files) != 17
        or set(six["categories"]) != set(CATEGORIES)
        or not set(CATEGORIES) <= files.keys()
        or six["markets_in_multiple_categories"] != 0
    ):
        raise ValueError(
            f"Unexpected category manifest or six-category receipt at {hour}"
        )
    counts = {}
    inputs = {}
    for category, old in six["categories"].items():
        ref = old["input"]
        if (
            ref["local_manifest_sha256"] != sha256(raw).hexdigest()
            or ref["parquet_sha256"] != files[category]["sha256"]
        ):
            raise ValueError(f"Old receipt belongs to a different manifest at {hour}")
        counts[category] = {k: v for k, v in old.items() if k != "input"}

    seen = {name: set() for name in FIELDS}
    membership = Counter()
    for category in sorted(files.keys() - set(CATEGORIES)):
        _, summary, mask, ref = read_sources(hour, category)
        markets = mask["markets"]
        if (
            len(markets) != summary["markets"]
            or sum(r[0] for r in markets.values()) != ref["rows"]
            or reduce(or_, (r[1] for r in markets.values()), 0)
            != summary["category_mask"]
        ):
            raise ValueError(f"Minute masks disagree with {category} summary at {hour}")
        membership.update(markets.keys())
        for name, (field, interval) in FIELDS.items():
            seen[name].update(group(markets, field, interval))
        counts[category] = category_counts(markets)
        inputs[category] = [ref["summary_sha256"], ref["mask_sha256"]]

    totals = {}
    for name in FIELDS:
        old = sum(counts[c][name] for c in CATEGORIES)
        if name in six["combined"] and old != six["combined"][name]:
            raise ValueError(f"Six-category union differs for {name}")
        new = len(seen[name])
        totals[name] = dict(
            six_distinct=old,
            eleven_distinct=new,
            category_sum=sum(r[name] for r in counts.values()),
            distinct_min=max(old, new),
            distinct_max=old + new,
        )
    return dict(
        hour=hour,
        manifest_sha256=sha256(raw).hexdigest(),
        categories=counts,
        totals=totals,
        overlapping_cids_within_eleven=sum(v > 1 for v in membership.values()),
        input_summary_and_mask_sha256=inputs,
    )


def main():
    raw = SIX.read_bytes()
    if sha256(raw).hexdigest() != SIX_SHA:
        raise ValueError("Six-category receipt changed")
    old = json.loads(raw)
    if old["archive_revision"] != REVISION:
        raise ValueError("Six-category revision changed")
    result = {label: inspect(old[label]) for label in ("source_day", "control_day")}
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
