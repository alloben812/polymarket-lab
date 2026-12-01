from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha1, sha256
import io
import json
from urllib.error import HTTPError

import pytest
from importlib import import_module
from latency.book_gate import part_b as runner, part_b_net as net

pa = pytest.importorskip("pyarrow")
pq = pytest.importorskip("pyarrow.parquet")
src = import_module("latency.book_gate.part_b_source")
replay = import_module("latency.book_gate.part_b_replay")


def test_every_archive_trade_required_for_final_busiest_hours(tmp_path, monkeypatch):
    h = "2026-10-01T00"
    cid1, cid2 = bytes([1]) * 32, bytes([2]) * 32
    data = pa.table(
        dict(
            event_type=["last_trade_price", "last_trade_price", "price_change"],
            market=[cid1, cid2, cid1],
            price=[Decimal(".5"), Decimal(".9"), Decimal(".7")],
            size=[Decimal("100"), Decimal("200"), Decimal("2000")],
            sub_tag=["other", "mlb", "mlb"],
        )
    )
    obj = io.BytesIO()
    pq.write_table(data, obj)
    payload = obj.getvalue()
    desc = dict(
        file="sports.parquet",
        role="lean",
        category="sports",
        sub_tag=None,
        size=len(payload),
        row_groups=1,
        sha256=sha256(payload).hexdigest(),
    )
    m = {
        "files": [desc],
        "sub_tag_rows": {"sports": {"mlb": 2, "other": 1}},
        "products": {"last_trade_price": {"row_count": 2}},
    }
    tree = {"sports.parquet": {"lfs": {"oid": desc["sha256"]}, "size": len(payload)}}

    class Reader:
        def fetch(self, url, limit, byte_range):
            lo, hi, size = byte_range
            assert size == len(payload)
            return payload[lo : hi + 1]

    monkeypatch.setattr(src, "index", lambda *args: ("base/", m, "manifest", tree))
    with runner.init(tmp_path) as db:
        db.executemany(
            "INSERT INTO metadata VALUES(?,?,?,?,?)",
            [
                ("0x" + c.hex(), family, family + "-game", "match", 0.05)
                for c, family in [(cid1, "lol"), (cid2, "mlb")]
            ],
        )
        quick = src.rank_hour(db, Reader(), h, ["lol", "mlb"], lambda **kw: None)
        full = src.rank_hour(
            db, Reader(), h, ["lol", "mlb"], lambda **kw: None, all_categories=True
        )
        assert Decimal(quick["usd"]["mlb"]) == 180 and Decimal(quick["usd"]["lol"]) == 0
        assert Decimal(full["usd"]["lol"]) == 50 and full["trade_rows"]["mlb"] == 1
        m["products"]["last_trade_price"]["row_count"] = 3
        with pytest.raises(ValueError, match="reconcile"):
            src.rank_hour(
                db, Reader(), h, ["lol", "mlb"], lambda **kw: None, all_categories=True
            )


def test_top8_uses_dollars_tie_break_chronological_and_seal_requires_exhaustion(
    tmp_path,
):
    hours = [(f"2026-10-01T{i:02}", ["lol", "mlb"]) for i in range(10)]
    with runner.init(tmp_path) as db:
        for i, (h, fs) in enumerate(hours):
            blob = json.dumps(
                dict(
                    usd={
                        "lol": "2" if i in (8, 9) else "1",
                        "mlb": "0",
                        "unknown": "0",
                    },
                    trade_rows={"lol": 10 - i, "mlb": 0},
                )
            )
            db.execute(
                "INSERT INTO ranked VALUES (?,?,?,?)", (h, "ok", runner.dig(blob), blob)
            )
        provisional = runner.best(db, hours)
        final = runner.best(db, hours, exhaustive=True)
        assert not provisional["lol"]["selection_complete"]
        assert final["lol"]["selection_complete"]
        assert [r["hour"] for r in final["lol"]["top"]] == [
            hours[i][0] for i in [8, 9, 0, 1, 2, 3, 4, 5]
        ]
        db.execute("UPDATE ranked SET status='missing' WHERE hour=?", (hours[-1][0],))
        assert not runner.best(db, hours, exhaustive=True)["mlb"]["selection_complete"]
        db.execute("UPDATE ranked SET doc='{}' WHERE hour=?", (hours[0][0],))
        with pytest.raises(ValueError, match="digest"):
            runner.best(db, hours)


def test_opening_and_unique_canonical_only_with_causal_evidence():
    raw = bytes([1]) * 32
    start = 100_000
    snap = dict(
        asset_id=raw,
        book_as_of=datetime.fromtimestamp(99, UTC),
        bba_as_of=datetime.fromtimestamp(98, UTC),
        best_bid=Decimal(".42"),
        best_ask=Decimal(".51"),
        derived=False,
        bids=[dict(price=Decimal(".4"), size=Decimal("5"))],
        asks=[],
    )
    msg = dict(
        asset_id=raw,
        timestamp=datetime.fromtimestamp(99.9, UTC),
        event_type="price_change",
    )
    assert replay.causal_open([snap], [], raw, start)["best_bid"] == Decimal(".42")
    assert replay.causal_open([snap], [msg], raw, start)["depth_proven"] is False
    assert replay.causal_open([snap], [msg], raw, start)["quote_proven"] is True
    snap["bba_as_of"] = datetime.fromtimestamp(101, UTC)
    assert replay.causal_open([snap], [msg], raw, start) is None
    assert (
        replay.canonical(
            [
                dict(asset_id=raw, event_type="best_bid_ask"),
                dict(asset_id=bytes(32), event_type="best_bid_ask"),
            ]
        )
        is None
    )


def test_common_refusal_persists_for_every_archive_consumer(tmp_path, monkeypatch):
    calls = []

    def request(req, timeout):
        calls.append(req)
        raise HTTPError(req.full_url, 403, "refused", {}, None)

    monkeypatch.setattr(net, "urlopen", request)
    for consumer in ("c6b", "c11", "c10-2051"):
        with pytest.raises(PermissionError, match="403"):
            net.Reader(consumer, root=tmp_path).fetch(
                "https://huggingface.co/example", 100
            )
    assert len(calls) == 1
    state = json.loads((tmp_path / net.POLICY).read_bytes())
    assert state["huggingface.co"]["stop"] == "HTTP 403"


class ManifestReader:
    hour = "2026-10-27T02"
    location = "2026-10-27/02"
    name = hour + ".manifest.json"

    def __init__(self, size, *, lfs=False):
        self.calls = []
        document = json.dumps(
            {"hour": self.location, "layout_check": "PASS", "sub_tag_rows": {}}
        ).encode()
        self.raw = document.ljust(size)
        spec = {
            "type": "file",
            "path": f"v3.1/{self.location}/{self.name}",
            "size": size,
        }
        if lfs:
            spec["lfs"] = {"oid": sha256(self.raw).hexdigest(), "size": size}
        else:
            spec["oid"] = sha1(f"blob {size}\0".encode() + self.raw).hexdigest()
        self.listing = [spec]
        self.shorten_at = None

    def fetch(self, url, limit, byte_range=None):
        self.calls.append((url, limit, byte_range))
        assert limit <= src.INDEX_RESPONSE_LIMIT
        if url == src.API + self.location + "?limit=1000":
            return json.dumps(self.listing).encode()
        assert url == src.ROOT + "/" + self.location + "/" + self.name
        if not self.listing:
            raise HTTPError(url, 404, "absent", {}, None)
        if byte_range is None:
            assert len(self.raw) <= limit
            return self.raw
        start, end, size = byte_range
        assert size == len(self.raw) and end - start + 1 == limit
        data = self.raw[start : end + 1]
        return data[:-1] if start == self.shorten_at else data


@pytest.mark.parametrize(
    "size,lfs", [(500, False), (5_499_453, True), (5_499_453, False)]
)
def test_index_checks_manifest_identity_in_bounded_requests(size, lfs):
    reader = ManifestReader(size, lfs=lfs)
    _, doc, digest, _ = src.index(reader, reader.hour)
    assert doc["hour"] == reader.location and digest == sha256(reader.raw).hexdigest()
    assert len(reader.calls) == (2 if size == 500 else 3)
    assert [call[2] for call in reader.calls[1:]] == (
        [None] if size == 500 else [(0, 3_999_999, size), (4_000_000, size - 1, size)]
    )


@pytest.mark.parametrize("lfs", [False, True])
def test_index_fails_closed_on_wrong_manifest_hash(lfs):
    reader = ManifestReader(500, lfs=lfs)
    reader.raw = reader.raw.replace(b"PASS", b"pass")
    with pytest.raises(ValueError, match="differs from pinned Git object"):
        src.index(reader, reader.hour)


def test_index_rejects_partial_or_oversize_manifest_and_preserves_404():
    reader = ManifestReader(5_499_453)
    reader.shorten_at = 4_000_000
    with pytest.raises(ValueError, match="incomplete archive manifest range"):
        src.index(reader, reader.hour)
    reader.calls.clear()
    reader.listing[0]["size"] = src.MANIFEST_SIZE_LIMIT + 1
    with pytest.raises(ValueError, match="outside bounded read"):
        src.index(reader, reader.hour)
    assert len(reader.calls) == 1
    reader.listing.clear()
    with pytest.raises(HTTPError) as caught:
        src.index(reader, reader.hour)
    assert caught.value.code == 404
