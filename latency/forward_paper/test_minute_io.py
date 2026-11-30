import gzip
import os

import pytest

from latency.forward_paper.minute_io import (
    export_minute,
    minute_files,
    open_minute,
    read_minute,
)


@pytest.mark.parametrize("codec", ["gzip6", "zstd12"])
def test_append_read_and_export_every_frame(tmp_path, codec):
    raw = tmp_path / "raw"
    raw.mkdir()
    records = ['{"tick":"ња"}\n', '{"tick":2}\n']
    for row in records:
        with open_minute(raw, 100, 2, codec) as writer:
            writer.write(row)
    (path,) = minute_files(raw)
    expected = "".join(records).encode()
    for _ in range(2):
        with read_minute(path) as stream:
            assert list(stream) == expected.splitlines(keepends=True)
    for suffix in (".jsonl", ".jsonl.gz"):
        dest = tmp_path / ("export" + suffix)
        export_minute(path, dest, now_ms=103 * 60_000)
        actual = dest.read_bytes()
        assert (
            gzip.decompress(actual) if suffix.endswith(".gz") else actual
        ) == expected
        with pytest.raises(FileExistsError):
            export_minute(path, dest, now_ms=103 * 60_000)
    with pytest.raises(ValueError, match="sealed"):
        export_minute(path, tmp_path / "current.jsonl", now_ms=101 * 60_000)
    with pytest.raises(ValueError, match="another codec"):
        open_minute(raw, 100, 2, "gzip6" if codec == "zstd12" else "zstd12")


@pytest.mark.parametrize("codec", ["gzip6", "zstd12"])
@pytest.mark.parametrize("cut", [1, 4, 8])
def test_unfinished_last_frame_never_publishes_partial_export(tmp_path, codec, cut):
    raw = tmp_path / "raw"
    raw.mkdir()
    for marker in ("first", "second"):
        with open_minute(raw, 50, 1, codec) as f:
            f.write(marker + "\n")
    (path,) = minute_files(raw)
    path.write_bytes(path.read_bytes()[:-cut])
    with pytest.raises((EOFError, ValueError, OSError)), read_minute(path) as stream:
        stream.read()
    dest = tmp_path / "output.jsonl.gz"
    with pytest.raises((EOFError, ValueError, OSError)):
        export_minute(path, dest, now_ms=54 * 60_000)
    assert not dest.exists() and not list(tmp_path.glob(".minute-export-*"))


def test_zstd_multiple_input_blocks_and_corrupt_frame_checksum(tmp_path):
    import zstandard

    data = os.urandom(110_000)
    path = tmp_path / "3.1.jsonl.zst"
    c = zstandard.ZstdCompressor(level=12, write_checksum=True)
    frames = c.compress(data) + c.compress(data)
    path.write_bytes(frames)
    with read_minute(path) as stream:
        assert stream.read() == data * 2
    path.write_bytes(frames[:-1] + bytes([frames[-1] ^ 1]))
    with pytest.raises(ValueError, match="invalid zstd"), read_minute(path) as stream:
        stream.read()


def test_detect_duplicate_and_distinguish_legacy_filename(tmp_path):
    a = tmp_path / "100.jsonl.gz"
    b = tmp_path / "100.123.jsonl.zst"
    a.touch()
    b.touch()
    assert set(minute_files(tmp_path)) == {a, b}
    (tmp_path / "100.123.jsonl.gz").touch()
    with pytest.raises(ValueError, match="duplicate minute and session"):
        minute_files(tmp_path)
