"""Reproduce the preliminary LoL hour from 65 sealed market receipts only."""

from collections import Counter
from contextlib import closing
from hashlib import sha256
import json

from .mlb_october_tagged import readonly
from .part_b import OUT, dig
from .part_b_metrics import LIVE_DELAYS, TAKER_DELAY_MS, period_report

HOUR = "2026-11-08T23"
SCORE_SHA = "1f85e99dddf7d2bc3d652c0cac23df2e49ac20b0ec1ca6a2b92c05d63e73e5e6"


def report():
    with closing(readonly(OUT / "coverage.sqlite")) as db:
        records = db.execute(
            "SELECT cid,digest,doc FROM measures WHERE family=? AND hour=? ORDER BY cid",
            ("lol", HOUR),
        ).fetchall()
    rows = []
    for cid, digest, raw in records:
        row = json.loads(raw)
        if dig(raw) != digest or (row["family"], row["hour"], row["cid"]) != (
            "lol",
            HOUR,
            cid,
        ):
            raise ValueError("Market receipt changed")
        rows.append(row)
    packed = json.dumps(
        rows, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()
    if len(rows) != 65 or sha256(packed).hexdigest() != SCORE_SHA:
        raise ValueError("First-hour receipt bundle changed")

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
    return dict(
        hour_utc=HOUR,
        scope="preliminary_family_tag_selection",
        selection_complete=False,
        score_sha256=SCORE_SHA,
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


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True))
