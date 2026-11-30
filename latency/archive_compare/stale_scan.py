"""C-11: count received rows and silent minutes for three registered archive dates."""

import argparse
import plistlib
import shutil
import subprocess
from datetime import UTC, datetime
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
from urllib.parse import urlencode
from urllib.error import HTTPError

from latency.book_gate.part_b_net import Reader
from latency.book_gate.preflight import DATASET, REVISION
from latency.run import DATA, write_json

OUT = DATA / "archive_compare/stale"
DAYS = ("2026-08-26", "2026-08-31", "2026-09-03")
API = f"https://huggingface.co/api/datasets/{DATASET}/tree/{REVISION}/v3.1"
WEB = f"https://huggingface.co/datasets/{DATASET}/resolve/{REVISION}/v3.1"
HOUR = 3_600_000


def utc():
    return datetime.now(UTC).isoformat(timespec="seconds")


def stamp(value):
    if not value:
        return None
    return int(datetime.fromisoformat(value).timestamp() * 1000)


def directory(hour):
    return hour[:10] + "/" + hour[11:]


def read(path):
    return json.loads(path.read_bytes())


def accepted(m, start):
    stop = start + 300000
    return (
        m["end_ms"] == stop
        and m["accept_ms"] is not None
        and m["accept_ms"] <= start
        and m["close_ms"] is not None
        and m["close_ms"] >= stop
    )


def expected(hour, reader):
    start = stamp(hour + ":00:00+00:00")
    wanted = {
        f"btc-updown-5m-{(start + 300000 * n) // 1000}": start + 300000 * n
        for n in range(12)
    }
    query = urlencode(
        [("closed", "true"), ("limit", 100)] + [("slug", s) for s in wanted]
    )
    rows = json.loads(
        reader.fetch("https://gamma-api.polymarket.com/markets?" + query, 2_000_000)
    )
    if not isinstance(rows, list):
        raise ValueError("invalid Gamma response")
    by_slug = {r["slug"] for r in rows}
    for missing in wanted.keys() - by_slug:
        try:
            obj = json.loads(
                reader.fetch(
                    "https://gamma-api.polymarket.com/markets/slug/" + missing,
                    2_000_000,
                )
            )
        except HTTPError as exc:
            if exc.code == 404:
                continue
            raise
        if obj["slug"] != missing:
            raise ValueError(
                "Gamma direct-slug response did not match requested identity"
            )
        rows.append(obj)
    result = {}
    for m in rows:
        slug = m["slug"]
        cid = m["conditionId"].lower()
        if (
            slug not in wanted
            or slug in result
            or len(bytes.fromhex(cid[2:])) != 32
            or not cid.startswith("0x")
        ):
            raise ValueError("unexpected Gamma condition")
        result[slug] = dict(
            cid=cid,
            slug=slug,
            start_ms=wanted[slug],
            end_ms=stamp(m.get("endDate")),
            accept_ms=stamp(m.get("acceptingOrdersTimestamp")),
            close_ms=stamp(m.get("closedTime")),
        )
    return [
        dict(
            slug=s,
            start_ms=t,
            market=result.get(s),
            acceptance_known=accepted(result[s], t) if s in result else False,
        )
        for s, t in wanted.items()
    ]


def manifest(hour, reader):
    folder = OUT / "manifests"
    folder.mkdir(exist_ok=True, parents=True)
    with (folder / (hour + ".lock")).open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return one_manifest(hour, reader)


def one_manifest(hour, reader):
    file = OUT / "manifests" / (hour + ".json")
    if file.is_file():
        return read(file)
    folder = directory(hour)
    root = WEB + "/" + folder + "/"
    raw = reader.fetch(root + hour + ".manifest.json", 4_000_000)
    doc = json.loads(raw)
    if doc.get("hour") != folder:
        raise ValueError("wrong archive hour")
    tree = json.loads(reader.fetch(f"{API}/{folder}?limit=1000", 2_000_000))
    if len(tree) >= 1000:
        raise ValueError("incomplete HF directory listing")
    objects = {x["path"].split("/")[-1]: x for x in tree}
    files = []
    for f in doc["files"]:
        if f["role"] != "lean":
            continue
        obj = objects.get(f["file"], {})
        if f["size"] != obj.get("size") or f["sha256"] != obj.get("lfs", {}).get("oid"):
            raise ValueError("object differs from pinned hour manifest")
        files.append(
            {
                k: f[k]
                for k in (
                    "file",
                    "category",
                    "sub_tag",
                    "size",
                    "rows",
                    "sha256",
                    "row_groups",
                )
            }
        )
    if not files or sum(f["rows"] for f in files) != doc["row_count"]:
        raise ValueError("incomplete archive manifest")
    targets = expected(hour, reader)
    obj = dict(
        hour=hour,
        revision=REVISION,
        generation=doc["generation"],
        manifest_sha256=sha256(raw).hexdigest(),
        files=files,
        rows=doc["row_count"],
        targets=targets,
        matching_index_name=hour
        + ".x_market_index."
        + doc["generation"][:8]
        + ".parquet"
        in objects,
    )
    file.parent.mkdir(exist_ok=True, parents=True)
    write_json(file, obj)
    return obj


def list_days(reader):
    for day in DAYS:
        dest = OUT / (day + ".hours.json")
        if dest.exists():
            archived = read(dest)
            if archived["revision"] != REVISION:
                raise ValueError("unexpected revision")
            continue
        listing = json.loads(reader.fetch(f"{API}/{day}?limit=100", 300_000))
        values = sorted(
            x["path"].split("/")[-1] for x in listing if x["type"] == "directory"
        )
        write_json(
            dest, dict(revision=REVISION, day=day, published=values, checked_utc=utc())
        )


def hours():
    return [
        day + f"T{h:02}"
        for h in range(24)
        for day in DAYS
        if f"{h:02}" in read(OUT / (day + ".hours.json"))["published"]
    ]


def metadata():
    reader = Reader("c11")
    OUT.mkdir(parents=True, exist_ok=True)
    list_days(reader)
    stamps = hours()
    with (OUT / "metadata.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for i, h in enumerate(stamps):
            write_json(
                OUT / "metadata-status.json",
                dict(
                    state="discovering",
                    checked=utc(),
                    hour=h,
                    done=i,
                    total=len(stamps),
                    pid=os.getpid(),
                ),
            )
            m = manifest(h, reader)
            if any(x["market"] is None for x in m["targets"]):
                # Upgrade an existing manifest generated before direct slug lookup.
                with (OUT / "manifests" / (h + ".lock")).open("a") as guard:
                    fcntl.flock(guard, fcntl.LOCK_EX)
                    repaired = expected(h, reader)
                    old = {x["slug"]: x for x in m["targets"] if x["market"]}
                    if any(old[x["slug"]] != x for x in repaired if x["slug"] in old):
                        raise ValueError("existing Gamma lifecycle evidence changed")
                    if any(x["market"] and x["slug"] not in old for x in repaired):
                        if (OUT / "parts" / h).exists() or (
                            OUT / "groups" / h
                        ).exists():
                            raise ValueError(
                                "target revision requires rechecking already reduced files"
                            )
                        m["targets"] = repaired
                        write_json(OUT / "manifests" / (h + ".json"), m)
        write_json(
            OUT / "metadata-status.json",
            dict(
                state="complete",
                checked=utc(),
                done=len(stamps),
                total=len(stamps),
                pid=None,
            ),
        )


def arm():
    root = Path(__file__).resolve().parents[2]
    OUT.mkdir(exist_ok=True, parents=True)
    label = "lab.polymarket.c11-archive-coverage"
    domain = "gui/" + str(os.getuid())
    if (
        subprocess.run(
            ["launchctl", "print", domain + "/" + label], capture_output=True
        ).returncode
        == 0
    ):
        return
    uv = shutil.which("uv")
    if not uv:
        raise RuntimeError("uv is required for the offline PyArrow environment")
    dest = OUT / "scan.plist"
    dest.write_bytes(
        plistlib.dumps(
            dict(
                Label=label,
                WorkingDirectory=str(root),
                ProgramArguments=[
                    uv,
                    "run",
                    "--offline",
                    "--isolated",
                    "--no-project",
                    "--python",
                    str(root / "latency/.venv/bin/python"),
                    "--with",
                    "pyarrow==20.0.0",
                    "python",
                    "-m",
                    "latency.archive_compare.stale_parts",
                ],
                RunAtLoad=True,
                KeepAlive={"SuccessfulExit": False},
                ThrottleInterval=60,
                StandardOutPath=str(OUT / "service.out"),
                StandardErrorPath=str(OUT / "service.err"),
            )
        )
    )
    subprocess.run(["launchctl", "bootstrap", domain, str(dest)], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command", nargs="?", choices=("metadata", "arm"), default="metadata"
    )
    if parser.parse_args().command == "arm":
        arm()
    else:
        metadata()
