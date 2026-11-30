from decimal import Decimal
import gzip
import json

import pytest

from .metrics import archive_event, compare, mac_events
from . import runner

SAMPLE = dict(
    condition_id="0xabc", tokens=["1", "2"], venue_start_ms=900, venue_end_ms=1_100
)
ASSET = (1).to_bytes(32, "big")


def market(kind, stamp=1_000, **kwargs):
    return dict(
        event_type=kind, market="0xabc", asset_id="1", timestamp=str(stamp), **kwargs
    )


def test_common_rows_match_across_batching_decimals_and_reordering():
    asks = [dict(price=".70", size="2.000")]
    bids = [dict(price=".58", size="3"), dict(price="0.60", size="1")]
    snap = market("book", bids=bids, asks=asks)
    diff = dict(side="BUY", price=".60", size="10", best_bid=".60", best_ask=".7")
    grouped = market(
        "price_change",
        price_changes=[dict(asset_id="1", **diff), dict(asset_id="7", **diff)],
    )
    projected = {k: v for k, v in grouped.items() if k != "market"}
    projected["price_changes"] = [diff]
    mac = list(mac_events([snap, grouped], 1_004_999_000, SAMPLE))
    assert list(mac_events(projected, 1_004_999_000, SAMPLE)) == mac[1:]
    base = dict(asset_id=ASSET, timestamp=1000, recv_lag_ms=8)
    arc = [
        archive_event(
            dict(base, event_type="book", bids=list(reversed(bids)), asks=asks), SAMPLE
        ),
        archive_event(
            dict(base, event_type="price_change", **diff, size_override=0), SAMPLE
        ),
    ]
    result = compare(mac, arc)
    assert result["unmatched_mac"] == result["unmatched_archive"] == 0
    assert result["archive_minus_mac_ms"]["p50"] == 3.001
    assert result["best_quotes"]["comparable"] == result["best_quotes"]["equal"] == 1


def test_opposite_token_and_ambiguous_duplicates_do_not_fabricate_latency():
    quote = market("best_bid_ask", best_bid=".2", best_ask=".3")
    second = market("best_bid_ask", best_bid=".21", best_ask=".3")

    def records(rows):
        return list(mac_events(rows, 1_004_000_000, SAMPLE))

    mac = records(
        [quote, quote, second, dict(quote, asset_id="2"), dict(quote, market="other")]
    )
    arc = records([quote, dict(quote, timestamp="1099"), dict(quote, timestamp="1100")])
    result = compare(mac, arc)
    assert result["mac_events"] == 4
    assert result["archive_events"] == 2
    assert result["unmatched_mac"] == 3 and result["unmatched_archive"] == 1
    assert result["archive_minus_mac_ms"] == {"n": 0}
    assert result["duplicate_matched_occurrences_without_latency"] == 1
    assert result["best_quotes"]["ambiguous"] == 1
    assert result["best_quotes"]["match_fraction"] is None


def test_independent_comparison_of_different_quotes_at_identical_venue_time():
    m = list(
        mac_events(
            market("best_bid_ask", best_bid=".1", best_ask=".4"), 1_000_000_000, SAMPLE
        )
    )
    a = [
        archive_event(
            dict(
                event_type="best_bid_ask",
                asset_id=ASSET,
                timestamp=1000,
                recv_lag_ms=-50,
                best_bid=Decimal(".2"),
                best_ask=Decimal(".4"),
            ),
            SAMPLE,
        )
    ]
    out = compare(m, a)
    assert out["matched_occurrences"] == 0 and out["best_quotes"]["match_fraction"] == 0


def test_incomplete_day_defers_every_payload_read(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "OUT", tmp_path)
    monkeypatch.setattr(
        runner, "availability", lambda reader, plan: {"missing_hours": ["15"]}
    )

    def fail(*args):
        pytest.fail("archive sampling before publication")

    monkeypatch.setattr(runner, "archive_rows", fail)
    assert runner.execute("run") == {"missing_hours": ["15"]}
    assert not (tmp_path / "pinned-revision.json").exists()


def test_local_tape_requires_closed_source_and_verifies_reducer_hash(
    tmp_path, monkeypatch
):
    data = tmp_path / "data"
    out = data / "archive_compare"
    (out / "local").mkdir(parents=True)
    monkeypatch.setattr(runner, "DATA", data)
    monkeypatch.setattr(runner, "OUT", out)
    plan = {"source_segment": "987"}
    sample = dict(SAMPLE, source="sources")
    with pytest.raises(ValueError, match="still open"):
        runner.local_rows(plan, sample)
    (data / "sources/987").mkdir(parents=True)
    (data / "sources/987/done.json").write_text("{}")
    tape = out / "local/987-book.jsonl.gz"
    with gzip.open(tape, "wt") as f:
        f.write(
            json.dumps(
                dict(
                    t="market",
                    ms=1005,
                    e=market("last_trade_price", price=".4", size="10", side="BUY"),
                )
            )
            + "\n"
        )
    events, meta = runner.local_rows(plan, sample)
    assert len(events) == 1 and meta["files"] == 1
    reduced = data / "sources/reduced"
    reduced.mkdir()
    (reduced / "987.json").write_text(json.dumps(dict(files={"book.jsonl.gz": "bad"})))
    with pytest.raises(ValueError, match="sealed source hash"):
        runner.local_rows(plan, sample)


def test_pinned_parquet_range_to_matching_market_report():
    import io
    from hashlib import sha256

    pa = pytest.importorskip("pyarrow")
    import pyarrow.parquet as pq

    cid = b"\xab" * 32
    other = b"\xcd" * 32
    sample = dict(SAMPLE, condition_id="0x" + cid.hex())
    name = "2026-11-30T15.crypto.parquet"
    table = pa.table(
        dict(
            market=pa.array([cid, other], type=pa.binary(32)),
            event_type=["last_trade_price"] * 2,
            asset_id=pa.array([ASSET, ASSET], type=pa.binary(32)),
            timestamp=[1000, 1000],
            recv_lag_ms=[3, 4],
            price=["0.6", "0.5"],
            size=["20", "10"],
            side=["BUY", "BUY"],
        )
    )
    f = io.BytesIO()
    pq.write_table(table, f)
    blob = f.getvalue()
    digest = sha256(blob).hexdigest()
    desc = dict(file=name, size=len(blob), sha256=digest, role="lean")
    manifest = dict(
        hour="2026-11-30/15", layout_check="PASS", generation="a" * 36, files=[desc]
    )
    tree = [dict(path=name, size=len(blob), lfs=dict(oid=digest))]

    class Reader:
        def fetch(self, url, cap, byte_range=None):
            if byte_range:
                lo, hi, size = byte_range
                assert size == len(blob) and cap == hi - lo + 1
                return blob[lo : hi + 1]
            return json.dumps(tree if "/tree/" in url else manifest).encode()

    rows, proof = runner.archive_rows("15", [sample], "fake", Reader())
    assert not proof["market_index_verified"]
    assert proof["full_hour_rows_by_condition"] == {cid.hex(): 1}
    events = rows[cid]
    assert len(events) == 1 and events[0].receive_ns == 1_003_000_000
    assert proof["selected_interval_rows_by_condition_and_kind"][cid.hex()] == {
        "last_trade_price": 1
    }


def test_429_persists_rate_and_wait_and_403_is_terminal(tmp_path, monkeypatch):
    from urllib.error import HTTPError
    import json

    monkeypatch.setattr(runner, "OUT", tmp_path)
    monkeypatch.setattr(runner.time, "sleep", lambda n: None)
    monkeypatch.setattr(runner, "protect", lambda: None)
    calls = []

    def deny(request, timeout):
        calls.append(request.full_url)
        status = 429 if len(calls) == 1 else 403
        raise HTTPError(request.full_url, status, "denied", {}, None)

    monkeypatch.setattr(runner, "urlopen", deny)
    before = runner.time.time()
    with pytest.raises(HTTPError) as exc:
        runner.Reader().fetch("https://example.org/test", 100)
    assert exc.value.code == 403
    persisted = json.loads((tmp_path / "rate.json").read_bytes())
    assert persisted["wait_until"] >= before + 90
    assert persisted["bytes_per_second"] == runner.RATE / 2
    assert persisted["interval"] == 2
    with pytest.raises(PermissionError, match="403"):
        runner.Reader().fetch("https://example.org/test?limit=2", 100)
    assert len(calls) == 2
    with pytest.raises(HTTPError) as other:
        runner.Reader().fetch("https://example.org/another-revision/test", 100)
    assert other.value.code == 403 and len(calls) == 3
