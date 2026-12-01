import hashlib
import sqlite3

import pytest

from . import settlement_history as h


def detail(ms, px, closed=False, rules="rule"):
    leg = dict(id="321", closed=closed, description=rules, outcomePrices=px)
    return dict(
        request="/events/123",
        bytes=512,
        received_ms=ms,
        response_sha256=hashlib.sha256(str(ms).encode()).hexdigest(),
        events=[dict(id="123", markets=[leg])],
    )


def test_changes_prices_revisions_and_idempotent_receipts(tmp_path):
    receipts = [
        detail(1, "[0.5,0.5]"),
        detail(2, "[0.7,0.3]"),
        detail(3, "[1,0]", True),
        detail(4, "[0,1]", True),
        detail(5, "[1,0]", True),
        detail(6, "[1,0]", True, "revised"),
    ]
    for p in reversed(receipts):
        h.record(tmp_path, p)
        h.record(tmp_path, p)
    seen = list(h.versions(tmp_path, "123"))
    assert [r["received_ms"] for r in seen] == [1, 3, 4, 5, 6]
    assert seen[1]["state_sha256"] == seen[3]["state_sha256"]
    assert [r["event"]["markets"][0].get("outcomePrices") for r in seen] == [
        None,
        "[1,0]",
        "[0,1]",
        "[1,0]",
        "[1,0]",
    ]
    assert seen[-1]["event"]["markets"][0]["description"] == "revised"
    with sqlite3.connect(tmp_path / h.DB) as db:
        assert db.execute("SELECT count(*) FROM observations").fetchone()[0] == 6
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]


def test_direct_identity_and_unchanged_existing_scope(tmp_path):
    p = detail(1, "[0.5,0.5]")
    h.record(tmp_path, dict(p, request="/public-search?q=123"))
    assert not (tmp_path / h.DB).exists()
    with pytest.raises(ValueError, match="identity"):
        h.record(tmp_path, dict(p, request="/events/456"))
    with pytest.raises(ValueError, match="digest"):
        h.record(tmp_path, dict(p, response_sha256="unknown"))
