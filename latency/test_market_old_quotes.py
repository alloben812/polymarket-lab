import json
from decimal import Decimal

from latency.market_old_quotes import report


def test_direct_and_complementary_old_price_volumes_are_separate(tmp_path):
    def token(side, field, price):
        return dict(
            market_id="1",
            label="bucket",
            outcome=side,
            baseline={field: {"price": price}},
            protocol_volume_10s={"coverage": "continuous"},
        )

    summary = dict(
        release_ms=2000,
        tokens={
            "y": token("Yes", "ask", "0.42"),
            "n": token("No", "bid", "0.58"),
        },
    )
    (tmp_path / "summary.json").write_text(json.dumps(summary))
    trades = [
        ("y", "BUY", "0.42", 1999, "12"),  # exchange timestamp before the release
        ("y", "SELL", "0.42", 2000, "20"),
        ("y", None, "0.42", 2001, "2"),
        ("n", "BUY", "0.58", 2001, "9"),
        ("n", "SELL", "0.58", 2002, "4"),
        ("y", "BUY", "0.420", 2003, "3"),
        (
            "y",
            "BUY",
            "0.41",
            2003,
            "6",
        ),  # inside the protocol band, at a different price
        ("n", "SELL", "0.58", 12000, "11"),  # end-exclusive volume window
    ]
    with (tmp_path / "market.jsonl").open("w") as f:
        for asset, side, price, stamp, size in trades:
            event = dict(
                event_type="last_trade_price",
                asset_id=asset,
                side=side,
                price=price,
                timestamp=str(stamp),
                size=size,
            )
            print(
                json.dumps(
                    dict(
                        record="market",
                        received_ms=max(stamp, 2000) + 15,
                        events=[event],
                    )
                ),
                file=f,
            )
    row = report(tmp_path)["markets"]["1"]
    assert row["Yes"]["first_confirmed"]["exchange_ms"] == "2003"
    assert row["Yes"]["unclassified_possible_10s"] == 1
    assert row["No"]["first_confirmed"]["exchange_ms"] == "2002"
    assert row["Yes"]["raw_shares_10s"] == Decimal(3)
    assert row["No"]["raw_shares_10s"] == Decimal(4)
    assert row["Yes"]["messages_10s"] == row["No"]["messages_10s"] == 1
