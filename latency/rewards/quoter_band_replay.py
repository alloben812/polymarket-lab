"""Reconstruct at-sample side membership from the first six hours of recorded A inputs."""

from argparse import ArgumentParser
from contextlib import closing
import json
from pathlib import Path
import sqlite3

from latency.run import DATA
from .quoter_engine import MINUTE, initial_state, step, summary
from .quoter_fill_report import band_stats
from .quoter_report import model_counts, record, stamp
from .quoter_store import unpack


def replay(db, start, minutes=360):
    if minutes < 1:
        raise ValueError("empty window")
    if db.execute("SELECT min(minute) FROM accounted").fetchone()[0] != start:
        raise ValueError("missing campaign opening minute")
    state, control = initial_state(200), initial_state(200)
    models = {m: model_counts() for m in ("P", "O")}
    count = records_checked = old_schema = 0
    for tick, packed, audit in db.execute(
        "SELECT minute,records,audit FROM accounted WHERE minute>=? AND minute<? ORDER BY minute",
        (start, start + minutes),
    ):
        if tick != start + count:
            raise ValueError(f"missing minute {start + count}")
        a = unpack(audit)
        original = unpack(packed)
        baseline = [r for e in a["inputs"] for r in step(control, e)]
        if baseline != original:
            raise ValueError(f"original records differ at minute {tick}")
        annotated = [
            r
            for e in a["inputs"]
            for r in step(
                state,
                dict(e, report_band_sides=True) if e["kind"] == "sample" else e,
            )
        ]
        if len(annotated) != len(original):
            raise ValueError(f"record count differs at minute {tick}")
        for raw, enriched in zip(original, annotated, strict=True):
            only_added = (
                {"yes_in_band", "no_in_band"} - raw.keys()
                if raw["kind"] == "sample"
                else set()
            )
            if {k: v for k, v in enriched.items() if k not in only_added} != raw:
                raise ValueError(f"annotated record differs at minute {tick}")
            record(models[enriched["model"]], enriched)
        end_ms = (tick + 1) * MINUTE - 1
        annotated_summary = summary(state, end_ms)
        if annotated_summary != summary(control, end_ms) or state != control:
            raise ValueError(f"side annotations changed the account at minute {tick}")
        for m in models:
            # The earliest sealed A summaries predate the optional inventory breakdown.
            if "open_inventory" not in a["summary"][m]:
                annotated_summary[m].pop("open_inventory")
        old_schema += int(any("open_inventory" not in s for s in a["summary"].values()))
        if annotated_summary != a["summary"]:
            raise ValueError(f"archived account summary differs at minute {tick}")
        count += 1
        records_checked += len(original)
    if count != minutes:
        raise ValueError(f"window incomplete: {count}/{minutes} minutes accounted")
    return dict(
        start_utc=stamp(start * MINUTE),
        end_exclusive_utc=stamp((start + minutes) * MINUTE),
        verified_minutes=count,
        verified_records=records_checked,
        early_receipts_without_inventory_breakdown=old_schema,
        models={m: band_stats(data["quote_samples"]) for m, data in models.items()},
    )


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=DATA / "rewards" / "quoter")
    args = parser.parse_args()
    plan = json.loads((args.home / "campaign.json").read_bytes())
    path = (args.home / "paper.sqlite").resolve()
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        print(json.dumps(replay(db, plan["start_minute"]), indent=2))


if __name__ == "__main__":
    main()
