from latency.postgame.capture import Segment
from latency.postgame.engine import Engine
from latency.postgame.service import SECOND, WEEK, apply_sealed, configuration


def test_sealed_replay_and_week_clock(tmp_path):
    t = 100 * SECOND
    rows = [
        (t, {"kind": "gap", "reason": "startup"}),
        (t + SECOND, {"kind": "book", "condition_id": "unknown"}),
        (t + 5 * SECOND, {"kind": "heartbeat"}),
        (t + 8 * SECOND, {"kind": "gap", "reason": "disconnect", "since_ns": t + 5 * SECOND}),
        (t + 40 * SECOND, {"kind": "connected"}),
        (t + 42 * SECOND, {"kind": "heartbeat"}),
        (t + 43 * SECOND, {"kind": "heartbeat"}),
    ]
    segment = Segment(tmp_path / "segments", t)
    for ns, row in rows:
        segment.put(ns, ns, [row])
    segment.seal()
    (tmp_path / "segments/unfinished.jsonl.zst.open").touch()
    with Engine(tmp_path / "paper.sqlite") as engine:
        result = apply_sealed(tmp_path, engine)
        assert result["coverage"]["confirmed_ns"] == 5 * SECOND
        assert result["coverage"]["gaps"] == 1
        assert result["first_week_utc_ns"] == t + SECOND + WEEK
        assert result["coverage"]["segments"] == 1
        assert apply_sealed(tmp_path, engine)["coverage"] == result["coverage"]
        # Simulate a crash after the engine committed and before its coverage receipt.
        with engine.db:
            engine.db.execute("DELETE FROM capture_meter")
        assert apply_sealed(tmp_path, engine)["coverage"] == result["coverage"]


def test_install_jobs_are_distinct_and_read_only(tmp_path):
    configs = [configuration(name, tmp_path, "/python") for name in ("catalog", "capture", "paper")]
    assert len({c["Label"] for c in configs}) == 3
    assert all(c["ProgramArguments"][0] == "/python" for c in configs)
    assert configs[0]["StartInterval"] == 300
    assert "KeepAlive" not in configs[0]
    assert all(c["KeepAlive"] for c in configs[1:])
