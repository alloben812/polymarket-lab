"""Reproduce a preliminary LoL hour from its own sealed market receipts."""

import argparse

from collections import Counter
from contextlib import closing
from hashlib import sha256
import json

from .mlb_october_tagged import readonly
from .part_b import OUT, dig
from .part_b_metrics import LIVE_DELAYS, TAKER_DELAY_MS, period_report

HOUR = "2026-11-08T23"
SCORE_SHA = "1f85e99dddf7d2bc3d652c0cac23df2e49ac20b0ec1ca6a2b92c05d63e73e5e6"


SEALED = {
    HOUR: (65, SCORE_SHA),
    "2026-11-08T22": (
        69,
        "2b4025a51b5df02e8da87a81fabe0224b19b7a9270e274459c520686ec2ff21a",
    ),
    "2026-11-05T22": (
        85,
        "99b799526faffb991ce242c400f85a852cb11afeffcc36ee0082b2903b196ee5",
    ),
    "2026-11-09T00": (
        107,
        "84e38fd9d8fde191f315b7e980c1cc9255aa154379d7e733dd386c7b19e9900d",
    ),
    "2026-11-06T00": (
        257,
        "ac698862371f8bd037675fc77c7c6833333b36da3e3c0fae7f87018ba79b45f4",
    ),
    "2026-11-08T00": (
        91,
        "cf011261f3692c2700579ab58f3e67dcedbc6d970d8e4990feeb92338a782645",
    ),
    "2026-11-07T23": (
        85,
        "fc715c010ac727a6caa5e9a6741400f6d437397813b3ee8c2194af12507659ce",
    ),
    "2026-11-06T22": (
        74,
        "46ce6327334802a7419693546fae4460d7ef2e11cce1514064e7cb5868a0dc3e",
    ),
}


def sealed_rows(db, hour):
    return read_sealed_rows(db, "lol", hour, SEALED[hour])


def read_sealed_rows(db, family, hour, seal):
    expected_count, expected_sha = seal
    records = db.execute(
        "SELECT cid,digest,doc FROM measures WHERE family=? AND hour=? ORDER BY cid",
        (family, hour),
    )
    rows = []
    for cid, digest, raw in records:
        row = json.loads(raw)
        if dig(raw) != digest or (row["family"], row["hour"], row["cid"]) != (
            family,
            hour,
            cid,
        ):
            raise ValueError("Market receipt changed")
        rows.append(row)
    packed = json.dumps(
        rows, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()
    if len(rows) != expected_count or sha256(packed).hexdigest() != expected_sha:
        raise ValueError(f"Sealed market receipt bundle changed for {hour}")
    return rows


def report(hour=HOUR, *, sensitivity=False):
    with closing(readonly(OUT / "coverage.sqlite")) as db:
        rows = sealed_rows(db, hour)
    return summarize_rows(rows, SEALED[hour][1], sensitivity=sensitivity)


def summarize_rows(rows, score_sha256, *, sensitivity=False):
    measured = [r for r in rows if not r.get("missing")]
    missing = Counter(r["missing"] for r in rows if r.get("missing"))
    hours = {r["start_ms"] for r in rows}
    diagnostic = period_report(measured, hours, seed=7)
    primary = diagnostic["primary"]
    delays = {}
    for delay in LIVE_DELAYS:
        key = str(delay)
        budgets = {}
        for budget in ("20", "50"):
            upper = primary["upper"][key][budget]
            live = diagnostic["real_time"][key][budget]
            executions = [
                signal["fill"][key][budget]
                for market in measured
                for signal in market["triggers"]
                if signal["fill"][key] is not None
            ]
            bought = [fill for fill in executions if fill["shares"] > 0]
            budgets[budget] = dict(
                upper_bound_marked_usd=upper["profit"],
                upper_measured=upper["measured"],
                two_trade_known_marked_usd=live["profit"],
                signals_measured=live["measured"],
                missing_depth=live["missing_depth"],
                missing_mark=live["missing_mark"],
                bought=len(bought),
                bought_with_mark=sum(fill["pnl"] is not None for fill in bought),
                bought_with_settlement=sum(
                    fill["settlement_pnl"] is not None for fill in bought
                ),
                zero_without_purchase=len(executions) - len(bought),
            )
        delays[key] = budgets
    result = dict(
        hour_utc=rows[0]["hour"],
        scope="preliminary_family_tag_selection",
        selection_complete=False,
        score_sha256=score_sha256,
        manifest_sha256=rows[0]["manifest_sha256"],
        markets=len(rows),
        measured=len(measured),
        missing_market_reasons=missing,
        proven_opening=sum(r["opening_proven"] for r in measured),
        history_available_by_first_quiet_window=sum(
            r["history_available_by_first_quiet_window"] for r in measured
        ),
        eligible_for_whole_hour_score=len(measured) == len(rows)
        and all(r["history_available_by_first_quiet_window"] for r in measured),
        prints_on_measured_markets=sum(r["trades"] for r in measured),
        repricings=diagnostic["repricings"],
        repricing_markets=sum(bool(r["repricings"]) for r in measured),
        bbo_checks_both_match=diagnostic["checks_both_match"],
        primary_10m_status=primary["statuses"],
        standing_gain_usd_at_jump=primary["standing"]["0"]["profit"],
        fraction_of_standing_gain_gone=primary["share_gone"],
        two_trade_signals=diagnostic["triggers"],
        signal_markets=sum(bool(r["triggers"]) for r in measured),
        signal_events=sorted({r["event_slug"] for r in measured if r["triggers"]}),
        signal_clusters=diagnostic["trigger_clusters"],
        additional_taker_delay_ms=TAKER_DELAY_MS,
        diagnostics_by_delay_ms_and_budget_usd=delays,
    )

    if sensitivity:
        short = diagnostic["exploratory_60s"]
        jumps = [jump for row in measured for jump in row["repricings"]]
        result["sensitivity"] = dict(
            primary_standing_at_t0={
                k: primary["standing"]["0"][k]
                for k in ("dollars", "shares", "profit", "measured", "missing")
            },
            primary_confirmed_clusters=primary["confirmed_clusters"],
            exploratory_60s_statuses=short["statuses"],
            exploratory_60s_upper={
                str(d): {
                    b: {
                        k: short["upper"][str(d)][b][k]
                        for k in ("profit", "measured", "missing")
                    }
                    for b in ("20", "50")
                }
                for d in LIVE_DELAYS
            },
            exploratory_60s_gain_gone=short["share_gone"],
            bbo_checks=[
                {
                    name: sum(jump["checks"][i] is value for jump in jumps)
                    for name, value in (
                        ("matched", True),
                        ("mismatched", False),
                        ("unknown", None),
                    )
                }
                for i in (0, 1)
            ],
            quote_rows=sum(row["bbo_rows"] for row in measured),
            bbo_gaps_over_10s=sum(row["bbo_gap_over_10s"] for row in measured),
            bbo_gaps_over_60s=sum(row["bbo_gap_over_60s"] for row in measured),
            signal_details=[
                {
                    "cid": row["cid"],
                    "slug": row["slug"],
                    **{k: event[k] for k in ("t", "direction", "price", "mark")},
                }
                for row in measured
                for event in row["triggers"]
            ],
        )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hour", choices=SEALED, default=HOUR)
    parser.add_argument(
        "--sensitivity",
        action="store_true",
        help="include the 60-second reference and coverage details",
    )
    args = parser.parse_args()
    print(
        json.dumps(
            report(args.hour, sensitivity=args.sensitivity), indent=2, sort_keys=True
        )
    )
