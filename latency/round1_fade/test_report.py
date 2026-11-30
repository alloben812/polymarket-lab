from datetime import UTC, datetime, timedelta
import json

import pytest

from latency.round1_fade.report import checkpoint, rules, summarize

T = int(datetime(2026, 10, 4, 14, tzinfo=UTC).timestamp() * 1000)
HOUR = "2026-10-04T14"


def row(match="m", *, live=True, net=1, size=50, delay=5, moment=T + 10_000):
    return dict(
        market_id="market-" + match,
        match_id=match,
        start_ms=T - 60_000,
        t0_ms=moment,
        delay_s=delay,
        stake_usd=size,
        alive=live,
        entry_attempted=True,
        bbo_checked=True,
        bbo_match=True,
        filled=True,
        shares=10,
        cost=4,
        fee=0.05,
        best_ask=0.39,
        v_hold=net,
        v_exit10=-0.2,
    )


def hour(rows=()):
    return dict(
        index=0,
        hour=HOUR,
        status="ok",
        markets=["market-m"],
        matches=[
            {"match_id": "m", "start_ms": T - 60_000},
            {"match_id": "empty", "start_ms": T + 500},
        ],
        events=list(rows),
        fresh_global=None,
    )


def test_incomplete_checkpoint_is_reproducible_and_keeps_zero_matches(tmp_path):
    folder = tmp_path / "hours"
    folder.mkdir()
    r = row()
    h = hour([r, row(live=False, net=-4, moment=T + 650_000)])
    (folder / (HOUR + ".json")).write_text(json.dumps(h))
    order = [HOUR, "2026-10-06T04"]
    s = checkpoint(tmp_path, order=order)
    assert "unverified_match_catalog" in s["decision"]["evidence_gaps"]
    assert not s["final"]
    assert s["decision"]["verdict"] == "INCONCLUSIVE"
    assert s["decision"]["total_usd"] == 1
    assert s["decision"]["early_usd"] == 1 and s["decision"]["late_usd"] == 0
    assert s["without_liveness_diagnostic"]["total_usd"] == -3
    assert s["without_liveness_diagnostic"]["bbo_order_moments"] == 2
    assert s["bbo_order_moments"] == 1
    assert s["dropped_by_liveness_by_delay"] == {5: 1}
    out = tmp_path / "report"
    readings = {p.name: p.read_bytes() for p in out.iterdir()}
    checkpoint(tmp_path, order=order)
    assert readings == {p.name: p.read_bytes() for p in out.iterdir()}
    assert (
        b"empty," in readings["matches.csv"]
        and b"not_processed" in readings["hours.csv"]
    )


def test_gates_and_match_concentration():
    starts = {str(i): T + i * 1000 for i in range(100)}
    orders = [row(str(i % 100)) for i in range(150)]

    def calc(hrs=300, fresh=True, bbo=0.97):
        return rules(orders, starts, hrs, fresh, bbo, "fresh_unknown")

    assert calc()["verdict"] == "CANDIDATE"
    assert calc(299)["verdict"] == "INCONCLUSIVE"
    assert calc(fresh=False)["verdict"] == "INCONCLUSIVE"
    assert calc(bbo=0.96999)["verdict"] == "INCONCLUSIVE"
    orders[0]["v_hold"] = 1000
    assert "three_best_matches_over_half" in calc()["observed_kill_conditions"]
    assert calc()["verdict"] == "KILL"
    orders[0]["v_hold"] = None
    assert "unknown_filled_hold_value" in calc()["evidence_gaps"]


def test_seals_validations_and_real_gap_counts():
    missing = {**hour(), "status": "missing", "reason": "three_attempts"}
    s, *_ = summarize([missing], [HOUR])
    assert s["processed"] == 0 and s["partial_or_missing"] == {HOUR: "three_attempts"}
    with pytest.raises(ValueError, match="duplicate"):
        summarize([hour([row(), row()])], [HOUR])
    with pytest.raises(ValueError, match="central hour"):
        summarize([hour([row(moment=T - 1)])], [HOUR])
    wrong = {**hour(), "index": 1}
    with pytest.raises(ValueError, match="frozen order"):
        summarize([wrong], ["other", HOUR])


def test_unchecked_bbo_is_counted_in_denominator():
    r = row()
    r["bbo_checked"] = False
    s, *_ = summarize([hour([r])], [HOUR])
    assert s["bbo_checked"] == 0 and s["bbo_fraction"] == 0
    assert s["decision"]["total_usd"] == 1


def test_match_phase_boundaries_and_missing_exit():
    r = row()
    r["start_ms"] = r["t0_ms"] - int(timedelta(minutes=75).total_seconds() * 1000)
    r["v_exit10"] = None
    h = hour([r])
    h["matches"][0]["start_ms"] = r["start_ms"]
    s, m, groups, c = summarize([h], [HOUR])
    primary = s["cells"][0]
    assert primary["v_exit10"] is None and primary["v_exit10_unknown_fills"] == 1
    assert primary["price_over_best_ask"] == pytest.approx(0.01)
    assert any(g["label"] == "75+" and g["fills"] == 1 for g in groups)


def test_bounded_csv_parts_retain_all_rows_and_repeat_header(tmp_path):
    from latency.round1_fade.report import tabular
    import csv
    import hashlib

    path = tmp_path / "matches.csv"
    rows = [{"match": "m" + str(i), "value": i} for i in range(20)]
    pages = tabular(path, ["match", "value"], rows, size_limit=50)
    actual = []
    for page in pages:
        raw = (tmp_path / page["file"]).read_bytes()
        assert len(raw) < 50 and hashlib.sha256(raw).hexdigest() == page["sha256"]
        actual.extend(csv.DictReader(raw.decode().splitlines()))
    assert len(pages) > 1 and [x["match"] for x in actual] == [r["match"] for r in rows]


def test_confirmed_nonbinary_market_is_outside_all_cells():
    first = row()
    other = {**row("n", net=None), "market_id": "unresolved-market"}
    h = hour([first, other])
    h["markets"].append(other["market_id"])
    h["missing_outcomes"] = [other["market_id"]]
    s, _, _, _ = summarize([h], [HOUR])
    assert s["markets"] == 1 and s["market_days"] == 1
    assert s["cells"][0]["orders"] == 1 and s["missing_outcomes"] == [
        "unresolved-market"
    ]
    assert "unknown_filled_hold_value" not in s["decision"]["evidence_gaps"]
