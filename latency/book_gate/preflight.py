"""Inspect the five registered hours using public metadata only. Writes no raw files."""

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
import json
import re
import struct
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

DATASET = "chitoyuuri/polymarket-l2-v3-1-archive"
REVISION = "2409b990b55e0ec107c0720a2d6ab54efac08c09"
ROOT = f"https://huggingface.co/datasets/{DATASET}/resolve/{REVISION}/v3.1"
HOURS = (
    "2026-11-20T01",
    "2026-11-22T01",
    "2026-11-26T02",
    "2026-11-27T20",
    "2026-11-27T22",
)


class Reader:
    def __init__(self):
        self.interval = 1.0
        self.next_request = 0.0

    def fetch(self, url, limit, byte_range=None):
        headers = {"User-Agent": "polymarket-lab research metadata/1"}
        if byte_range:
            start, end, size = byte_range
            headers["Range"] = f"bytes={start}-{end}"
        for attempt in range(3):
            time.sleep(max(0.0, self.next_request - time.monotonic()))
            self.next_request = time.monotonic() + self.interval
            try:
                with urlopen(Request(url, headers=headers), timeout=20) as response:
                    if byte_range and (
                        response.status != 206
                        or response.headers.get("Content-Range")
                        != f"bytes {start}-{end}/{size}"
                    ):
                        raise ValueError("server did not honor the exact range")
                    data = response.read(limit + 1)
                    if len(data) > limit or byte_range and len(data) != end - start + 1:
                        raise ValueError("unexpected response size")
                    return data
            except HTTPError as exc:
                if exc.code != 429 or attempt == 2:
                    raise
                self.interval *= 2
                wait = exc.headers.get("Retry-After", "")
                if wait.isdecimal():
                    delay = int(wait)
                elif wait:
                    delay = (
                        parsedate_to_datetime(wait) - datetime.now(timezone.utc)
                    ).total_seconds()
                else:
                    delay = 60
                self.next_request = time.monotonic() + max(60, self.interval, delay)


def inspect_hour(hour, reader):
    directory = f"{ROOT}/{hour[:10]}/{hour[11:]}"
    data = reader.fetch(f"{directory}/{hour}.manifest.json", 4_000_000)
    manifest = json.loads(data)
    if manifest.get("hour") != hour.replace("T", "/"):
        raise ValueError(f"wrong manifest for {hour}")

    sports = [
        f["file"]
        for f in manifest["files"]
        if f["role"] == "lean" and f["category"] == "sports"
    ]
    paired = {name.removesuffix(".parquet") + ".provenance.parquet" for name in sports}
    files = [
        f
        for f in manifest["files"]
        if (f["file"] in sports or f["file"] in paired or f["role"] == "opening_state")
    ]
    if (
        not sports
        or paired != {f["file"] for f in files if f["role"] == "provenance"}
        or sum(f["role"] == "opening_state" for f in files) != 1
    ):
        raise ValueError("incomplete file list")
    for f in files:
        if not re.fullmatch(r"[\w.-]+\.parquet", f["file"]) or not re.fullmatch(
            r"[a-f0-9]{64}", f["sha256"]
        ):
            raise ValueError("invalid file descriptor")
    return {
        "hour": hour,
        "generation": manifest["generation"],
        "manifest_bytes": len(data),
        "manifest_sha256": sha256(data).hexdigest(),
        "layout": manifest["layout_version"],
        "files": [
            {k: f[k] for k in ("file", "role", "size", "row_groups", "sha256")}
            for f in files
        ],
    }


def probe_footer(hour, reader):
    file = next(f for f in hour["files"] if f["role"] == "lean")
    h, size = hour["hour"], file["size"]
    url = f"{ROOT}/{h[:10]}/{h[11:]}/{file['file']}"
    trailer = reader.fetch(url, 8, (size - 8, size - 1, size))
    length, magic = struct.unpack("<I4s", trailer)
    if magic != b"PAR1" or not 0 < length < size - 8:
        raise ValueError("bad Parquet footer")
    metadata = (
        reader.fetch(url, length, (size - 8 - length, size - 9, size))
        if length <= 400_000
        else None
    )
    if metadata is None:
        raise ValueError("footer exceeds metadata probe limit")
    return {
        "file": file["file"],
        "http": 206,
        "footer_bytes": length,
        "footer_sha256": sha256(metadata).hexdigest(),
        "trailer_bytes": len(trailer),
        "magic": magic.decode(),
    }


def main():
    reader = Reader()
    hours = [inspect_hour(hour, reader) for hour in HOURS]
    print(
        json.dumps(
            dict(
                dataset=DATASET,
                revision=REVISION,
                hours=hours,
                probe=probe_footer(hours[0], reader),
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
