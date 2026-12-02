"""Verify football hour 93, its entries and its overlap with a previous archive hour."""

from hashlib import sha256
import json
from math import fsum

from ..report import DATA, SOURCE, collect, deciding_orders, previously_read, qualifying_orders, ruling_diagnostics
from .hours_21_23 import audit
from .hours_59_60 import hour_details
from .hours_68_76 import checkpoint

PREFIX92 = "cb28b7668671a69446656f3fcc0ea67d1d59e615f4ad901a7f856939531d9ea6"
PREFIX93 = "805b7049835658c7d7a3b48f9e565f22f6c57c0a9bb05b10fbc27a05e5d5c151"
HOUR_SHA = "bcfadfbe3172b7b8c34c0f61ea0ba4806735164379b49a49601491d6ce93549f"


def signal_keys(hour):
    return {(r["market_id"], r["t0_ms"], r["side"]) for r in hour["events"]}


def report():
    root = DATA / "round1_fade"
    result = audit(previous=92, through=93, previous_sha=PREFIX92, through_sha=PREFIX93)
    (receipt,) = result["receipts"]
    assert receipt["sha256"] == HOUR_SHA
    detail = hour_details(receipt)
    order = (SOURCE / "fresh_hours.txt").read_text().splitlines()
    hours = [json.loads((root / "hours" / (t + ".json")).read_bytes()) for t in order[:93]]
    current = hours[-1]
    provenance = current["provenance"]
    lines = (root / "evidence" / provenance["range_receipt"]).read_bytes().splitlines()
    ranges = sorted({tuple(json.loads(line)) for line in lines})
    assert len(ranges) == provenance["verified_ranges"]
    assert sha256(json.dumps(ranges).encode()).hexdigest() == provenance["range_manifest_sha256"]
    prior_registry = SOURCE / "audit/prior-sports-reads.csv"
    excluded = previously_read().intersection(order)
    assert len(excluded) == 55 and current["hour"] not in excluded and not current["prior_read_sources"]
    assert current["fresh_global"] is None
    common_files = {}
    for i, other in enumerate(hours[:-1], 1):
        prior = other["provenance"]["files"]
        common = sorted(prior.keys() & provenance["files"].keys())
        if common:
            assert all(prior[t] == provenance["files"][t] for t in common)
            common_files[i] = [name for t in common for name, _ in prior[t]]
    earlier_signals = set().union(*(signal_keys(hour) for hour in hours[:-1]))
    assert not (signal_keys(current) & earlier_signals)
    before, _ = ruling_diagnostics(hours[:-1], order)
    control = result["without_known_prior_reads"]
    assert control["excluded_processed_hours"] == before["excluded_processed_hours"]
    _, events, _ = collect(hours, order)
    missing = {cid for h in hours for cid in h["missing_outcomes"]}
    fills = [r for r in deciding_orders(qualifying_orders(events, missing)) if r["filled"]]
    spent = fsum(r["cost"] for r in fills)
    turnover = dict(
        fills=len(fills), partial_fills=sum(r["cost"] < r["stake_usd"] - 1e-7 for r in fills),
        cost_before_fees_usd=spent, entry_fees_usd=fsum(r["fee"] for r in fills),
        net_result_pct_of_cost={k: 100 * fsum(r[k] for r in fills) / spent for k in ("v_hold", "v_exit10")},
    )
    return dict(
        prefix_sha256={92: PREFIX92, 93: PREFIX93}, receipt={**receipt, **detail},
        shared_files_by_earlier_rank=common_files,
        earlier_duplicate_signals=len(signal_keys(current) & earlier_signals), cumulative_turnover=turnover,
        distinct_signal_markets=len({row["market_id"] for row in current["events"]}),
        range_manifest_sha256=provenance["range_manifest_sha256"], verified_ranges=len(ranges),
        prior_registry_sha256=sha256(prior_registry.read_bytes()).hexdigest(),
        out_of_sample={n: checkpoint(hours[:n], order) for n in (92, 93)},
        without_known_prior_reads={92: before, 93: control}, original_sample=result["primary"]["original_sample"],
    )


if __name__ == "__main__":
    print(json.dumps(report(), sort_keys=True, indent=2, ensure_ascii=False))
