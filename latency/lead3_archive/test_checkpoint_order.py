import gzip
import json
from hashlib import sha256

import pytest

from latency.lead3_archive import report
from latency.lead3_archive.scoring import START, DAY


def seal(path, day, markets):
    tape = path / (day + ".decisions.jsonl.gz")
    lines = []
    for cid, td, count in markets:
        lines.append(
            json.dumps(
                {
                    "market": {
                        "condition_id": cid,
                        "slug": cid,
                        "asset": "BTC",
                        "cluster": "BTC " + day,
                        "end_ms": td + 60000,
                        "market_type": "above",
                    },
                    "grids": [{"rows": [[td, "not_by_price", count]]}],
                }
            )
        )
    tape.write_bytes(gzip.compress(("\n".join(lines) + "\n").encode(), mtime=0))
    return {
        "day": day,
        "decision_file": tape.name,
        "decision_sha256": sha256(tape.read_bytes()).hexdigest(),
    }


def test_global_receipt_order_overlapping_close_dates_and_partial_horizon(
    monkeypatch, tmp_path
):
    monkeypatch.setattr(report, "DATA", tmp_path)
    raw = tmp_path / "days"
    raw.mkdir()
    boundary = START + DAY
    first = seal(
        raw, "2026-08-18", [("a", boundary - 1000, 2), ("c", boundary - 5000, 1)]
    )
    second = seal(raw, "2026-08-19", [("b", boundary - 1000, 1)])

    def primary(horizon):
        return [
            (r["t_d"], r["condition_id"])
            for r in report.ordered_rows([first, second], 0, horizon)
        ]

    assert primary(boundary + 10000) == [
        (boundary - 5000, "c"),
        (boundary - 1000, "a"),
        (boundary - 1000, "b"),
        (boundary + 4000, "a"),
    ]
    assert primary(boundary) == [
        (boundary - 5000, "c"),
        (boundary - 1000, "a"),
        (boundary - 1000, "b"),
    ]
    first["decision_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="checksum"):
        primary(boundary)
