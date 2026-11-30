from datetime import UTC, datetime
from decimal import Decimal
from urllib.error import HTTPError

import pytest

pa = pytest.importorskip("pyarrow")
from latency.book_gate.opening_history import (  # noqa: E402
    HOUR_MS,
    extend_opening_history,
    validate_book,
)
from latency.book_gate.test_frames import row  # noqa: E402


HOUR = "2026-11-20T01"
START = int(datetime.fromisoformat(HOUR).replace(tzinfo=UTC).timestamp()) * 1000
OLDER = "2026-11-19T23"
OLDEST = "2026-11-19T22"
FIRST, SECOND, THIRD = (n.to_bytes(32) for n in (11, 12, 13))
MAP = {
    cid: dict(
        market=cid,
        canonical_token=bytes([i]) * 32,
        complement_token=bytes([i + 4]) * 32,
    )
    for i, cid in enumerate((FIRST, SECOND, THIRD), 1)
}


def event(cid, receipt, ordinal, kind="book", *, asset=None, **kw):
    r = row(
        START + receipt - 5,
        ordinal,
        ".40",
        ".45",
        asset or MAP[cid]["canonical_token"],
        kind,
    )
    return dict(r, market=cid, received_ms=START + receipt, **kw)


def partition(label):
    name = f"{label}.sports"
    return dict(
        hour=label.replace("T", "/"),
        generation="test-version",
        layout_check="PASS",
        layout_split={"parts": {"sports": 1}},
        files=[
            {"category": "sports", "role": "lean", "file": name + ".parquet"},
            {
                "category": "sports",
                "role": "provenance",
                "file": name + ".provenance.parquet",
            },
        ],
    )


class Archive:
    def __init__(self, records, *, maps=None, manifests=None):
        self.records = records
        self.maps = maps or {}
        self.manifests = manifests or {}
        self.requests = []

    def hour(self, label, ids):
        self.requests.append((label, ids))
        if label not in self.records:
            raise HTTPError("test", 404, "missing", {}, None)
        rows = [r for r in self.records[label] if r["market"] in ids]
        return (pa.Table.from_pylist(rows) if rows else None), self.manifests.get(
            label, partition(label)
        )

    def canonical(self, doc):
        label = doc["hour"].replace("/", "T")
        return pa.Table.from_pylist(list(self.maps.get(label, MAP).values()))


def extend(arc, rows, bound=2):
    return extend_opening_history(
        arc,
        HOUR,
        pa.Table.from_pylist(rows),
        MAP,
        warmup_hours=1,
        max_extra_hours=bound,
    )


def test_backwards_search_preserves_intervening_deltas_and_receipt_ties():
    # THIRD has valid opening depth in the base hour. No extra request may include it.
    base = [event(c, 1000, i, "price_change") for i, c in enumerate(MAP)]
    base.extend([event(THIRD, -100_000, 97), event(FIRST, 40_000, 98)])
    stamp = -HOUR_MS - 5000
    arc = Archive(
        {
            OLDER: [
                event(FIRST, stamp, 7),
                event(FIRST, stamp, 4, "price_change"),  # same ms, before seed
                event(FIRST, stamp, 8, "price_change"),
                event(SECOND, stamp + 1, 10, "price_change"),
                event(SECOND, stamp - 1, 9, asset=MAP[SECOND]["complement_token"]),
            ],
            OLDEST: [
                event(SECOND, -2 * HOUR_MS - 9000, 13),
                event(FIRST, -2 * HOUR_MS - 9000, 1),
            ],
        }
    )
    extra, audit = extend(arc, base)
    assert arc.requests == [(OLDER, [FIRST, SECOND]), (OLDEST, [SECOND])]
    assert extra["row_ordinal"].to_pylist() == [7, 8, 13, 9, 10]
    assert (
        audit["candidate_markets"],
        audit["recovered_markets"],
        audit["unresolved_markets"],
    ) == (2, 2, 0)
    assert audit["seed_by_market"][FIRST.hex()] == {
        "hour": OLDER,
        "received_ms": START + stamp,
        "sequence": 7,
        "row_ordinal": 7,
    }


def test_missing_middle_hour_prevents_reaching_an_older_book():
    base = [event(FIRST, 50_000, 1)]
    arc = Archive({OLDEST: [event(FIRST, -2 * HOUR_MS - 5, 11)]})
    extra, audit = extend(arc, base)
    assert extra is None and arc.requests == [(OLDER, [FIRST])]
    assert audit["unresolved_reasons"][FIRST.hex()] == f"missing partition {OLDER}"


def test_changed_canonical_mapping_and_late_receipt_cannot_seed():
    # Even with old venue timestamps the record actually received in the target hour fails.
    delayed = event(SECOND, 1000, 3)
    delayed.update(timestamp=START - 2 * HOUR_MS, recv_lag_ms=2 * HOUR_MS + 1000)
    maps = {
        OLDER: {
            **MAP,
            FIRST: {**MAP[FIRST], "canonical_token": MAP[FIRST]["complement_token"]},
        }
    }
    arc = Archive({OLDER: [event(FIRST, -HOUR_MS - 10, 4), delayed]}, maps=maps)
    extra, audit = extend(arc, [event(FIRST, 700, 1), event(SECOND, 700, 2)])
    assert (
        extra is None
        and audit["recovered_markets"] == 0
        and audit["unresolved_markets"] == 2
    )
    assert "canonical" in audit["unresolved_reasons"][FIRST.hex()]
    assert "receipt outside" in audit["unresolved_reasons"][SECOND.hex()]
    assert len(arc.requests) == 1


def test_missing_seed_exhausts_the_bound_without_publishing_partial_depth():
    arc = Archive({OLDER: [event(FIRST, -HOUR_MS - 1000, 3, "price_change")]})
    extra, audit = extend(arc, [event(FIRST, 44_000, 1)], bound=1)
    assert extra is None and audit["unresolved_markets"] == 1
    assert audit["searched_hours"] == [OLDER]
    assert audit["seed_by_market"] == {}


def test_covered_or_inactive_markets_trigger_no_history_download():
    base = [
        event(FIRST, -100_000, 1),
        event(FIRST, 40_000, 2),
        # Only the complementary asset had a snapshot in the target hour.
        event(SECOND, 45_000, 3, asset=MAP[SECOND]["complement_token"]),
    ]
    arc = Archive({})
    extra, audit = extend(arc, base)
    assert extra is None and arc.requests == []
    assert audit["candidate_markets"] == audit["unresolved_markets"] == 0


def test_failed_rate_limit_is_propagated_without_skipping_a_partition():
    class RateLimited(Archive):
        def hour(self, label, ids):
            self.requests.append((label, ids))
            raise HTTPError("test", 429, "limited", {}, None)

    arc = RateLimited({})
    with pytest.raises(HTTPError) as caught:
        extend(arc, [event(FIRST, 40_000, 1)])
    assert caught.value.code == 429 and arc.requests == [(OLDER, [FIRST])]


def test_missing_split_shard_is_an_error_even_when_the_market_was_absent():
    doc = partition(OLDER)
    doc["layout_split"]["parts"]["sports.nba"] = 1
    arc = Archive({OLDER: []}, manifests={OLDER: doc})
    with pytest.raises(ValueError, match="sports shards incomplete"):
        extend(arc, [event(FIRST, 40_000, 1)])


def test_invalid_receipt_or_corrupt_depth_is_rejected():
    inconsistent = event(FIRST, -HOUR_MS - 5, 1)
    inconsistent["timestamp"] -= 1200
    invalid = [
        (inconsistent, "receipt does not match"),
        (event(FIRST, -HOUR_MS - 5, 1, bids=None), "full book lacks bids"),
        (
            event(
                FIRST,
                -HOUR_MS - 5,
                1,
                bids=[{"price": Decimal(".3"), "size": Decimal("-1")}],
            ),
            "invalid bids depth",
        ),
    ]
    for bad, reason in invalid:
        extra, audit = extend(
            Archive({OLDER: [bad, event(SECOND, -HOUR_MS - 1, 2)]}),
            [event(FIRST, 40_000, 1), event(SECOND, 40_000, 2)],
        )
        assert extra["market"].to_pylist() == [SECOND]
        assert reason in audit["unresolved_reasons"][FIRST.hex()]
    validate_book({"asks": [], "bids": []})
