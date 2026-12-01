"""Audit a published C12 table offline using coverage, small trade receipts and sampled listings."""

import argparse
from collections import Counter, defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
from math import isclose
from pathlib import Path
from statistics import median
import json

import zstandard

from latency.rewards.capture import ROOT, records


def check(test, message):
    if not test:
        raise ValueError(message)


def same(actual, expected):
    if expected is None:
        return actual is None
    return actual is not None and isclose(actual, expected, rel_tol=1e-10, abs_tol=1e-9)


def verify_coverage(report, ticks, root):
    ledger = {}
    with (root / "coverage.jsonl").open() as f:
        for line in f:
            row = json.loads(line)
            tick = row["minute"]
            if tick in ticks:
                check(tick not in ledger, f"duplicate ledger minute {tick}")
                ledger[tick] = row
    check(
        set(ledger) == set(ticks),
        "missing calendar minute in independent coverage ledger",
    )
    coverage = {r["minute"]: r for r in report["coverage"]}
    skipped = set(report["skipped_minutes"])
    check(
        len(coverage) == len(report["coverage"])
        and len(skipped) == len(report["skipped_minutes"])
        and set(coverage).isdisjoint(skipped)
        and set(coverage) | skipped == set(ticks),
        "book minutes do not partition the calendar",
    )
    check(
        sum(report["skipped_reasons"].values()) == len(skipped), "skipped reason counts"
    )
    missing_files = {
        t for t in ticks if not (root / "minutes" / f"{t}.jsonl.zst").is_file()
    }
    check(
        missing_files <= skipped
        and len(missing_files) == report["skipped_reasons"].get("missing_file", 0),
        "missing sealed book files",
    )
    for tick, r in coverage.items():
        s = ledger[tick]
        for key, field in (
            ("active", "eligible"),
            ("universe_closed", "universe_closed"),
            ("both_books", "both_books"),
            ("multi_closed", "multi_closed"),
            ("duplicate_current", "repeated_ids"),
            ("duplicate_multi", "multi_repeated_ids"),
        ):
            check(r[key] == s.get(field), f"coverage {key} at {tick}")
        full = s.get(
            "books_complete",
            bool(s["universe_closed"] and s["both_books"] == s["eligible"]),
        )
        check(r["complete_books"] == full, f"paired books at {tick}")
    pools = [
        r["observed_total_daily_pool"]
        for r in coverage.values()
        if r["universe_closed"]
    ]
    check(
        len(pools) == report["closed_universe_minutes"]
        and same(report["median_total_daily_pool_usd"], median(pools)),
        "pool median / current coverage",
    )
    return coverage, dict(
        current_closed=len(pools),
        current_and_multi_closed=sum(
            r["universe_closed"] and r["multi_closed"] is True
            for r in coverage.values()
        ),
        zero_recorded_book_pairs=sum(r.get("both_books") == 0 for r in ledger.values()),
        unknown_book_pair_counts=sum(
            r.get("both_books") is None for r in ledger.values()
        ),
        missing_book_files=len(missing_files),
    )


def verify_trades(report, ticks, root):
    total, digest = Counter(), sha256()
    missing = set(report["missing_trade_minutes"])
    check(
        missing <= set(ticks) and len(missing) == len(report["missing_trade_minutes"]),
        "trade window",
    )
    now_available = 0
    for tick in ticks:
        path = root / "trades" / f"{tick}.json.zst"
        if tick in missing:
            now_available += path.is_file()
            continue
        check(path.is_file(), f"missing published trade receipt {tick}")
        data = path.read_bytes()
        # Some of the older files have frames without an announced content size.
        with zstandard.ZstdDecompressor().stream_reader(data) as reader:
            s = json.load(reader)
        check(
            s["minute"] == tick
            and s["complete"]
            and s["bracket_latest_s"] >= (tick + 1) * 60
            and s["bracket_older_s"] < tick * 60,
            f"trade receipt {tick}",
        )
        total.update(s["counts"])
        digest.update(f"{tick}:".encode() + sha256(data).digest())
    check(
        len(ticks) - len(missing) == report["complete_public_trade_minutes"]
        and digest.hexdigest() == report["trade_inputs_sha256"],
        "trade input availability or hash changed",
    )
    return total, now_available


def verify_markets(report, ticks, coverage, prints):
    rows = {r["condition_id"]: r for r in report["markets"]}
    check(len(rows) == len(report["markets"]), "duplicate market")
    by_family = defaultdict(list)
    for cid, r in rows.items():
        seen, valid, affordable = (r[k] for k in ("seen", "valid", "affordable_valid"))
        hist = r["rate_minimum_band_cents"]
        check(
            0 <= affordable <= valid <= seen <= len(coverage)
            and 0 <= r["in_band"] <= valid
            and 0 <= r["positive_depth_minutes"] <= valid,
            f"minute counts {cid}",
        )
        check(
            sum(r["invalid_minutes"].values()) + valid == seen
            and sum(r["rate_source_minutes"].values())
            == sum(x["minutes"] for x in hist)
            == seen
            and all(
                x["rate"] >= 20
                and x["minimum"] > 0
                and x["band_cents"] > 0
                and x["minutes"] > 0
                for x in hist
            ),
            f"rate settings / validity {cid}",
        )
        accrued_days = r["snapshot_reward_usd_by_partial_utc_day"]
        days = {str(ticks.start // 1440), str((ticks.stop - 1) // 1440)}
        check(
            accrued_days.keys() <= r["first_valid_collateral_usd"].keys() <= days,
            f"UTC day keys {cid}",
        )
        accrued = sum(accrued_days.values())
        check(
            same(
                r["gross_usd_per_day_over_window"],
                accrued * 1440 / len(ticks) if affordable else None,
            )
            and same(
                r["gross_usd_per_day_on_valid_minutes"],
                accrued * 1440 / affordable if affordable else None,
            ),
            f"gross dollars and units {cid}",
        )
        if affordable:
            check(
                r["gross_daily_per_collateral_dollar_over_window"] + 1e-9
                >= r["gross_usd_per_day_over_window"] / 200,
                f"gross per collateral dollar {cid}",
            )
            check(
                0 < r["median_collateral_usd"] <= 200
                and 0
                <= r["share_on_affordable_valid_minutes"]
                <= r["one_competitor_share_on_affordable_valid_minutes"] + 1e-10
                <= 1 + 1e-10,
                f"capital / share {cid}",
            )
        expected = prints[cid] if report["complete_public_trade_minutes"] else None
        check(r["public_trades_observed"] == expected, f"public trade count {cid}")
        by_family[r["family"]].append(r)
    check(by_family.keys() <= report["families"].keys(), "family coverage")
    for family, r in report["families"].items():
        members = by_family[family]
        check(r["markets_R20"] == len(members), f"family count {family}")
        for key, field in (
            ("daily_per_dollar", "gross_daily_per_collateral_dollar_over_window"),
            ("rate_over_depth", "median_rate_over_qualifying_depth"),
            ("rate_over_all_depth", "median_rate_over_all_depth"),
        ):
            values = sorted(m[field] for m in members if m[field] is not None)
            n = len(values)
            stats = r[key]
            check(
                stats["n"] == n
                and same(stats["median"], median(values) if n else None)
                and same(stats["p10"], values[(n - 1) // 10] if n else None)
                and same(stats["p90"], values[(n - 1) * 9 // 10] if n else None),
                f"family {key} {family}",
            )
    key = "gross_daily_per_collateral_dollar_over_window"
    ranked = sorted(
        (c for c in rows if rows[c][key] is not None), key=lambda c: (-rows[c][key], c)
    )
    check(
        ranked[:20] == report["top20"],
        "top 20 (rate per collateral dollar, CID tie-break)",
    )
    return rows


def sample_rates(tick, path, coverage):
    day = datetime.fromtimestamp(tick * 60, UTC).date().isoformat()
    by_source = {"current": {}, "multi": {}}
    conflict = set()
    with records(path, skip_books=True) as raw:
        for row in raw:
            source = row["type"]
            if source not in by_source:
                continue
            data = by_source[source]
            for m in row["configs"] if source == "current" else row["markets"]:
                cid = m["condition_id"]
                rate = (
                    Decimal(str(m["total_daily_rate"]))
                    if source == "current"
                    else sum(
                        (
                            Decimal(str(p["rate_per_day"]))
                            for p in m["rewards_config"]
                            if str(p["start_date"])[:10]
                            <= day
                            <= str(p["end_date"])[:10]
                        ),
                        Decimal(0),
                    )
                )
                config = (
                    float(rate),
                    float(m["rewards_min_size"]),
                    float(m["rewards_max_spread"]),
                )
                if cid in data and data[cid] != config:
                    conflict.add(cid)
                data[cid] = config
    union = by_source["current"] | by_source["multi"]
    for cid in conflict:
        union.pop(cid)
    check(coverage["conflicting_config_ids"] == len(conflict), f"conflicts at {tick}")
    if coverage["universe_closed"]:
        check(
            same(
                coverage["observed_total_daily_pool"],
                sum(x[0] for x in union.values() if x[0] > 0),
            ),
            f"total dated rates at {tick}",
        )
    return {cid: config for cid, config in union.items() if config[0] >= 20}


def audit(path, root=ROOT):
    report = json.loads(path.read_bytes())
    plan = json.loads((root / "campaign.json").read_bytes())
    ticks = range(report["start"], report["end_exclusive"])
    check(
        ticks.start == plan["start_minute"]
        and len(ticks) in (120, 1440)
        and ticks.stop <= plan["end_minute"],
        "window outside campaign",
    )
    coverage, result = verify_coverage(report, ticks, root)
    prints, backfilled = verify_trades(report, ticks, root)
    rows = verify_markets(report, ticks, coverage, prints)
    sampled = defaultdict(Counter)
    selections = sorted(
        {
            ticks.start,
            ticks.start + 5,
            ticks.stop - 1,
            *[t for t in ticks if t % 1440 in (0, 1439)],
        }
        & coverage.keys()
    )
    for tick in selections:
        for cid, conf in sample_rates(
            tick, root / "minutes" / f"{tick}.jsonl.zst", coverage[tick]
        ).items():
            sampled[cid][conf] += 1
    for cid, counts in sampled.items():
        hist = rows[cid]["rate_minimum_band_cents"]
        published = {
            (h["rate"], h["minimum"], h["band_cents"]): h["minutes"] for h in hist
        }
        for (rate, size, band), n in counts.items():
            check(
                sum(
                    m
                    for (r, s, b), m in published.items()
                    if same(rate, r) and size == s and band == b
                )
                >= n,
                f"sampled rate/minimum/band {cid}",
            )
    rate_times_minutes = sum(
        Decimal(str(h["rate"])) * h["minutes"]
        for r in rows.values()
        for h in r["rate_minimum_band_cents"]
    )
    return dict(
        report_sha256=sha256(path.read_bytes()).hexdigest(),
        calendar=len(ticks),
        median_observed_all_daily_pools_on_closed_current=report[
            "median_total_daily_pool_usd"
        ],
        mean_observed_R20_daily_pools_over_all_calendar_minutes=float(
            rate_times_minutes / len(ticks)
        ),
        public_prints_for_ever_R20_CIDs=sum(prints[cid] for cid in rows),
        public_trade_minutes=report["complete_public_trade_minutes"],
        now_backfilled_trade_minutes=backfilled,
        markets=len(rows),
        sampled_listing_minutes=selections,
        sampled_settings=sum(sum(x.values()) for x in sampled.values()),
        top20=len(report["top20"]),
        **result,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    print(json.dumps(audit(parser.parse_args().report), indent=2))
