"""A rotated hour can contain an old tail, a reconnect, delayed seeds, and incomplete files."""

from hashlib import sha256
import json

import zstandard

from .recorder import ROTATE_NS, S, pack_block, raw
from .storage_hour import HOUR, linked_rotations, measure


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

    def sealed(
        a,
        b,
        session,
        kind,
        why,
        *,
        fresh_delay=0,
        prior=None,
        last=None,
        rotate_next=None,
    ):
        first = a if prior is not None else a + 10
        header = dict(
            session=session,
            market_sha256=digest,
            checkpoints=[],
            market_count=1,
            last_confirmed_ns=prior,
        )
        if kind == "legacy":
            header.pop("market_count")
            header["markets"] = [{}]
        rec = [
            ["header", a, a, header],
            ["heartbeat", first, first, None],
            [
                "frame",
                a + 10 + fresh_delay,
                a + 10 + fresh_delay,
                [["s", 0, 0, [], []]],
            ],
            [
                "heartbeat",
                last if last is not None else b - 1,
                last if last is not None else b - 1,
                None,
            ],
            [
                "end",
                b,
                b,
                {
                    "reason": why,
                    "confirmed_ns": rotate_next if rotate_next is not None else b,
                },
            ],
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
    assert early["mapping_allocated_bytes_once"] == mapping.stat().st_blocks * 512
    assert early["legacy_tail_allocated_bytes"] == old.stat().st_blocks * 512
    assert early["sealed_new_allocated_bytes"] == new.stat().st_blocks * 512
    assert early["new_allocated_bytes_per_day_at_elapsed_hour_rate"] is None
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
            prior=begin + i * ROTATE_NS - 1,
            last=begin + (i + 1) * ROTATE_NS - 1,
            # The second file has the earlier trailer version, which confirmed
            # only its final packet. The next header proves socket continuity.
            rotate_next=begin + (i + 1) * ROTATE_NS - 1 if i == 1 else None,
        )
    assert not measure(tmp_path, begin, now=begin + HOUR - 1)[
        "all_12_boundaries_sealed"
    ]
    final = measure(tmp_path, begin, now=begin + HOUR)
    assert final["state"] == "all_12_intervals_sealed"
    assert len(final["rotation_links"]) == 11
    assert all(link["verified"] for link in final["rotation_links"].values())
    assert final["observed_new_format_seconds"] == (HOUR - 3 * S - 10) / S
    assert final["documented_gap_seconds"] == (2 * S + 10) / S
    allocated = sum(
        (tmp_path / "segments" / record["file"]).stat().st_blocks * 512
        for slot in final["slots"]
        for record in slot["sealed_files"]
        if record["format"] == "lossless_columns"
    )
    assert final["sealed_new_allocated_bytes"] == allocated
    assert (
        final["projected_14_days_segment_allocated_bytes_at_elapsed_hour_rate"]
        == allocated * 24 * 14
    )
    assert (
        final["new_bytes_per_day_at_elapsed_hour_rate"]
        == 24 * final["sealed_new_format_bytes"]
    )
    assert (
        final["observed_new_format_seconds"] < 3600
        and final["mapping_bytes_once"] == mapping.stat().st_size
    )


def test_unrelated_or_unproven_packet_does_not_bridge_a_rotation():
    left = dict(
        file="one",
        reason="rotate",
        session=1,
        start_ns=ROTATE_NS,
        market_sha256="m",
        last_wire_ns=2 * ROTATE_NS - S,
        confirmed_ns=2 * ROTATE_NS - S,
    )
    right = dict(
        left,
        file="two",
        start_ns=2 * ROTATE_NS + S,
        first_wire_ns=2 * ROTATE_NS + S,
        prior_receipt_ns=left["last_wire_ns"],
    )
    assert linked_rotations([left, right])["one"]["verified"]
    for change, reason in (
        ({"session": 2}, "different_socket"),
        ({"prior_receipt_ns": None}, "header_receipt_mismatch"),
        ({"market_sha256": "m2"}, "different_universe"),
    ):
        assert linked_rotations([left, dict(right, **change)])["one"]["issue"] == reason
