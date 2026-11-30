import gzip
from hashlib import sha256
import json
import sqlite3

import pytest

from latency.tape_sweep import interim_report as report


def cell(early=10, late=15, lo=3, share=0.2, filled=15):
    return dict(
        early=early,
        late=late,
        pnl=early + late,
        per_week=round((early + late) * 7 / 90, 2),
        ci90=[lo, 40],
        top_cluster_share=share,
        clusters_filled=filled,
        orders_filled=19,
        events_tried=20,
    )


def row(fam, counts, sample_total_volume, prog, a, b):
    win = any(
        c["early"] > 0
        and c["late"] > 0
        and c["ci90"][0] > 0
        and (c["top_cluster_share"] or 1) <= 0.3
        and c["clusters_filled"] >= 10
        for c in [a, b]
    )
    return dict(
        family=fam,
        top3_wallets=[dict(w="token-private", profit=2, median_dt=3, prints=5)],
        markets=2,
        volume_of_markets=sample_total_volume,
        volume_in_family=1000,
        rows=counts,
        stale_profit_after5s_per_week=round(prog * 7 / 90, 2),
        stale_profit_after5s=prog,
        stale_usd_after5s=2359,
        sims={"UB|5|50|1": cell(), "R1|5|50|1": a, "R2|5|50|1": b},
        decision={
            "pass": win and prog * 7 / 90 >= 25,
            "after5s_ge_25_per_week": prog * 7 / 90 >= 25,
        },
    )


def setup(tmp_path, monkeypatch):
    data, dest, stage = (tmp_path / n for n in ("data", "dest", "stage"))
    for path in (data, dest, stage, stage / "out", stage / "tapes"):
        path.mkdir()
    monkeypatch.setattr(report.fetch, "DATA", data)
    monkeypatch.setattr(report.fetch, "HERE", dest)
    (dest / "sensitivity.md").write_text("existing final")
    sample = []
    statuses = []
    families = ("both", "late", "quiet")
    uni = {
        "families": {
            f: dict(volume=1000, markets=50, sample_volume=999, sample_markets=3)
            for f in families
        }
    }
    with sqlite3.connect(data / "state.sqlite") as db:
        db.executescript(
            "CREATE TABLE markets(cid, n, done, cursor); CREATE TABLE pages(cid, page, data)"
        )
        for f in families:
            for rank in (1, 2):
                c = f + str(rank)
                part = "late" if rank == 2 or f == "late" else "early"
                n = 0 if f == "quiet" and rank == 1 else 2
                m = dict(cid=c, fam=f, rank=rank, vol=50, part=part)
                sample.append(m)
                statuses.append(dict(cid=c, rank=rank, fam=f, rows=n))
                db.execute("INSERT INTO markets VALUES(?,?,1,NULL)", (c, n))
                db.execute(
                    "INSERT INTO pages VALUES(?,0,?)",
                    (
                        c,
                        gzip.compress(
                            json.dumps(
                                [[i, 1, 0, 0.5, 10, "secret-wallet"] for i in range(n)]
                            ).encode()
                        ),
                    ),
                )
    (stage / "tapes/status.jsonl").write_text(
        "".join(json.dumps(v) + "\n" for v in statuses)
    )
    a = cell(late=-1, lo=-1)
    b = cell(share=0.31)
    rows = [
        row("both", 4, 100, 405, cell(), a),
        row("late", 4, 100, 405, a, b),
        row("quiet", 2, 100, 0, a, b),
    ]
    (stage / "out/families.json").write_text(json.dumps(rows))
    (stage / "out/summary.json").write_text(
        json.dumps(
            dict(
                r_eff=2,
                markets_used=6,
                markets_failed=0,
                rows=10,
                families_passing=["both"],
            )
        )
    )
    (stage / "out/tables.md").write_text("### Table A\n")
    meta = dict(
        r_eff=2,
        markets=6,
        rows_seen=10,
        rows_retained=10,
        started_utc="2026-11-30T19:00:00Z",
        calculated_utc="2026-11-30T19:01:00Z",
        elapsed_minutes=1,
    )
    return stage, sample, uni, meta, dest


def test_rank_prefix_and_sensitivity_publish_once_without_identifiers(
    tmp_path, monkeypatch
):
    stage, sample, uni, meta, dest = setup(tmp_path, monkeypatch)
    original = report.sensitivity.write_report
    calls = []

    def variant(db, selected, universe, destination, check):
        calls.append((selected, universe, destination))
        assert destination != dest
        assert db.execute("PRAGMA query_only").fetchone()[0] == 1
        return original(db, selected, universe, destination, check)

    monkeypatch.setattr(report.sensitivity, "write_report", variant)
    manifest = report.publish(stage, sample, uni, meta)
    assert (
        len(calls) == 1
        and calls[0][0] == sample
        and calls[0][1]["families"]["quiet"]["sample_markets"] == 2
    )
    assert manifest["all_three"] == ["both"] and list(manifest["only_condition_1"]) == [
        "late"
    ]
    assert manifest["no_early_markets"] == ["late"] and manifest[
        "early_markets_but_no_prints"
    ] == ["quiet"]
    assert not manifest["only_condition_1"]["late"]["R1"]["condition_2"]
    assert not manifest["only_condition_1"]["late"]["R2"]["condition_3"]
    assert "token-private" not in json.dumps(manifest)
    for name, digest in manifest["files_sha256"].items():
        contents = (dest / name).read_bytes()
        assert sha256(contents).hexdigest() == digest
        assert b"token-private" not in contents and b"secret-wallet" not in contents
        assert "промежуточно" in contents.decode().splitlines()[0].lower()
    families = json.loads((dest / "families_interim.json").read_text())["families"]
    assert families[0]["weekly_usd"]["turnover"]["sample_per_week"] == pytest.approx(
        2359 * 7 / 90
    )
    assert families[0]["weekly_usd"]["stale_profit"][
        "family_per_week_volume_scaled"
    ] == pytest.approx(405 * 7 / 90 * 10)
    assert (
        "не записано заранее" in (dest / "sensitivity_interim.md").read_text().lower()
    )
    assert (dest / "sensitivity.md").read_text() == "existing final"


def test_invalid_market_and_failed_sensitivity_cannot_publish(tmp_path, monkeypatch):
    stage, sample, uni, meta, dest = setup(tmp_path, monkeypatch)
    sample[1]["rank"] = 3
    with pytest.raises(ValueError, match="rank"):
        report.publish(stage, sample, uni, meta)
    sample[1]["rank"] = 2
    with sqlite3.connect(report.fetch.DATA / "state.sqlite") as db:
        db.execute("UPDATE markets SET done=0")
    with pytest.raises(ValueError, match="incomplete"):
        report.publish(stage, sample, uni, meta)
    assert list(dest.glob("*interim*")) == []


def test_missing_unit_volume_does_not_extrapolate_and_losses_keep_sign():
    a = cell(early=-6, late=-4, lo=-20, share=None)
    v = report.enrich(
        row("f", 0, 0, 0, a, a),
        [dict(vol=0)] * 2,
        dict(early_rows=0, late_rows=0, early_markets=1, late_markets=1),
        dict(volume=1000),
    )
    assert v["weekly_usd"]["R1"]["family_per_week_volume_scaled"] is None
    assert v["weekly_usd"]["R1"]["sample_per_week"] < 0
