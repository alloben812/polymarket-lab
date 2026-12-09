from contextlib import nullcontext
import hashlib
import json
import sys

import pytest
import zstandard

from .reports import market_data_gap_24h as gap


def add_receipt(root, source, tick):
    if source == "tape":
        path = root / "trades" / f"{tick}.json.zst"
        row = {
            "minute": tick,
            "complete": True,
            "sealed_at_ms": (tick + 1) * 60_000,
            "bracket_older_s": tick * 60 - 1,
            "bracket_latest_s": (tick + 1) * 60,
        }
        path.write_bytes(zstandard.ZstdCompressor().compress(json.dumps(row).encode()))
    else:
        row = {"minute": tick, "both_books": 1, "eligible": 1, "complete": True,
               "finished_ms": tick * 60_000 + 500}
        (root / "slots" / f"{tick}.json").write_text(json.dumps(row))
        (root / "minutes" / f"{tick}.jsonl.zst").write_bytes(
            zstandard.ZstdCompressor().compress(b"{}\n")
        )


@pytest.mark.parametrize("source", ["tape", "books"])
def test_second_window_checks_original_receipt_and_separate_gap_periods(tmp_path, monkeypatch, source):
    start = 40
    length = 2
    boundary = start + length
    end = boundary + length
    monkeypatch.setattr(gap, "DAY", length)
    monkeypatch.setattr(gap, "START", {"tape": start, "books": start})
    monkeypatch.setattr(gap, "__file__", str(tmp_path / "verifier.py"))
    for folder in ("trades", "minutes", "slots"):
        (tmp_path / folder).mkdir()
    add_receipt(tmp_path, source, start - 1)
    for tick in range(start, end):
        (tmp_path / "slots" / f"{tick}.json").write_text(
            json.dumps({"minute": tick, "reason": "disk_guard", "complete": False})
        )
    baseline = gap.physical_evidence(tmp_path, source, start, boundary)
    accepted = json.dumps({"physical": baseline}).encode()
    prior = tmp_path / f"20261204-gap-{source}-24h.json"
    prior.write_bytes(accepted)
    monkeypatch.setitem(gap.FIRST_DAY_SHA256, source, hashlib.sha256(accepted).hexdigest())

    def check():
        return gap.next_day_evidence(tmp_path, source, boundary, end)

    first_check = check()
    assert first_check["source_missing_through_window"]
    assert first_check["predecessor"] == baseline["predecessor"]
    assert first_check["verified_prefix"]["missing_source_minutes"] == length

    second = tmp_path / f"20261205-gap-{source}-second-24h.json"
    second.write_text(json.dumps({"physical": first_check}))
    monkeypatch.setitem(gap.SECOND_DAY_SHA256, source, gap.file_digest(second))

    def third_day():
        return gap.next_day_evidence(tmp_path, source, end, end + length)

    third = third_day()
    assert third["verified_prefix"]["missing_source_minutes"] == 2 * length
    assert third["verified_prefix"]["accepted_receipt_sha256"] == gap.file_digest(second)
    assert third["missing_book_reasons"] == {"no_receipt": length}

    third_file = tmp_path / f"20261206-gap-{source}-third-24h.json"
    third_file.write_text(json.dumps({"physical": third}))
    third_sha = gap.file_digest(third_file)
    monkeypatch.setitem(gap.THIRD_DAY_SHA256, source, third_sha)
    fourth_start = end + length

    def fourth_day():
        return gap.next_day_evidence(tmp_path, source, fourth_start, fourth_start + length)

    # The capture writes unobserved_slot markers for missed minutes after waking.
    (tmp_path / "slots" / f"{fourth_start}.json").write_text(
        json.dumps({"minute": fourth_start, "reason": "unobserved_slot", "complete": False})
    )
    fourth = fourth_day()
    assert fourth["predecessor"] == baseline["predecessor"]
    assert fourth["verified_prefix"] == {
        "start_utc": gap.utc(start),
        "end_exclusive_utc": gap.utc(fourth_start),
        "missing_source_minutes": 3 * length,
        "accepted_receipt_sha256": third_sha,
    }
    assert fourth["source_missing_through_window"]
    assert fourth["missing_book_reasons"] == {"unobserved_slot": 1, "no_receipt": 1}
    with third_file.open("a") as stream:
        stream.write(" ")
    with pytest.raises(ValueError, match="Third-day .* receipt changed"):
        fourth_day()
    third_file.write_text(json.dumps({"physical": third}))
    add_receipt(tmp_path, source, end)
    with pytest.raises(ValueError, match="first .* window no longer"):
        fourth_day()

    with second.open("a") as stream:
        stream.write(" ")
    with pytest.raises(ValueError, match="Second-day .* receipt changed"):
        third_day()
    second.write_text(json.dumps({"physical": first_check}))

    if source == "tape":
        original = tmp_path / "trades" / f"{start - 1}.json.zst"
    else:
        original = tmp_path / "minutes" / f"{start - 1}.jsonl.zst"
    contents = original.read_bytes()
    original.write_bytes(contents + zstandard.ZstdCompressor().compress(b"\n"))
    with pytest.raises(ValueError, match="last observed .* receipt before the gap changed"):
        check()
    original.write_bytes(contents)

    prior.write_bytes(accepted + b" ")
    with pytest.raises(ValueError, match="First-day .* receipt changed"):
        check()
    prior.write_bytes(accepted)

    add_receipt(tmp_path, source, boundary)
    assert not check()["source_missing_through_window"]
    with pytest.raises(ValueError, match="first .* window no longer"):
        third_day()
    add_receipt(tmp_path, source, boundary - 1)
    with pytest.raises(ValueError, match="first .* window no longer"):
        check()


@pytest.mark.parametrize("source", ["tape", "books"])
@pytest.mark.parametrize("day", [2, 4, 5, 6, 7])
def test_closed_window_reads_only_requested_day_ledger(monkeypatch, source, day):
    end = gap.START[source] + day * gap.DAY
    monkeypatch.setattr(gap.time, "time", lambda: end * 60 - 0.001)
    monkeypatch.setattr(sys, "argv", ["audit", source, "--day", str(day), "--ledger-end", gap.utc(end)])
    with pytest.raises(SystemExit) as exc:
        gap.main()
    assert exc.value.code == 2

    monkeypatch.setattr(gap.time, "time", lambda: end * 60)
    monkeypatch.setattr(gap, "transfer_lock", lambda root: nullcontext())
    monkeypatch.setattr(gap, "next_day_evidence", lambda *args: {})
    calls = []

    def accounts(name, start, stop, cutoff):
        calls.append((name, start, stop, cutoff))
        return {}

    monkeypatch.setattr(gap, "account_evidence", accounts)
    gap.main()
    assert calls == [(name, end - gap.DAY, end, end) for name in ("A", "B", "V")]
