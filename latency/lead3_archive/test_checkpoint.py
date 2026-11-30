import fcntl
import json
import sqlite3

from latency.lead3_archive import checkpoint


def test_only_rescore_when_the_sealed_evidence_changes(tmp_path):
    assert checkpoint.observe(tmp_path)["state"] == "waiting_for_sealed_day"
    days = tmp_path / "days"
    days.mkdir()
    name = "2026-08-18.decisions.jsonl.gz"
    raw = days / name
    raw.write_bytes(b"x")
    (days / "2026-08-18.json").write_text(json.dumps({"decision_file": name}))
    with sqlite3.connect(tmp_path / "catalog.sqlite") as db:
        db.execute("create table days(day text)")
        db.execute("create table rejected(cid text)")
    calls = []

    def score(shift):
        assert shift == 0
        calls.append(1)
        return dict(
            days_processed=1, verdict="INCONCLUSIVE", sample=dict(filled=0, losses=0)
        )

    assert checkpoint.observe(tmp_path, score)["state"] == "checked"
    assert checkpoint.observe(tmp_path, score)["state"] == "unchanged"
    raw.write_bytes(b"more")
    assert checkpoint.observe(tmp_path, score)["state"] == "checked"
    with sqlite3.connect(tmp_path / "catalog.sqlite") as db:
        db.execute("insert into days values ('2026-08-19')")
    assert checkpoint.observe(tmp_path, score)["state"] == "checked"

    def racing(shift):
        raw.write_bytes(b"late bytes")
        return score(shift)

    raw.write_bytes(b"trigger")
    assert (
        checkpoint.observe(tmp_path, racing)["state"] == "evidence_changed_during_check"
    )
    assert len(calls) == 4


def test_concurrent_check_does_not_read_or_replace_reports(tmp_path):
    with (tmp_path / "primary-checkpoint.lock").open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        assert checkpoint.observe(tmp_path) == {"state": "checking"}
