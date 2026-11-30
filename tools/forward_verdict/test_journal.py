"""Integration tests from journal bytes and synthetic twin reports."""

import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from decimal import Decimal

import pytest

import micro
import verdict


def meta(when, market, rate="0.05"):
    return {
        "type": "market_rules",
        "lead": 1,
        "ts_ms": when,
        "market": market,
        "feeSchedule": {"rate": rate, "exponent": 1, "takerOnly": True},
        "feeType": "crypto",
        "slug": "btc-updown-5m-1800000000",
        "duration_s": 300,
    }


def hdr():
    return {
        "type": "header",
        "lead": 1,
        "producer": "live",
        "synthetic": True,
        "file_version": "1.3",
        "verdict_sha256": hashlib.sha256(
            Path(verdict.__file__).read_bytes()
        ).hexdigest(),
        "stats_sha256": verdict.STATS,
        "fair_sha256": verdict.FAIR,
        "approved_ms": 10,
        "registered_ms": 20,
        "started_ms": 30,
    }


def add_jsonl(path, rows):
    path.write_bytes(
        gzip.compress(("\n".join(json.dumps(r) for r in rows) + "\n").encode(), mtime=0)
    )


def test_offline_cli_is_reproducible_and_hashes_bytes(tmp_path):
    file = tmp_path / "signals.jsonl.gz"
    add_jsonl(file, [hdr(), meta(verdict.DAY, "market")])
    output = tmp_path / "report.json"
    cmd = [
        sys.executable,
        "-I",
        verdict.__file__,
        "--lead",
        "1",
        "--synthetic",
        "--output",
        str(output),
        str(file),
    ]
    for _ in range(2):
        run = subprocess.run(cmd, check=True, capture_output=True, text=True)
        assert run.stdout.strip() == "1 paper идёт"
        report = json.loads(output.read_bytes())
        if _ == 0:
            previous = output.read_bytes()
        assert output.read_bytes() == previous
    assert (
        report["input_sha256"]["1/signals.jsonl.gz"]
        == hashlib.sha256(file.read_bytes()).hexdigest()
    )
    assert report["day0_ms"] == verdict.DAY
    with pytest.raises(ValueError):
        verdict.generate(1, "paper", [file])  # production cannot consume simulation


def test_genesis_and_synthetic_scope(tmp_path):
    file = tmp_path / "input.gz"
    h = hdr()
    h["verdict_sha256"] = "a" * 64
    add_jsonl(file, [h])
    with pytest.raises(ValueError, match="hash"):
        verdict.generate(1, "paper", [file], synthetic=True)
    bad = tmp_path / "pilot" / "out"
    bad.mkdir(parents=True)
    file = bad / "copied.gz"
    add_jsonl(file, [hdr()])
    with pytest.raises(ValueError, match="excluded"):
        verdict.load_journals([file])


def test_automatic_change_and_one_restart():
    d = verdict.DAY
    rows = [
        meta(d, "old"),
        meta(d + 1, "new", "0.07"),
        {
            "type": "restart",
            "ts_ms": d + 2,
            "lead": 1,
            "epoch": 1,
            "file_version": "1.4",
            "threshold_changes": {},
            "reason": "updated fee",
        },
        meta(d + 3, "new", "0.07"),
        meta(d + 4, "next", "0.06"),
    ]
    rep, ch, rs, missing = verdict.apply_rules(
        {"verdict": "идёт", "stops": []}, 1, rows, d, d + 5, "paper"
    )
    assert rep["verdict"] == "нет" and rep["stops"][0]["time_ms"] == d + 4
    assert len(ch) == 2 and rs == [d + 2]
    first = verdict.apply_rules(
        {"verdict": "идёт", "stops": []}, 1, rows, d, d + 1, "paper"
    )[0]
    assert first["verdict"] == "пауза"


def asset_rules(t, asset, source, rate="0.01"):
    return dict(
        meta(t, asset, rate),
        lead=3,
        asset=asset,
        duration_s=86400,
        daily_updown_series=True,
        tags=["up-or-down"],
        resolutionSource=source,
    )


def test_131_tracks_first_source_per_asset_and_keeps_fees_classwide(tmp_path):
    day = verdict.DAY

    initial = [
        asset_rules(day, "BTC", "feed-btc"),
        asset_rules(2 * day, "ETH", "feed-eth"),
    ]
    header = {**hdr(), "lead": 3, "file_version": "1.3.1"}
    p = tmp_path / "log.gz"
    add_jsonl(p, [header, *initial])
    report = verdict.generate(3, "paper", [p], synthetic=True)
    assert report["file_version"] == "1.3.1" and report["rule_change_count"] == 0
    assert report["insufficient_rule_evidence"] == []
    for extra, field in [
        (asset_rules(2 * day + 1, "BTC", "changed"), "resolutionSource"),
        (asset_rules(2 * day + 1, "SOL", "feed-sol", "0.02"), "feeSchedule.rate"),
    ]:
        add_jsonl(p, [header, *initial, extra])
        report = verdict.generate(3, "paper", [p], synthetic=True)
        assert report["verdict"] == "пауза" and report["rule_changes"][0]["fields"] == [
            field
        ]
    add_jsonl(p, [dict(header, file_version="1.3"), *initial])
    assert verdict.generate(3, "paper", [p], synthetic=True)["rule_change_count"] == 1


def restart_source(t, version):
    return dict(
        type="restart",
        ts_ms=t,
        lead=3,
        epoch=1,
        file_version=version,
        threshold_changes={},
        reason="BTC resolution source changed",
    )


def test_restart_uses_131_semantics_on_upgrade_from_class_baseline():
    d = verdict.DAY
    rows = [
        asset_rules(d, "BTC", "b1"),
        asset_rules(d + 1, "BTC", "b2"),
        restart_source(d + 2, "1.3.1"),
        asset_rules(d + 3, "BTC", "b2"),
        asset_rules(d + 4, "ETH", "e1"),
    ]
    changes, restarts, pending, missing = verdict.epochs(
        3, rows, d, d + 4, initial_version="1.3"
    )
    assert len(changes) == 1 and restarts == [d + 2] and not pending and not missing
    rows.append(asset_rules(d + 5, "ETH", "e2"))
    assert len(verdict.epochs(3, rows, d, d + 5, initial_version="1.3")[0]) == 2


def test_post_restart_source_change_scoped_to_registered_pair_and_value():
    d = verdict.DAY
    before = [
        asset_rules(d, "BTC", "b1"),
        asset_rules(d + 1, "ETH", "e1"),
        asset_rules(d + 2, "BTC", "b2"),
        restart_source(d + 3, "1.4"),
    ]
    good = before + [asset_rules(d + 4, "BTC", "b2"), asset_rules(d + 5, "ETH", "e1")]
    assert verdict.epochs(3, good, d, d + 6, initial_version="1.3.1")[2:] == (False, [])
    for unexpected in [
        asset_rules(d + 4, "ETH", "e2"),
        asset_rules(d + 4, "BTC", "b3"),
    ]:
        result = verdict.apply_rules(
            {"verdict": "идёт", "stops": []},
            3,
            before + [unexpected],
            d,
            d + 6,
            "paper",
            "1.3.1",
        )
        assert result[0]["verdict"] == "нет"
        assert len(result[1]) == 2 and result[1][1]["fields"] == ["resolutionSource"]


def test_missing_rule_snapshot_withholds_pass():
    d = verdict.DAY
    row = {
        "type": "decision",
        "lead": 1,
        "stage": "paper",
        "market": "M",
        "t_d": d,
        "epoch": 0,
        "file_version": "1.3",
    }
    report = verdict.apply_rules(
        {"verdict": "да", "verdict_at_ms": d + 1}, 1, [row], d, d + 1, "paper"
    )[0]
    assert report["verdict"] == "пауза"


def paired(i, when, price=".95"):
    p = Decimal(price)
    size = Decimal(10)
    fee = Decimal(".05") * p * (1 - p) * size
    common = {
        "type": "decision",
        "lead": 1,
        "id": str(i),
        "stage": "live",
        "market": str(i),
        "token": "winner",
        "cluster": str(i),
        "t_d": when,
        "status": "filled",
        "shares": "10",
        "avg_px": price,
        "limit": ".98",
        "fee_rate": ".05",
        "delta_s": 1 + i % 2,
        "sent_ms": when,
        "matched_ms": when + 100,
        "fee_usd": str(fee),
        "usdc_size": str(size * p + fee),
        "cost_usd": str(size * p + fee),
    }
    return [
        common,
        {**common, "stage": "twin"},
        {
            "type": "outcome",
            "market": str(i),
            "winner_token": "winner",
            "resolved_ms": when + 500,
        },
    ]


PAPER = {"verdict": "да", "stats": {"mean_usd": 0.25}}


def test_live_checks_run_on_full_variable_delay_stage():
    rows = [r for i in range(60) for r in paired(i, 1000 * i)]
    summary = micro.evaluate(1, rows, 0, 200000, PAPER, PAPER, lambda row: [])
    assert summary["verdict"] == "да"
    assert summary["settled"] == 60 and summary["losses"] == 0
    assert (
        summary["criteria"]["live_mean_vs_continued_paper_minus_2se"]["result"]
        == "PASS"
    )
    assert summary["verdict_at_ms"] == 59500


def test_known_late_fill_and_discrepant_fee():
    rows = paired(0, 0) + paired(1, 1000)
    rows[2]["known_at_ms"] = 2000
    report = micro.evaluate(1, rows, 0, 3000, PAPER, PAPER, lambda row: [])
    assert (
        report["verdict"] == "нет" and report["violations"][0]["why"] == "exposure_cap"
    )
    rows = paired(0, 0)
    rows[0]["cost_usd"] = rows[0]["usdc_size"] = "9.60"
    report = micro.evaluate(1, rows, 0, 1000, PAPER, PAPER, lambda row: [])
    assert report["stops"][0]["kind"] == "fee_discrepancy"


def test_live_deadline_uses_actual_match_time():
    end = micro.LIMITS[1][1] * micro.DAY
    rows = paired(0, end - 10)
    report = micro.evaluate(1, rows, 0, end + 1000, PAPER, PAPER, lambda row: [])
    assert report["filled"] == 0 and report["verdict"] == "слишком редко"


def test_blocked_orders_have_separate_twin_counts():
    rows = [r for i in range(60) for r in paired(i, 1000 * i)]
    live, twin, _ = paired(99, 1550)
    live.update(status="blocked_cap", cap="open_positions")
    rows += [live, twin]
    out = micro.evaluate(1, rows, 0, 200000, PAPER, PAPER, lambda row: [])
    assert out["verdict"] == "да"
    assert (
        out["blocked_cap"] == {"open_positions": 1} and out["blocked_twin_filled"] == 1
    )
    assert out["twin_filled"] == out["submitted"] == 60
    with pytest.raises(ValueError, match="twin"):
        micro.evaluate(1, rows[:-1], 0, 200000, PAPER, PAPER, lambda row: [])


def test_journal_time_cannot_be_extended_by_cli(tmp_path):
    path = tmp_path / "partial.jsonl.gz"
    add_jsonl(path, [hdr(), meta(verdict.DAY, "m")])
    with pytest.raises(ValueError, match="last journal"):
        verdict.generate(1, "paper", [path], verdict.DAY * 30, synthetic=True)


def test_cluster_contradiction_is_rejected():
    snapshot = {
        "type": "market_rules",
        "lead": 2,
        "market": "a",
        "ts_ms": 100,
        "feeSchedule": {"rate": 0.01},
        "event_id": "real",
    }
    decision = {
        "type": "decision",
        "stage": "paper",
        "lead": 2,
        "market": "a",
        "t_d": 101,
        "cluster": "invented",
    }
    with pytest.raises(ValueError, match="Cluster"):
        verdict.execution_fees([snapshot, decision], 2)


def test_filled_paper_at_known_book_gap_cannot_pass():
    d = verdict.DAY
    decision = {
        "type": "decision",
        "stage": "paper",
        "lead": 1,
        "market": "a",
        "id": "position",
        "file_version": "1.3",
        "epoch": 0,
        "t_d": d + 1000,
        "delta_s": 2,
        "status": "filled",
    }
    gap = {"type": "gap", "market": "a", "start_ms": d + 2900, "end_ms": d + 3100}
    rows = [meta(d, "a"), decision, gap]
    output = verdict.apply_rules(
        {"verdict": "да", "verdict_at_ms": d + 4000}, 1, rows, d, d + 4000, "paper"
    )[0]
    assert output["verdict"] == "пауза" and output["unconfirmed_fill_ids"] == [
        "position"
    ]


def test_missing_approval_does_not_start_forward_cohort(tmp_path):
    h = hdr()
    del h["approved_ms"]
    path = tmp_path / "waiting.gz"
    add_jsonl(path, [h])
    report = verdict.generate(1, "paper", [path], synthetic=True)
    assert (
        report["day0_ms"] is None
        and report["reason"] == "approval_or_registration_not_recorded"
    )
