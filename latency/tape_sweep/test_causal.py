import gzip
import json
import sqlite3
from pathlib import Path
import sys

import pytest

from latency.tape_sweep import causal, fetch


def trade(t, price):
    return [t, 1, 0, price, 30, "private-example"]


def market():
    return dict(
        cid="m",
        slug="synthetic",
        fam="economics",
        event="g",
        part="early",
        rank=1,
        op=[0, 1],
    )


def rows(confirm):
    return [trade(t, 0.40) for t in (50, 175, 240, 270, 340, 380)] + [
        trade(400, 0.435),
        trade(confirm, 0.53),
        trade(confirm + 5, 0.53),
        trade(1050, 0.57),
    ]


def test_only_accepted_anchor_starts_cooldown_and_no_later_trade_can_admit_it(tmp_path):
    script = tmp_path / "snapshot.py"
    script.write_bytes(fetch.blob("s3_events.py"))
    argv = list(sys.argv)
    with causal.estimator(script) as s3:
        assert sys.argv == argv
        delayed = rows(406)
        observable = s3.market_events(market(), delayed, True)
        assert [e["t0"] for e in observable] == [406]
        assert observable[0]["sims"]["R1|5|50|1"][1] > 0
        # Adding a late print cannot retroactively admit t0=400; freezing its
        # cooldown would also suppress the valid t0=406 signal.
        assert not [
            e
            for e in s3.market_events(
                market(), [r for r in delayed if r[0] <= 405], True
            )
            if e["t0"] == 400
        ]
        inclusive = s3.market_events(market(), rows(405), True)
        assert [e["t0"] for e in inclusive] == [400]
        s3.JUMP_WIN = 10
        assert [e["t0"] for e in s3.market_events(market(), delayed, True)] == [400]


def test_tape_matches_frozen_order_across_equal_timestamp_pages_and_row_cap():
    with sqlite3.connect(":memory:") as db:
        db.execute("CREATE TABLE pages(cid TEXT,page INTEGER,data BLOB)")
        newest = [trade(11, 0.5), trade(10, 0.6), trade(10, 0.4), trade(8, 0.3)]
        for idx, rows in enumerate([newest[:2], newest[2:]]):
            db.execute(
                "INSERT INTO pages VALUES('m',?,?)",
                (idx, gzip.compress(json.dumps(rows).encode())),
            )
        assert causal.tape(db, "m", 4) == [newest[i] for i in (3, 2, 1, 0)]
        with pytest.raises(ValueError, match="retained"):
            causal.tape(db, "m", 5)


def test_published_json_checksum_is_in_markdown_if_available():
    # These assertions check the committed comparison independently of the raw local store.
    root = Path(__file__).parent
    raw = (root / "causal_r114.json").read_bytes()
    report = json.loads(raw)
    text = (root / "causal_r114.md").read_text()
    assert causal.hashlib.sha256(raw).hexdigest() in text
    assert len(report["families"]) == 82 and report["pre_registered"] is False
    assert sum(v["markets"] for v in report["families"].values()) == report["markets"]
    assert (
        sum(v["causal"]["events"] for v in report["families"].values())
        == report["causal_events"]
    )
    assert (
        sorted(f for f, v in report["families"].items() if v["causal"]["passes"])
        == report["causal_candidates"]
    )
