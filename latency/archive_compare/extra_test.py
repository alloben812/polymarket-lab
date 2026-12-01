from hashlib import sha256

import pytest

from .extra_comparison import from_receipt, serial, validate
from .metrics import compare, event


@pytest.mark.parametrize(
    "kind,payload",
    [
        ("book", {"bids": [{"price": ".20", "size": "13"}], "asks": []}),
        ("last_trade_price", {"side": "BUY", "price": ".26", "size": "3.70"}),
    ],
)
def test_portable_archive_receipt_keeps_depth_print_and_receive_time(kind, payload):
    before = event(kind, "123", 50, 75_000_000, payload)
    archived = from_receipt(serial(before))
    assert archived == before
    assert compare([before], [archived])["archive_minus_mac_ms"]["p50"] == 0


def test_wrong_token_or_kind_count_rejects_receipt():
    checksum = sha256(b"plan").hexdigest()
    p = dict(
        revision="rev",
        manifest_sha256="seal",
        samples=[
            dict(
                condition_id="0xabc",
                tokens=["123", "456"],
                venue_start_ms=50,
                venue_end_ms=60,
            )
        ],
    )
    row = dict(token="123", kind="last_trade_price", venue_ms=50)
    proof = dict(
        revision="rev",
        manifest_sha256="seal",
        market_index_verified=True,
        plan_sha256=checksum,
        records={"abc": [row]},
        selected_interval_rows_by_condition_and_kind={"abc": {"last_trade_price": 1}},
    )
    validate(proof, p, checksum)
    with pytest.raises(ValueError, match="event outside"):
        validate({**proof, "records": {"abc": [{**row, "token": "7"}]}}, p, checksum)
    with pytest.raises(ValueError, match="count differs"):
        validate({**proof, "records": {"abc": []}}, p, checksum)
