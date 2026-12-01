"""A rotated hour can contain an old tail, a reconnect, delayed seeds, and incomplete files."""

from hashlib import sha256
import json

import zstandard

from .recorder import ROTATE_NS, S, pack_block, raw
from .storage_hour import HOUR, measure


def test_seal_actual_new_bytes_and_hour_only_after_twelfth_boundary(tmp_path):
    begin = 12 * HOUR
    (tmp_path / "segments").mkdir()
    maps = tmp_path / "universes"
    maps.mkdir()
    universe = raw([{"tokens": ["1", "2"]}])
    digest = sha256(universe).hexdigest()
    z = zstandard.ZstdCompressor(write_checksum=True)
    mapping = maps / (digest + ".json.zst")
    mapping.write_bytes(z.compress(universe))

    def sealed(a, b, session, kind, why, *, fresh_delay=0):
        header = dict(
            session=session, market_sha256=digest, checkpoints=[], market_count=1
        )
        if kind == "legacy":
            header.pop("market_count")
            header["markets"] = [{}]
        rec = [
            ["header", a, a, header],
            ["heartbeat", a + 10, a + 10, None],
            [
                "frame",
                a + 10 + fresh_delay,
                a + 10 + fresh_delay,
                [["s", 0, 0, [], []]],
            ],
            ["end", b, b, {"reason": why, "confirmed_ns": b}],
        ]
        path = tmp_path / "segments" / f"{a:020d}.jsonl.zst"
        if kind == "legacy":
            data = z.compress(b"\n".join(raw(r) for r in rec) + b"\n")
        else:
            data = z.compress(raw(pack_block([rec[0]])) + b"\n") + z.compress(
                raw(pack_block(rec[1:])) + b"\n"
            )
        path.write_bytes(data)
        return path

    old = sealed(begin, begin + S, begin - S, "legacy", "operator_stop")
    new = sealed(
        begin + 3 * S, begin + ROTATE_NS, begin + 3 * S, "new", "rotate", fresh_delay=S
    )
    gaps = tmp_path / "gaps.jsonl"
    gaps.write_text(
        json.dumps(
            dict(
                kind="gap_end",
                since_ns=begin + S,
                end_ns=begin + 3 * S + 10,
                reason="process_restart",
            )
        )
        + "\n"
    )
    live = tmp_path / "segments" / f"{begin + ROTATE_NS:020d}.jsonl.zst.open"
    live.write_bytes(b"incomplete streamed zstd bytes")
    early = measure(tmp_path, begin, now=begin + ROTATE_NS)
    assert early["state"] == "in_progress" and early["closed_new_format_slots"] == 1
    assert early["new_bytes_per_day_at_elapsed_hour_rate"] is None
    assert early["legacy_tail_bytes"] == old.stat().st_size
    assert early["sealed_new_format_bytes"] == new.stat().st_size
    assert early["ignored_unsealed_files"] == [live.name]
    assert early["mapping_bytes_once"] == mapping.stat().st_size
    assert early["observed_new_format_seconds"] == (ROTATE_NS - 3 * S - 10) / S
    first = early["slots"][0]["sealed_files"][1]
    assert first["sha256"] == sha256(new.read_bytes()).hexdigest()
    assert (
        first["first_canonical_seed_ns"] == begin + 4 * S + 10
        and first["opening_seeded"] == 0
    )
    assert early["documented_gap_ends"][0]["end_ns"] == begin + 3 * S + 10
    assert measure(tmp_path, begin, now=begin + HOUR)["state"] == "elapsed_incomplete"
    live.unlink()
    for i in range(1, 12):
        sealed(
            begin + i * ROTATE_NS,
            begin + (i + 1) * ROTATE_NS,
            begin + 3 * S,
            "new",
            "rotate",
        )
    assert not measure(tmp_path, begin, now=begin + HOUR - 1)[
        "all_12_boundaries_sealed"
    ]
    final = measure(tmp_path, begin, now=begin + HOUR)
    assert final["state"] == "all_12_intervals_sealed"
    assert (
        final["new_bytes_per_day_at_elapsed_hour_rate"]
        == 24 * final["sealed_new_format_bytes"]
    )
    assert (
        final["observed_new_format_seconds"] < 3600
        and final["mapping_bytes_once"] == mapping.stat().st_size
    )
