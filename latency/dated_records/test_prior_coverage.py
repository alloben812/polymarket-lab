import json

import zstandard

from .prior_coverage import scan


def test_original_seal_without_sidecar_and_both_distinct_tokens(tmp_path):
    market = dict(
        condition_id="one", family="rain", tokens=["Y", "N"], side_binding_valid=True
    )
    (tmp_path / "minutes").mkdir()
    for minute, tokens in ((1, ["Y", "Y"]), (2, ["Y", "N"])):
        rows = [
            dict(type="books", books=[dict(market="one", asset_id=t) for t in tokens]),
            dict(type="end", minute=minute, finished_ms=minute * 60_000 + 100),
        ]
        packed = zstandard.ZstdCompressor().compress(
            "\n".join(json.dumps(row) for row in rows).encode()
        )
        (tmp_path / "minutes" / f"{minute}.jsonl.zst").write_bytes(packed)
    report = scan(tmp_path, [market], 1, 4)
    assert report["sealed_book_minutes"] == 2
    assert report["sealed_public_print_minutes"] == 0
    assert report["families"]["rain"]["paired_market_minutes"] == 1
    assert report["families"]["rain"]["markets_seen_with_both_books"] == 1
