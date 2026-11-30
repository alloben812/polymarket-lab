from datetime import datetime, UTC
from decimal import Decimal
import gzip, json
from hashlib import sha256
import pytest
from . import semantic_store as store


def forbidden(*args):
    pytest.fail("a valid checkpoint must not make another archive request")


def test_exact_typed_hour_and_repeat_ties(tmp_path):
    cid = bytes(32)
    hour = "2026-08-18T14"
    market_time = datetime(2026, 8, 18, 14, tzinfo=UTC)
    source = {
        cid: [
            dict(
                event_type="opening",
                safe=True,
                received_ms=9,
                row_ordinal=-2,
                sequence=-2,
            ),
            dict(
                asset_id=bytes.fromhex("14" * 32),
                timestamp=market_time,
                price=Decimal("0.9400"),
                received_ms=10,
                row_ordinal=1,
                sequence=8,
                mirror_dropped=True,
            ),
            dict(price=Decimal("0.08"), received_ms=10, row_ordinal=2, sequence=9),
        ]
    }
    expected = (source, {cid: ("1", "2")}, {"manifest": "scope"}, False)
    assert (
        store.checkpoint_hour(tmp_path, "day", hour, "proof", lambda: expected[:3])
        == expected
    )
    restored = store.checkpoint_hour(tmp_path, "day", hour, "proof", forbidden)
    assert restored == (*expected[:3], True)
    assert (
        str(restored[0][cid][1]["price"]) == "0.9400"
        and restored[0][cid][1]["timestamp"] == market_time
    )
    with pytest.raises(ValueError, match="mismatch"):
        store.checkpoint_hour(tmp_path, "day", hour, "different universe", forbidden)
    tape = tmp_path / "hours" / "day" / (hour + ".jsonl.gz")
    tape.write_bytes(tape.read_bytes() + b"x")
    with pytest.raises(ValueError, match="mismatch"):
        store.checkpoint_hour(tmp_path, "day", hour, "proof", forbidden)


def test_day_seal_writes_gzip_before_receipt(tmp_path, monkeypatch):
    pytest.importorskip("pyarrow")
    from . import semantic_replay as replay

    monkeypatch.setattr(replay, "OUT", tmp_path)
    m = dict(
        market={"semantic_class": "above", "slug": "token"},
        rows_read=9,
        canonical="1",
        grids=[],
    )
    note = replay.seal("2026-08-18", [m], [], [], {}, {"code": "hash"}, "cohort")
    file = tmp_path / "days" / note["file"]
    first = file.read_bytes()
    assert note["sha256"] == sha256(first).hexdigest()
    assert json.loads(gzip.decompress(first)) == m and note["scope_sha256"] == "cohort"
    assert (
        replay.seal("2026-08-18", [m], [], [], {}, {"code": "hash"}, "cohort") == note
    )
    assert first == file.read_bytes()
    with pytest.raises(TypeError):
        store.write_gzip(file, [{"unknown": object()}])
    assert first == file.read_bytes() and not list(file.parent.glob("*.writing"))


def test_range_recovery_and_scope(tmp_path):
    raw = b"alpha"
    read = store.RangeCache(tmp_path)
    assert read.get("u", (0, 4, 9), lambda: raw) == raw
    assert store.RangeCache(tmp_path).get("u", (0, 4, 9), forbidden) == raw
    assert read.get("other", (0, 4, 9), lambda: b"beta!") == b"beta!"
    for p in tmp_path.glob("*.part"):
        if p.read_bytes()[64:] == raw:
            p.write_bytes(b"0" * 64 + raw)
    with pytest.raises(ValueError, match="checksum"):
        read.get("u", (0, 4, 9), forbidden)


def test_global_canonical_selection_survives_process_and_reindexes(
    tmp_path, monkeypatch
):
    pa = pytest.importorskip("pyarrow")
    from . import semantic_replay as replay

    monkeypatch.setattr(replay, "OUT", tmp_path)
    a, b, c = (bytes([x]) * 32 for x in (1, 2, 3))
    doc = {
        "canonical_token_map": {
            "object": "v3.1/maps/canonical-tokens-unit.parquet",
            "sha256": "f" * 64,
        }
    }
    one = replay.SparseArchive(None, lambda **_: None)
    one.all_ids = {a, b, c}

    def source(*_):
        one.reader.ranges = 10
        one.reader.proof.update(b"proof")
        return {a: ("1", "2"), b: ("3", "4")}

    monkeypatch.setattr(one, "read_map", source)
    assert one.canonical(doc, pa.array([a])) == {a: ("1", "2")}
    two = replay.SparseArchive(None, lambda **_: None)
    two.all_ids = {a, b, c}
    monkeypatch.setattr(two, "read_map", forbidden)
    assert two.canonical(doc, pa.array([b, c])) == {b: ("3", "4")}
    assert one.map_receipts == two.map_receipts and two.reader.ranges == 0
