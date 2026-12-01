"""Verify the sealed second day and the ordered two-day cutoff without a network call."""

from collections import Counter
from decimal import Decimal
import gzip
import json
from pathlib import Path

from .semantic_first_date import REPO, ROOT, audit, digest, iso, millis, require

FIRST = Path(__file__).with_name("semantic-first-date-20260818.json")
FIRST_SHA = "04fc4c6142412b9404c81952bee841f8f70960f1bd34c64b5f0dd6673f92eaae"


def ordered_report(rows, loss_limit=4):
    ordered = sorted(rows, key=lambda r: (r["utc"], r["cid"]))
    losses = [r for r in ordered if r["status"] == "filled" and r["won"] is False]
    require(len(losses) >= loss_limit, "cutoff not reached in observed fills")
    cutoff = losses[loss_limit - 1]
    last_index = ordered.index(cutoff)
    prefix = ordered[: last_index + 1]
    fills = [r for r in prefix if r["status"] == "filled"]
    require(
        all(r["won"] is not None for r in fills), "observed prefix has unvalued fill"
    )
    costs = sum(Decimal(r["cost_usd"]) for r in fills)
    fees = sum(Decimal(r["fee_usd"]) for r in fills)
    payout = sum(Decimal(r["shares"]) for r in fills if r["won"])
    return dict(
        cutoff_utc=cutoff["utc"],
        cutoff_cid=cutoff["cid"],
        cutoff_market=cutoff["slug"],
        trigger_attempts=len(prefix),
        fills=len(fills),
        wins=sum(r["won"] for r in fills),
        losses=loss_limit,
        buy_cost_with_fees_usd=str(costs),
        fees_included_usd=str(fees),
        payout_usd=str(payout),
        net_pnl_usd=str(payout - costs),
        net_before_cutoff_fill_usd=str(payout - (costs - Decimal(cutoff["cost_usd"]))),
        bbo_matches=sum(r["bbo_match"] is True for r in prefix),
        bbo_mismatches=sum(r["bbo_match"] is False for r in prefix),
        bbo_missing=sum(r["bbo_match"] is None for r in prefix),
    )


def slot_and_close_evidence(root, days, cutoff):
    """Keep individual 5-second slots, including the CID tiebreak at the cutoff."""
    end = (millis(cutoff["cutoff_utc"]), cutoff["cutoff_cid"])
    rows = []
    closes = {}
    for d in days:
        path = root / "days" / (d["day"] + ".decisions.jsonl.gz")
        require(
            digest(path.read_bytes()) == d["decision_tape_sha256"], "daily tape changed"
        )
        with gzip.open(path, "rt") as stream:
            for line in stream:
                record = json.loads(line)
                cid = record["market"]["condition_id"]
                closes[cid] = iso(record["market"]["close_ms"])
                for entry in record["grids"][0]["rows"]:
                    if isinstance(entry, list) and entry[1] == "unmeasured":
                        stamp, _, count = entry
                        for tick in range(
                            stamp, min(stamp + 5000 * count, end[0] + 1), 5000
                        ):
                            if (tick, cid) <= end:
                                rows.append(
                                    dict(
                                        utc=iso(tick),
                                        slug=record["market"]["slug"],
                                        cid=cid,
                                    )
                                )
    return sorted(rows, key=lambda r: (r["utc"], r["cid"])), closes


def report(root=ROOT, repo=REPO):
    require(
        digest(FIRST.read_bytes()) == FIRST_SHA, "accepted first-day report changed"
    )
    first = json.loads(FIRST.read_bytes())
    second = audit(root, repo, day="2026-08-19")
    days = (first, second)
    rows = []
    for d in days:
        for comparison in d["comparison_rows"]:
            require(
                comparison["local"] is not None,
                "expected published decision is missing",
            )
            rows.append(
                dict(
                    **comparison["local"],
                    peer=comparison["published"],
                    checks=dict(
                        utc=comparison["utc"] == comparison["local"]["utc"],
                        slug=comparison["slug"] == comparison["local"]["slug"],
                        **comparison["checks"],
                    ),
                )
            )
        rows.extend(
            dict(**r, peer=None, checks={}) for r in d["local_without_published_row"]
        )
    rows.sort(key=lambda r: (r["utc"], r["cid"]))
    prefix = ordered_report(rows)
    unknown, closes = slot_and_close_evidence(root, days, prefix)
    for r in rows:
        r["gamma_close_utc"] = closes[r["cid"]]
        r["modeled_arrival_utc"] = iso(millis(r["utc"]) + 2000)
    result_file = root / "result.json"
    result = json.loads(result_file.read_bytes())
    comparison_file = root / "comparison.json"
    comparison = json.loads(comparison_file.read_bytes())
    require(
        comparison["independent_result_sha256"] == digest(result_file.read_bytes()),
        "comparison is bound to a different result",
    )
    require(len(rows) == len(result["decisions"]), "different number of triggers")
    for own, worker in zip(rows, result["decisions"], strict=True):
        worker_fields = dict(
            worker,
            utc=iso(worker["t_d"]),
            cid=worker["condition_id"],
            ask=worker["ask_at_trigger"],
        )
        for field in (
            "utc",
            "cid",
            "slug",
            "status",
            "outcome",
            "view",
            "ask",
            "bbo_match",
            "cost_usd",
            "shares",
        ):
            require(
                own[field] == worker_fields[field],
                f"worker {field} differs at {own['utc']} for {own['slug']}",
            )
        if own["status"] == "filled":
            require(own["won"] == worker["won"], "worker settlement differs")
    published_matches = {
        (r["utc"], r["slug"]): all(r["checks"].values())
        for r in rows
        if r["peer"] is not None
    }
    require(
        published_matches
        == {(r["utc"], r["slug"]): r["matched"] for r in comparison["rows"]},
        "peer comparison differs",
    )
    require(
        result["observed_fourth_loss"]["condition_id"] == prefix["cutoff_cid"]
        and iso(result["observed_fourth_loss"]["t_d"]) == prefix["cutoff_utc"],
        "fourth loss differs",
    )
    require(
        (prefix["bbo_matches"], prefix["bbo_mismatches"], prefix["bbo_missing"])
        == tuple(
            result["prefix_bbo"].get(k, 0) for k in ("matched", "mismatch", "missing")
        ),
        "prefix quotes disagree",
    )
    require(
        len(unknown) == result["unmeasured_polls_through_observed_cutoff"],
        "unknown slots differ",
    )
    quotes = prefix["bbo_matches"] + prefix["bbo_mismatches"] + prefix["bbo_missing"]
    hidden = sum(d["unlocated_triggers"] for d in days)
    require(hidden == result["unlocated_triggers"], "unlocated trigger count differs")
    bbo_pass = hidden == 0 and quotes > 0 and prefix["bbo_matches"] * 100 >= 97 * quotes
    require(bbo_pass == result["bbo_meets_97pct"], "worker BBO threshold differs")
    has_coverage_gaps = any(
        d["excluded"] or d["markets_with_missing_hours"] or d["missing_canonical"]
        for d in days
    )
    gate = (
        "passed"
        if bbo_pass and not unknown and not has_coverage_gaps
        else "not_established"
    )
    require(gate == result["independent_data_gate"], "worker data-quality gate differs")
    return dict(
        phase_seconds=0,
        source_journal_ref=first["source_journal_ref"],
        source_journal_file=first["source_journal_file"],
        reference_sha256=first["source_journal_sha256"],
        first_date_report_sha256=FIRST_SHA,
        worker_result_sha256=digest(result_file.read_bytes()),
        worker_comparison_sha256=digest(comparison_file.read_bytes()),
        days=[
            {
                k: v
                for k, v in d.items()
                if k
                not in (
                    "comparison_rows",
                    "local_without_published_row",
                    "scope_note",
                    "source_journal_ref",
                    "source_journal_file",
                    "source_journal_sha256",
                )
            }
            for d in days
        ],
        observed_prefix=prefix,
        matched_rows=sum(published_matches.values()),
        printed_rows=len(published_matches),
        all_trigger_statuses=dict(Counter(r["status"] for r in rows)),
        attempts=rows,
        unmeasured_slots_through_observed_cutoff=unknown,
        bbo_threshold_percent=97,
        unlocated_triggers=hidden,
        prefix_bbo_meets_threshold=bbo_pass,
        data_gate=gate,
    )


if __name__ == "__main__":
    print(json.dumps(report(), ensure_ascii=False, indent=2, sort_keys=True))
