import pytest

pa = pytest.importorskip("pyarrow")
import pyarrow.parquet as pq
from . import extract


def test_filter_and_project_prints_before_identity_then_resume(tmp_path, monkeypatch):
    h = "2026-10-04T14"
    ts = extract.milliseconds(h)
    ba = bytes(31) + b"1"
    bb = bytes(31) + b"2"
    cid = bytes(32)
    t = pa.table(
        dict(
            event_type=["last_trade_price"] * 8,
            market=[cid] * 8,
            asset_id=[ba] * 6 + [bb, bb],
            timestamp=[ts + i * 1000 for i in range(8)],
            recv_lag_ms=[0] * 8,
            row_ordinal=list(range(8)),
            price=[0.5] * 5 + [0.53, 0.4, 0.3],
        )
    )
    path = tmp_path / "sports.parquet"
    pq.write_table(t, path, row_group_size=5)
    proof = {"files": [dict(role="lean", file="local.parquet", row_groups=2)]}
    cache = type(
        "Cache", (), {"wire": type("Wire", (), {"update": lambda *a, **kw: None})()}
    )()
    monkeypatch.setattr(extract, "permitted", lambda root: None)
    monkeypatch.setattr(extract, "open_part", lambda *a: pq.ParquetFile(path))
    db = extract.spool(tmp_path / "work.sqlite")
    extract.discover(tmp_path, cache, db, h, proof, ts)
    ids = extract.prospective(db, ts)
    assert ids == ["0x" + cid.hex()]
    calls = []
    monkeypatch.setattr(extract, "open_part", lambda *a: calls.append(a))
    extract.discover(tmp_path, cache, db, h, proof, ts)
    assert calls == [] and db.execute("SELECT count(*) FROM tape").fetchone() == (8,)
    assert extract.decisions(
        db, ids[0], [str(int.from_bytes(x, "big")) for x in [ba, bb]], ts
    )
    db.close()
