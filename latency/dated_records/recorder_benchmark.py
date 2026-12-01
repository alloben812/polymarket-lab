"""Read a sealed older tape, compare exact records at its original zstd block boundaries."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

import zstandard

from .recorder import pack_block, raw, unpack_block
from .recorder_budget import Projection


def measure(path):
    compressor = zstandard.ZstdCompressor(level=6, write_checksum=True)
    high = zstandard.ZstdCompressor(level=12, write_checksum=True)
    projection = None
    last_kind = None
    decoder = zstandard.ZstdDecompressor().decompressobj()
    encoded = bytearray()
    before, after = sha256(), sha256()
    measurements = dict(
        blocks=0,
        records=0,
        old_bytes=path.stat().st_size,
        new_bytes=0,
        full_level12_bytes=0,
        annual_cap_bytes=0,
        annual_cap_level12_bytes=0,
        new_bytes_with_inline_universe=0,
        one_time_universe_bytes=0,
    )
    first = last = None
    with path.open("rb") as file:
        while chunk := file.read(128_000):
            while chunk:
                encoded.extend(decoder.decompress(chunk))
                if not decoder.eof:
                    break
                rows = [json.loads(line) for line in encoded.splitlines()]
                if not rows or not isinstance(rows[0], list):
                    raise ValueError("benchmark requires original row-format recording")
                before.update(encoded)
                packed = raw(pack_block(rows)) + b"\n"
                measurements["new_bytes_with_inline_universe"] += len(
                    compressor.compress(packed)
                )
                header = next((r for r in rows if r[0] == "header"), None)
                markets = None
                if header and "markets" in header[3]:
                    markets = header[3].pop("markets")
                    header[3]["market_count"] = len(markets)
                    projection = Projection(markets)
                    mapping = zstandard.ZstdCompressor(
                        level=9, write_checksum=True
                    ).compress(raw(markets))
                    if sha256(raw(markets)).hexdigest() != header[3]["market_sha256"]:
                        raise ValueError("universe digest mismatch")
                    measurements["one_time_universe_bytes"] = len(mapping)
                lossless = raw(pack_block(rows)) + b"\n"
                block = compressor.compress(lossless)
                higher = high.compress(lossless)
                if zstandard.ZstdDecompressor().decompress(higher) != lossless:
                    raise ValueError("high-level roundtrip mismatch")
                measurements["full_level12_bytes"] += len(higher)
                projected = projection.rows(rows)
                limited = raw(pack_block(projected)) + b"\n"
                limited_block = compressor.compress(limited)
                if (
                    list(
                        unpack_block(
                            json.loads(
                                zstandard.ZstdDecompressor().decompress(limited_block)
                            )
                        )
                    )
                    != projected
                ):
                    raise ValueError("projected stream did not roundtrip")
                measurements["annual_cap_bytes"] += len(limited_block)
                measurements["annual_cap_level12_bytes"] += len(high.compress(limited))
                measurements["new_bytes"] += len(block)
                unpacked = list(
                    unpack_block(
                        json.loads(zstandard.ZstdDecompressor().decompress(block))
                    )
                )
                if markets is not None:
                    # Restore the original header field *position* for a byte-exact comparison.
                    head = next(r for r in unpacked if r[0] == "header")
                    old = json.loads(encoded.splitlines()[rows.index(header)])[3]
                    reconstructed = {
                        k: (
                            json.loads(zstandard.ZstdDecompressor().decompress(mapping))
                            if k == "markets"
                            else head[3][k]
                        )
                        for k in old
                    }
                    head[3] = reconstructed
                restored = b"".join(raw(r) + b"\n" for r in unpacked)
                if restored != encoded:
                    raise ValueError("a decoded byte differs")
                after.update(restored)
                for r in unpacked:
                    last_kind = r[0]
                    if r[0] in ("frame", "heartbeat"):
                        first = r[1] if first is None else first
                        last = r[1]
                measurements["blocks"] += 1
                measurements["records"] += len(rows)
                encoded.clear()
                chunk = decoder.unused_data
                decoder = zstandard.ZstdDecompressor().decompressobj()
    if encoded or first is None or last <= first or last_kind != "end":
        raise ValueError("no complete interval")
    seconds = (last - first) / 1e9
    return dict(
        **measurements,
        annual_cap_verification=dict(projection.count),
        projected_bytes_per_day={
            k: round(measurements[k] * 86400 / seconds)
            for k in (
                "old_bytes",
                "new_bytes",
                "full_level12_bytes",
                "annual_cap_bytes",
                "annual_cap_level12_bytes",
            )
        },
        first_received_ns=first,
        last_received_ns=last,
        span_seconds=seconds,
        old_uncompressed_sha256=before.hexdigest(),
        restored_uncompressed_sha256=after.hexdigest(),
        new_bytes_per_day_at_sample_rate=round(
            measurements["new_bytes"] * 86400 / seconds
        ),
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("legacy_segment", type=Path)
    print(json.dumps(measure(cli.parse_args().legacy_segment), indent=2))
