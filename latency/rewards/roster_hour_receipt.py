"""Reproduce one closed selection hour and the next actual roster and first placement minute."""

import argparse
from collections import Counter
from contextlib import closing
from datetime import UTC, datetime
from hashlib import sha256
import json
from pathlib import Path

import zstandard

from .age_spread import read_only
from .capture import ROOT
from .quoter_engine import MINUTE
from .quoter_probe import read_receipt
from .quoter_report import decision_diagnostics
from .quoter_selection import read_snapshot, select_portfolio
from .quoter_store import pack, unpack
from .quoter_variants import account_home, qualifies
from .trades import slot_path


def utc(ms):
    return datetime.fromtimestamp(ms / 1000, UTC).isoformat(timespec="milliseconds")


def verify_decision(db, tick, raw, observed, reason, strategy):
    d = unpack(raw)
    if reason != "sealed":
        return d
    if max(observed, d["evaluated_ms"]) >= tick * MINUTE:
        raise ValueError("decision was not observed before its boundary")
    if strategy != "A":
        base = {
            k: v
            for k, v in d.items()
            if k not in ("intent_sha256", "intent_persisted_ms")
        }
        actual = sha256(pack(base)).hexdigest()
        if (
            db.execute(
                "SELECT sha256 FROM intent_commitments WHERE minute=?", (tick,)
            ).fetchone()
            != (actual,)
            or actual != d["intent_sha256"]
            or not d["evaluated_ms"] <= d["intent_persisted_ms"] < tick * MINUTE
        ):
            raise ValueError("decision differs from the pre-boundary commitment")
    return d


def trades(root, start, end):
    n = 0
    h = sha256()
    for tick in range(start, end):
        compressed = slot_path(root, tick).read_bytes()
        seal = json.loads(zstandard.ZstdDecompressor().decompress(compressed))
        if (
            not seal["complete"]
            or seal["minute"] != tick
            or seal["bracket_older_s"] >= tick * 60
            or seal["bracket_latest_s"] < (tick + 1) * 60
        ):
            raise ValueError("public trade minute has no complete bracket")
        n += len(seal["rewarded_prints"])
        h.update(sha256(compressed).digest())
    return dict(
        minutes=end - start,
        reward_market_prints=n,
        sha256_of_ordered_receipt_digests=h.hexdigest(),
    )


def account(root, strategy, start, end, source_cache):
    path = account_home(root / "quoter", strategy) / "paper.sqlite"
    with closing(read_only(path)) as db:
        db.execute("BEGIN")
        sql = """SELECT d.minute,d.observed_ms,d.reason,d.payload,a.records,a.audit
               FROM decisions d JOIN accounted a USING(minute)
               WHERE d.minute>=? AND d.minute<=? ORDER BY d.minute"""
        acc = list(db.execute(sql, (start, end)))
        if [i[0] for i in acc] != list(range(start, end + 1)):
            raise ValueError(
                f"{strategy} is missing a closed decision or accounting receipt"
            )
        summary = Counter()
        prior_models = {k: Counter() for k in ("P", "O")}
        previous_fill_marks = []
        placements = {}
        ranks = Counter()
        empty_roster = 0
        for tick, observed, reason, blob, records, stamp in acc:
            d = verify_decision(db, tick, blob, observed, reason, strategy)
            if not unpack(stamp)["public_prints_available"]:
                raise ValueError("accounted minute missing public trades")
            events = unpack(records)
            if tick < end:
                summary[reason] += 1
                empty_roster += not d["roster"]
                ranks[d["ranked_minute"]] += 1
                placements[tick] = {m: 0 for m in prior_models}
                for e in events:
                    bucket = prior_models[e["model"]]
                    if strategy == "V" and e["kind"] == "markout":
                        # The model rounds the due time up to a minute. Find the parent fill
                        # from those two possible clock minutes, without scanning other history.
                        approx_tick = e["due_ms"] // MINUTE - e["horizon_min"]
                        fills = [
                            fill
                            for (source_blob,) in db.execute(
                                "SELECT records FROM accounted WHERE minute BETWEEN ? AND ?",
                                (approx_tick - 1, approx_tick),
                            )
                            for fill in unpack(source_blob)
                            if fill["kind"] == "fill"
                            and (fill["cid"], fill["model"], fill["fill_id"])
                            == (e["cid"], e["model"], e["fill_id"])
                        ]
                        if len(fills) != 1:
                            raise ValueError("markout has no unique source fill")
                        fill = fills[0]
                        if fill["ts_ms"] < start * MINUTE:
                            yes_mid = e.get("mid")
                            previous_fill_marks.append(
                                dict(
                                    cid=e["cid"],
                                    model=e["model"],
                                    fill_id=e["fill_id"],
                                    original_fill_utc=utc(fill["ts_ms"]),
                                    side="NO" if fill["outcome"] else "YES",
                                    shares=fill["size"],
                                    fill_price=fill["price"],
                                    due_utc=utc(e["due_ms"]),
                                    horizon_minutes=e["horizon_min"],
                                    public_mark_source=e["source"],
                                    mark_observed_utc=utc(e["mark_observed_ms"])
                                    if e.get("mark_observed_ms") is not None
                                    else None,
                                    yes_mid=yes_mid,
                                    held_side_mid=None
                                    if yes_mid is None
                                    else 1 - yes_mid
                                    if fill["outcome"]
                                    else yes_mid,
                                    paper_mark_pnl_usd=e["pnl_usd"],
                                )
                            )
                    if e["kind"] in ("quote", "fill", "sample"):
                        bucket[e["kind"]] += 1
                    if e["kind"] == "quote":
                        placements[tick][e["model"]] += 1
                continue
            if d["ranked_minute"] != end:
                raise ValueError("new hour did not have an hourly ranking")
            check = {
                "state": reason,
                "observed_utc": utc(observed),
                "decision_sha256": sha256(blob).hexdigest(),
                "intent_sha256": d.get("intent_sha256"),
                "intent_persisted_utc": utc(d["intent_persisted_ms"])
                if "intent_persisted_ms" in d
                else None,
                "source_minute_utc": utc(d["source_minute"] * MINUTE)
                if d["source_minute"] is not None
                else None,
                "roster_count": len(d["roster"]),
                "priced_rows": len(d["rows"]),
                "eligible_rows": sum(r["eligible"] for r in d["rows"]),
                "roster": d["roster"],
            }
            if strategy == "V" and reason == "sealed":
                source = d["source_minute"]
                if source not in source_cache:
                    source_cache[source] = read_snapshot(
                        root / f"minutes/{source}.jsonl.zst", source, end * MINUTE
                    )
                snap = source_cache[source]
                subset = {
                    cid: r for cid, r in snap["markets"].items() if qualifies(r, "V")
                }
                expected = (
                    select_portfolio({"markets": subset})
                    if snap["list_complete"]
                    else []
                )
                if [r["cid"] for r in expected] != d["roster"]:
                    raise ValueError(
                        "the raw pre-decision snapshot does not reproduce V"
                    )
                check.update(
                    v_extreme_mids=len(subset),
                    v_eligible_at_selection=sum(r["eligible"] for r in subset.values()),
                    source_finished_utc=utc(snap["completed_ms"]),
                    selected_midpoints={r["cid"]: r["mid"] for r in expected},
                )
            check["accounted_models"] = {}
            for m in prior_models:
                relevant = [r for r in events if r["model"] == m]
                reserved = {
                    r["cid"]: r["reserved_usd"]
                    for r in relevant
                    if r["kind"] == "quote"
                }
                at_end = unpack(stamp)["summary"][m]
                check["accounted_models"][m] = dict(
                    quote_reserve_by_market_usd=reserved,
                    total_placed_reserve_usd=sum(reserved.values()),
                    end_locked_usd=at_end["locked_usd"],
                    end_free_usd=at_end["free_usd"],
                    end_inventory_cost_usd=at_end["inventory_cost_usd"],
                    placements=sum(r["kind"] == "quote" for r in relevant),
                    fills=sum(r["kind"] == "fill" for r in relevant),
                    known_reward_samples=sum(
                        r["kind"] == "sample" and r["reward_usd"] is not None
                        for r in relevant
                    ),
                    unknown_reward_samples=sum(
                        r["kind"] == "sample" and r["reward_usd"] is None
                        for r in relevant
                    ),
                )
        diag = decision_diagnostics(db, start, end, placements)
        return dict(
            closed_hour=dict(
                decisions=sum(summary.values()),
                accounted_minutes=len(placements),
                decision_states=dict(summary),
                selection_inputs=diag["input_minutes"],
                empty_roster_minutes=empty_roster,
                confirmed_zero_placement_minutes=diag[
                    "confirmed_zero_placement_minutes"
                ],
                rank_minutes={utc(t * MINUTE): n for t, n in ranks.items()},
                models={
                    m: {k: c[k] for k in ("quote", "fill", "sample")}
                    for m, c in prior_models.items()
                },
                **(
                    {"marks_on_fills_before_hour": previous_fill_marks}
                    if strategy == "V"
                    else {}
                ),
            ),
            new_hour_first_minute=check,
        )


def receipt(root, start):
    if start % 60:
        raise ValueError("choose a UTC hour boundary")
    end = start + 60
    result = dict(
        start_utc=utc(start * MINUTE),
        end_exclusive_utc=utc(end * MINUTE),
        preceding_hour_trades=trades(root, start, end),
        new_hour_first_minute_trades=trades(root, end, end + 1),
    )
    cache = {}
    result["accounts"] = {
        n: account(root, n, start, end, cache) for n in ("A", "B", "V")
    }
    probe = read_receipt(root / "quoter", end)
    result["first_minute_probe"] = (
        {
            k: probe.get(k)
            for k in (
                "status",
                "requested_markets",
                "valid_pairs",
                "sent_ms",
                "received_ms",
                "scheduled_ms",
            )
        }
        if probe
        else None
    )
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=ROOT)
    cli.add_argument("--start", type=int, default=29935080)
    a = cli.parse_args()
    print(
        json.dumps(
            receipt(a.root, a.start), ensure_ascii=False, indent=2, allow_nan=False
        )
    )
