"""Audit every registered BTC 5m window against the 72 sealed crypto summaries."""

import argparse
import csv
from datetime import UTC, datetime
from hashlib import sha256
import json
import sys

from .aug31_trade_gap import read_sources
from .stale_scan import DAYS, REVISION, accepted


def windows():
    inputs = sha256()
    cids = set()
    rows = []
    for day in DAYS:
        for hour in range(24):
            label = f"{day}T{hour:02d}"
            hour_ms = (
                int(datetime.fromisoformat(label).replace(tzinfo=UTC).timestamp())
                * 1000
            )
            manifest, summary, part, proof = read_sources(label)
            for name in ("local_manifest_sha256", "summary_sha256", "mask_sha256"):
                inputs.update(bytes.fromhex(proof[name]))
            if summary["outside"] or summary["inside"] != proof["rows"]:
                raise ValueError(f"Unexpected cross-hour observations at {label}")
            expected = list(range(hour_ms, hour_ms + 3_600_000, 300_000))
            targets = sorted(manifest["targets"], key=lambda t: t["start_ms"])
            if [t["start_ms"] for t in targets] != expected:
                raise ValueError(f"Unexpected target times at {label}")
            for t in targets:
                start = t["start_ms"]
                market = t["market"]
                slug = f"btc-updown-5m-{start // 1000}"
                if (
                    market is None
                    or market["start_ms"] != start
                    or market["slug"] != slug
                    or t["slug"] != slug
                    or market["cid"] in cids
                    or accepted(market, start) != t["acceptance_known"]
                ):
                    raise ValueError(
                        f"Inconsistent market identity or lifecycle at {slug}"
                    )
                cid = market["cid"]
                cids.add(cid)
                key = cid.removeprefix("0x")
                minutes = summary["btc"].get(key, [[0, 0, 0]] * 5)
                _, any_mask, book_mask, trade_mask = part["markets"].get(
                    key, [0, 0, 0, 0]
                )
                if len(minutes) != 5 or any(len(v) != 3 or min(v) < 0 for v in minutes):
                    raise ValueError(f"Invalid minute counts at {slug}")
                fields = dict(
                    day=day,
                    slug=slug,
                    condition_id=cid,
                    lifecycle_confirmed=t["acceptance_known"],
                )
                offset = (start - hour_ms) // 60_000
                for i, (other, book, trade) in enumerate(minutes):
                    bit = 1 << (offset + i)
                    if (
                        bool(any_mask & bit),
                        bool(book_mask & bit),
                        bool(trade_mask & bit),
                    ) != (bool(other + book + trade), bool(book), bool(trade)):
                        raise ValueError(
                            f"Market masks disagree at {slug} minute {i + 1}"
                        )
                    fields.update(
                        {
                            f"rows_m{i + 1}": other + book + trade,
                            f"book_m{i + 1}": book,
                            f"trade_m{i + 1}": trade,
                        }
                    )
                    if not (other or book or trade) and not (
                        summary["category_mask"] & bit
                    ):
                        raise ValueError(
                            f"Category also silent at {slug} minute {i + 1}"
                        )
                rows.append(fields)
    return rows, inputs.hexdigest()


def day_totals(rows):
    by_kind = {}
    for kind in ("rows", "book", "trade"):
        histogram = [0] * 6
        missing = [0] * 5
        for row in rows:
            counts = [row[f"{kind}_m{i + 1}"] for i in range(5)]
            histogram[sum(v > 0 for v in counts)] += 1
            for i, v in enumerate(counts):
                missing[i] += v == 0
        by_kind[kind] = dict(
            windows_by_minutes_observed_0_to_5=histogram,
            missing_minutes_by_position=missing,
        )
    return dict(
        windows=len(rows),
        lifecycle_confirmed=sum(r["lifecycle_confirmed"] for r in rows),
        unconfirmed=[r["slug"] for r in rows if not r["lifecycle_confirmed"]],
        coverage=by_kind,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--windows",
        action="store_true",
        help="output the 864 underlying windows as CSV",
    )
    args = parser.parse_args()
    rows, digest = windows()
    if args.windows:
        writer = csv.DictWriter(sys.stdout, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        return
    result = dict(
        archive_revision=REVISION,
        ordered_input_hashes_sha256=digest,
        whole_period=day_totals(rows),
        days={day: day_totals([r for r in rows if r["day"] == day]) for day in DAYS},
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
