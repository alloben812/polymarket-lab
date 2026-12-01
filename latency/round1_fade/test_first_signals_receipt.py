import gzip
import json

import pytest

from .audit import first_signals_receipt as receipt


def test_checked_atomic_correction_retains_original_and_refuses_unexpected_inputs(
    tmp_path, monkeypatch
):
    hours = tmp_path / "hours"
    hours.mkdir()
    old = dict.fromkeys(receipt.SIGNAL, 0)
    old.update(market_id="a", reason="missing_book")
    original = dict(
        hour=receipt.HOUR,
        provenance={"version": 1},
        catalog_sha256="cat",
        events=[old],
        in_sample_events=[],
    )
    body = json.dumps(original).encode()
    monkeypatch.setattr(receipt, "ORIGINAL", receipt.sha(body))
    live = hours / (receipt.HOUR + ".json")
    live.write_bytes(body)
    for ix in range(11):
        (hours / f"empty-{ix}.json").write_text('{"events":[],"in_sample_events":[]}')
    cue = dict(
        hour=receipt.HOUR,
        original_seal_sha256=receipt.sha(body),
        provenance=original["provenance"],
        catalog_sha256="cat",
        audited_markets=[
            {
                "decisions": [{"sample": "OOS"}],
                "corrected_orders": [dict(old, reason="eligible")],
            }
        ],
    )
    path = tmp_path / "audit.gz"

    def store():
        raw = json.dumps(cue).encode()
        path.write_bytes(gzip.compress(raw))
        return receipt.sha(raw)

    expected = store()
    with pytest.raises(ValueError, match="SHA256"):
        receipt.verify(tmp_path, path, "wrong")
    with pytest.raises(ValueError, match="stopped"):
        receipt.verify(tmp_path, path, expected, True)
    (tmp_path / "STOP").touch()
    before = {p: p.read_bytes() for p in hours.glob("*.json")}
    check = receipt.verify(tmp_path, path, expected)
    assert not check["installed"] and live.read_bytes() == body
    check = receipt.verify(tmp_path, path, expected, True)
    assert (
        check["other_unchanged"] == 11
        and check["installed"]
        and check["revised_sha256"] == receipt.sha(live.read_bytes())
    )
    assert all(p.read_bytes() == b for p, b in before.items() if p != live)
    assert (
        tmp_path / "diagnostics" / "first-signals-v1" / live.name
    ).read_bytes() == body
    assert receipt.verify(tmp_path, path, expected, True) == check
    cue["audited_markets"][0]["corrected_orders"][0]["side"] = 1
    with pytest.raises(ValueError, match="frozen signal"):
        receipt.verify(tmp_path, path, store(), True)
