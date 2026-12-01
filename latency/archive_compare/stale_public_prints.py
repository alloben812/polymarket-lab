"""Verify the sealed, empty C-11 public Data API response against local archive receipts."""

import gzip
from hashlib import sha256
import json
from pathlib import Path

from latency.run import DATA

START = 1787720400
HOUR = "2026-08-26T05"
CID = "0x721b63b667cf0290ca2fd6d29d3767783e4eeb76408887281931dd088c433f30"
RECEIPT = Path(__file__).with_name("stale-public-prints-20260826T0500.json")


def verify():
    receipt = json.loads(RECEIPT.read_bytes())
    evidence, public = receipt["local"], receipt["public"]
    body = public["json_response_utf8"].encode()
    result = json.loads(body)
    if (
        public["source"] != "https://data-api.polymarket.com/v2/trades"
        or public["query"]
        != dict(
            condition=CID, start=START, end=START + 299, taker_only="true", limit=10
        )
        or public["http_status"] != 200
        or public["requests"] != 1
        or len(body) != public["json_bytes"]
        or sha256(body).hexdigest() != public["json_response_sha256"]
        or result
        != {
            "data": [],
            "pagination": {
                "limit": 10,
                "offset": 0,
                "has_more": False,
                "next_cursor": None,
            },
        }
        or public["rows_returned"] != 0
        or public["rows"]
        or public["observed_tokens_by_index"]
    ):
        raise ValueError("the stored request or response disagrees with the receipt")
    root = DATA / "archive_compare/stale"
    mp = root / "manifests" / (HOUR + ".json")
    cp = root / "parts" / HOUR / (HOUR + ".crypto.parquet.coverage.gz")
    mb, cb = mp.read_bytes(), cp.read_bytes()
    manifest = json.loads(mb)
    coverage = json.loads(gzip.decompress(cb))
    first = manifest["targets"][0]
    m = first["market"]
    file = next(f for f in manifest["files"] if f["file"] == coverage["file"])
    if (
        sha256(mb).hexdigest() != evidence["local_manifest_sha256"]
        or sha256(cb).hexdigest() != evidence["local_part_sha256"]
        or m != evidence["market"]
        or m["cid"] != CID
        or not first["acceptance_known"]
        or m["slug"] != f"btc-updown-5m-{START}"
        or m["accept_ms"] > START * 1000
        or m["end_ms"] != (START + 300) * 1000
        or m["close_ms"] < m["end_ms"]
        or coverage["manifest_sha256"] != manifest["manifest_sha256"]
        or file["sha256"] != evidence["crypto_parquet_sha256"]
        or file["sha256"] != coverage["sha256"]
        or file["rows"] != evidence["crypto_rows_verified"]
        or file["rows"] != coverage["input"]
        or coverage["btc"][CID[2:]]
        != evidence["target_per_receive_minute_other_book_trade"]
    ):
        raise ValueError("local archive window differs from the fixed receipt")
    return dict(
        local_consistent=True,
        public_response_bytes=len(body),
        public_response_sha256=sha256(body).hexdigest(),
        public_rows=len(result["data"]),
        next_cursor=result["pagination"]["next_cursor"],
        has_more=result["pagination"]["has_more"],
        observed_tokens=[],
        crypto_quotes_and_trades=[r[1:] for r in coverage["btc"][CID[2:]]],
    )


if __name__ == "__main__":
    print(json.dumps(verify()))
