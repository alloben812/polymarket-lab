import json
import sqlite3

import pytest
import zstandard

from .age_spread import (
    HOUR,
    age_bucket,
    archived_depths,
    breakdown,
    identity,
    markdown,
    prepare,
    spread_bucket,
)
from .quoter_engine import MINUTE
from .quoter_store import database, pack

TICK = 2_000
PLACED = TICK * MINUTE
SOURCE = TICK - 1
FIRST = PLACED - 15_000
LAST = FIRST + 5
FINISHED = PLACED - 200
DECISION = dict(
    source_minute=SOURCE, source_finished_ms=FINISHED, evaluated_ms=PLACED - 100
)
ROW = dict(
    cid="a",
    size=20,
    band_cents=5,
    tokens=["yes-a", "no-a"],
    book_first_ms=FIRST,
    book_ms=LAST,
    eligible=True,
)


@pytest.mark.parametrize(
    "hours,expected",
    [
        (-1, "unknown"),
        (0, "lt6h"),
        (5, "lt6h"),
        (6, "6h_to_24h"),
        (24, "1d_to_3d"),
        (72, "ge3d"),
    ],
)
def test_age_boundaries(hours, expected):
    assert age_bucket(PLACED, PLACED - hours * HOUR) == expected
    assert age_bucket(PLACED, None) == "unknown"


def archive(root, *, sealed_at=FINISHED):
    base = root / "minutes"
    base.mkdir()
    yes = dict(
        market="a",
        asset_id="yes-a",
        bids=[[".49", "1"], [".45", "20"]],
        asks=[[".51", "2"], [".55", "20"]],
    )
    no = dict(yes, asset_id="no-a")
    rows = [
        dict(type="books", received_ms=FIRST, books=[yes]),
        dict(type="books", received_ms=LAST, books=[no]),
        dict(type="end", minute=SOURCE, finished_ms=sealed_at),
    ]
    path = base / f"{SOURCE}.jsonl.zst"
    path.write_bytes(
        zstandard.ZstdCompressor().compress(
            b"".join(
                json.dumps(row, separators=(",", ":")).encode() + b"\n" for row in rows
            )
        )
    )
    return path


def test_exact_receipt_times_and_qualified_public_spread(tmp_path):
    path = archive(tmp_path)
    key = identity(DECISION, ROW, PLACED)
    assert list(archived_depths(path, SOURCE, [key]))[0][-1] == 100_000
    assert spread_bucket(100_000, 5) == "within_two_bands"
    assert spread_bucket(100_001, 5) == "over_two_bands"
    wrong_pair = identity(DECISION, dict(ROW, book_first_ms=FIRST - 1), PLACED)
    assert list(archived_depths(path, SOURCE, [wrong_pair]))[0][-1] is None
    assert identity(dict(DECISION, source_finished_ms=PLACED + 2), ROW, PLACED) is None
    with pytest.raises(ValueError, match="timestamps"):
        list(
            archived_depths(
                path,
                SOURCE,
                [
                    identity(
                        dict(DECISION, source_finished_ms=FINISHED - 1), ROW, PLACED
                    )
                ],
            )
        )


def test_account_report_and_incremental_cache(tmp_path):
    home = tmp_path / "quoter"
    home.mkdir()
    path = archive(tmp_path)
    db = database(home / "paper.sqlite")
    own = dict(DECISION, rows=[ROW, dict(ROW, cid="b", tokens=["yes-b", "no-b"])])
    db.execute(
        "INSERT INTO decisions VALUES(?,?,?,?)",
        (TICK, PLACED - 20, "sealed", pack(own)),
    )
    records = [
        dict(kind="quote", model="P", cid="a", ts_ms=PLACED),
        dict(kind="sample", model="P", cid="a", ts_ms=PLACED + 30_000, reward_usd=0.5),
        # Attribute by placement time even when the print is across the six-hour boundary.
        dict(
            kind="fill",
            model="P",
            cid="a",
            ts_ms=PLACED + 40_000,
            placed_ms=PLACED,
            size=12,
        ),
        dict(kind="quote", model="P", cid="b", ts_ms=PLACED),
        dict(kind="sample", model="P", cid="b", ts_ms=PLACED + 30_000, reward_usd=None),
    ]
    db.execute("INSERT INTO accounted VALUES(?,?,?)", (TICK, pack(records), pack({})))
    db.commit()
    created = {"a": PLACED - 6 * HOUR + 1}
    assert prepare(tmp_path)["added_market_snapshots"] == 2
    path.unlink()
    assert prepare(tmp_path)["missing_files"] == 0
    result = breakdown(db, TICK, TICK + 1, root=tmp_path, created_ms=created)
    model = result["models"]["P"]
    assert model["age"]["lt6h"]["fills"] == 1
    assert model["age"]["6h_to_24h"]["fills"] == 0
    assert model["spread"]["within_two_bands"]["filled_shares"] == 12
    assert model["spread"]["within_two_bands"]["gross_known_reward_usd"] == 0.5
    assert model["spread"]["unknown"]["unknown_reward_samples"] == 1
    assert model["age"]["unknown"]["quotes"] == 1
    assert (
        model["age_and_spread"]["lt6h"]["within_two_bands"]["unknown_reward_samples"]
        == 0
    )
    for dimension in ("age", "spread"):
        for metric in model["total"]:
            assert (
                sum(r[metric] for r in model[dimension].values())
                == model["total"][metric]
            )
    assert "Шире двух полос" in markdown(result)
    db.close()


def test_decision_width_available_offline_and_late_receipt_unknown(tmp_path):
    db = sqlite3.connect(":memory:")
    db.executescript(
        "CREATE TABLE decisions(minute,observed_ms,reason,payload);"
        "CREATE TABLE accounted(minute,records,audit);"
    )
    for tick in (TICK, TICK + 1):
        placed = tick * MINUTE
        stored = PLACED - 10 if tick == TICK else placed + 1
        row = dict(ROW, public_spread_micros=140_000, created_ms=PLACED - HOUR)
        db.execute(
            "INSERT INTO decisions VALUES(?,?,?,?)",
            (tick, stored, "sealed", pack(dict(DECISION, rows=[row]))),
        )
        db.execute(
            "INSERT INTO accounted VALUES(?,?,?)",
            (
                tick,
                pack([dict(kind="quote", model="O", cid="a", ts_ms=placed)]),
                pack({}),
            ),
        )
    result = breakdown(db, TICK, TICK + 2, root=tmp_path, created_ms={})
    model = result["models"]["O"]
    assert model["spread"]["over_two_bands"]["quotes"] == 1
    assert model["spread"]["unknown"]["quotes"] == 1
    assert model["age"]["lt6h"]["quotes"] == 1
    assert model["age"]["unknown"]["quotes"] == 1
    db.close()


def test_zero_for_cancelled_side_stays_known_and_missing_reward_stays_unknown(tmp_path):
    db = sqlite3.connect(":memory:")
    db.executescript(
        "CREATE TABLE decisions(minute,observed_ms,reason,payload);"
        "CREATE TABLE accounted(minute,records,audit);"
    )
    for offset, (status, usd) in enumerate((("no_live_order", 0.0), ("unknown", None))):
        tick = TICK + offset
        sample = dict(
            kind="sample",
            cid="a",
            model="O",
            ts_ms=tick * MINUTE + 30_000,
            reward_usd=usd,
            status=status,
        )
        db.execute(
            "INSERT INTO accounted VALUES(?,?,?)", (tick, pack([sample]), pack({}))
        )
    result = breakdown(
        db, TICK, TICK + 2, root=tmp_path, created_ms={"a": PLACED + 2 * MINUTE}
    )
    unknown_age = result["models"]["O"]["age"]["unknown"]
    assert (
        unknown_age["known_reward_samples"]
        == unknown_age["unknown_reward_samples"]
        == 1
    )
    assert unknown_age["gross_known_reward_usd"] == 0
    db.close()
