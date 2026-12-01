from hashlib import sha256
import pytest
from . import allocation_probe as probe


def test_compares_exact_bytes_and_only_removes_own_copy(tmp_path):
    inp = tmp_path / "sealed"
    out = tmp_path / "temporary"
    data = b"one immutable segment" * 512
    inp.write_bytes(data)
    first = inp.stat()
    result = probe.measure_copy(inp, out, sha256(data).hexdigest())
    assert (
        not out.exists()
        and inp.stat().st_ino == first.st_ino
        and inp.stat().st_mtime_ns == first.st_mtime_ns
    )
    assert (
        result["source_before_sha256"]
        == result["copy_sha256"]
        == result["source_after_sha256"]
    )
    assert (
        result["source_before"]["bytes"]
        == result["dense_after_fsync_and_reopen"]["bytes"]
        == len(data)
    )
    assert result["same_volume"] and result["distinct_inodes"]
    out.write_bytes(b"previous")
    with pytest.raises(FileExistsError):
        probe.measure_copy(inp, out, sha256(data).hexdigest())
    assert out.read_bytes() == b"previous"
    with pytest.raises(ValueError, match="digest"):
        probe.measure_copy(inp, out, "wrong")
    assert out.read_bytes() == b"previous"


def test_precedes_slot_or_protected_window_without_creating_anything(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(probe.time, "time_ns", lambda: 0)
    with pytest.raises(RuntimeError, match="12_closed"):
        probe.measure_hour(tmp_path)
    monkeypatch.setattr(probe, "exclusion_until", lambda *a, **kw: True)
    with pytest.raises(RuntimeError, match="protected_macro"):
        probe.guard(tmp_path, 1000)
    assert not list(tmp_path.iterdir())
