"""Reproduce four Binance closes and one completed XTracker period at noon New York."""

from collections import Counter, defaultdict
from decimal import Decimal
import json

from latency.sources.analyze import reduce_chunk
from latency.sources.source_clock import bracket

from .london_11c_check import records
from .recorder_recovery_check import ROOT, fingerprint

SEGMENT = 1796144201671
ANCHOR = 1796144400000
GROUP = "elon-musk-of-tweets-november-24-december-1-2026"


def source_audit(segment, anchor_ms, counter_group):
    folder = ROOT / str(segment)
    report = ROOT / "reduced" / (folder.name + ".json")
    saved = json.loads(report.read_bytes())
    manifest = json.loads((folder / "manifest.json").read_bytes())
    inputs = {f.name: fingerprint(f) for f in folder.glob("*.gz")}
    if (
        inputs != saved["files"]
        or fingerprint(folder / "manifest.json") != saved["manifest_sha256"]
    ):
        raise ValueError("Captured stream or manifest differs")
    recalculated = reduce_chunk(folder)
    for key in ("facts", "first_reaction_counts", "source_activity", "errors"):
        if recalculated[key] != saved[key]:
            raise ValueError("Market replay differs for " + key)
    markets = {m["condition_id"]: m for m in manifest["markets"]}
    xrows = list(records(folder / "xtracker.jsonl.gz"))
    polls = [r for r in xrows if r["t"] == "source_poll" and r["event"] == counter_group]
    (transition,) = [
        (a, b)
        for a, b in zip(polls, polls[1:])
        if not a["counter_complete"] and b["counter_complete"]
    ]
    totals = defaultdict(list)
    detail = []
    observed = []
    for f in recalculated["facts"]:
        m = markets[f["condition_id"]]
        if (
            m["tokens"][f["outcome"]] != f["token"]
            or f["source"] != m["source"]
            or Decimal(m["end_ms"]) != anchor_ms
        ):
            raise ValueError("Market and source binding differs")
        if f.get("terminal_counter"):
            a, b = transition
            if (
                f["event"] != counter_group
                or f["source_ms"] is not None
                or f["final"] is not False
                or [f["previous_ms"], f["received_ms"]] != [a["ms"], b["ms"]]
                or f["source_count"] != b["total"]
                or b["corrected"]
            ):
                raise ValueError("Counter completion differs")
            threshold = [m["lo"], m["hi"]]
            yes = b["total"] >= m["lo"] and (m["hi"] is None or b["total"] <= m["hi"])
            key = "XTracker"
        else:
            if (
                m["kind"] != "binance"
                or not f["final"]
                or f["source_ms"] != anchor_ms
                or list(bracket(anchor_ms, *f["clock_samples"]))
                != f["source_time_bounds_ms"]
            ):
                raise ValueError("Unexpected candle clock")
            threshold = m["threshold"]
            yes = Decimal(f["source_value"]) > Decimal(threshold)
            key = m["symbol"]
        if f["outcome"] != ("Yes" if yes else "No"):
            raise ValueError("External value and rule threshold differ")
        totals[key].append(f)
        reaction = f["first_reaction"]
        detail.append(
            dict(
                group=key,
                condition_id=f["condition_id"],
                slug=m["slug"],
                threshold=threshold,
                side=f["outcome"],
                token=f["token"],
                quality=f["quality"],
                quote=reaction["quote"]["quality"],
                trade=reaction["trade"]["quality"],
                old_usd_at_receipt=f["old_usd_at_receipt"],
                old_usd_at_arrival=f["old_usd_at_arrival"],
                paper=f["paper"],
            )
        )
        if reaction["trade"].get("received_ms") is not None:
            observed.append(f)
    registered = {
        m["condition_id"]
        for m in markets.values()
        if m["end_ms"] == anchor_ms
        and (m.get("event") == counter_group or m.get("kind") == "binance")
    }
    if {r["condition_id"] for r in detail} != registered or len(registered) != len(
        detail
    ):
        raise ValueError("Selected market coverage differs")
    groups = {}
    for key, rows in totals.items():
        f = rows[0]
        group = dict(
            registered=len(rows),
            sides=Counter(r["outcome"] for r in rows),
            received_ms=f["received_ms"],
            previous_ms=f["previous_ms"],
            clock=f["first_reaction"]["anchor_basis"],
            clock_bounds_ms=f["first_reaction"]["anchor_bounds_ms"],
            quality=Counter(r["quality"] for r in rows),
            missing_inputs=Counter(k for r in rows for k in r["missing_inputs"]),
        )
        if key == "XTracker":
            group.update(prior_poll=transition[0], terminal_poll=transition[1])
        else:
            group.update(
                price=f["source_value"],
                previous_price=f["prior_value"],
                source_close_ms=f["source_ms"],
                clock_samples=f["clock_samples"],
            )
        groups[key] = group
    return dict(
        segment=segment,
        reduction_sha256=fingerprint(report),
        manifest_sha256=saved["manifest_sha256"],
        done_sha256=fingerprint(folder / "done.json"),
        compressed_sha256=inputs,
        groups=groups,
        contracts=sorted(detail, key=lambda r: (r["group"], r["slug"])),
        reaction_counts=saved["first_reaction_counts"],
    ), markets, recalculated["facts"], observed


def audit():
    result, markets, _, observed = source_audit(SEGMENT, ANCHOR, GROUP)
    folder = ROOT / str(SEGMENT)
    (f,) = observed
    reaction = f["first_reaction"]["trade"]
    (trade,) = [
        r
        for r in records(folder / "book.jsonl.gz")
        if r["t"] == "market"
        and r["ms"] == reaction["received_ms"]
        and r["e"]["event_type"] == "last_trade_price"
        and r["e"]["asset_id"] == f["token"]
    ]
    return dict(
        **result,
        observed_print=dict(
            slug=markets[f["condition_id"]]["slug"],
            source_received_ms=f["received_ms"],
            print=trade,
            source_receipt_minus_print_ms=f["received_ms"] - trade["ms"],
            reaction=reaction,
            print_after_calibrated_close_ms=[
                trade["ms"] - t for t in reversed(f["source_time_bounds_ms"])
            ],
        ),
    )


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2, sort_keys=True))
