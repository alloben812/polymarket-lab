"""Pre-registered comparison of four UTC hours using the public V3.1 archive."""

import argparse
from collections import Counter
from datetime import UTC, datetime
import fcntl
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import time
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from latency.book_gate.preflight import DATASET
from latency.run import DATA, write_json
from latency.tape_sweep.fetch import exclusion_until, retry_after
from .metrics import archive_event, compare, mac_events
from latency.book_gate.frames import venue_ms

HERE = Path(__file__).resolve().parent
OUT = DATA / "archive_compare"
COHORT = HERE / "cohort.json"
DAY = "2026-11-30"
API = "https://huggingface.co/api/datasets/" + DATASET
HUB = "https://huggingface.co/datasets/" + DATASET + "/resolve/"
RATE = 384 * 1024


def hour_of(sample):
    return datetime.fromtimestamp(sample["venue_start_ms"] / 1000, UTC).strftime("%H")


def protect():
    while end := exclusion_until(time.time(), safety=60):
        time.sleep(min(15, end - time.time() + 1))


class Reader:
    """Small range reads with a bounded rate, advancing only after a validated reply."""

    def __init__(self):
        policy = OUT / "rate.json"
        prior = json.loads(policy.read_bytes()) if policy.is_file() else {}
        self.interval = prior.get("interval", 1.0)
        self.rate = prior.get("bytes_per_second", RATE)
        self.next_request = time.monotonic() + max(
            0, prior.get("wait_until", 0) - time.time()
        )
        self.bytes = 0

    def fetch(self, url, cap, byte_range=None):
        target = urlsplit(url)
        resource = target.netloc + target.path
        refusal = OUT / "refusals" / (sha256(resource.encode()).hexdigest() + ".json")
        if refusal.exists():
            raise PermissionError("archive resource permanently refused with HTTP 403")
        if cap > 160 * 1024**2:
            raise ValueError("single column range exceeds memory budget")
        headers = {"User-Agent": "research-probe/1.0", "Accept-Encoding": "identity"}
        if byte_range:
            lo, hi, size = byte_range
            headers["Range"] = f"bytes={lo}-{hi}"
        for attempt in range(3):
            protect()
            time.sleep(max(0, self.next_request - time.monotonic()))
            self.next_request = time.monotonic() + self.interval
            try:
                with urlopen(Request(url, headers=headers), timeout=25) as reply:
                    if byte_range and (
                        reply.status != 206
                        or reply.headers.get("Content-Range")
                        != f"bytes {lo}-{hi}/{size}"
                    ):
                        raise ValueError("server returned a different range")
                    b = bytearray()
                    while len(b) <= cap:
                        if exclusion_until(time.time(), safety=60):
                            raise InterruptedError(
                                "paused before macro window; retry later"
                            )
                        tick = time.monotonic()
                        part = reply.read(min(65536, cap + 1 - len(b)))
                        if not part:
                            break
                        b.extend(part)
                        self.bytes += len(part)
                        time.sleep(
                            max(0, len(part) / self.rate - (time.monotonic() - tick))
                        )
                    if len(b) > cap or byte_range and len(b) != hi - lo + 1:
                        raise ValueError("archive response length mismatch")
                    return bytes(b)
            except HTTPError as exc:
                if exc.code == 403:
                    refusal.parent.mkdir(exist_ok=True)
                    write_json(
                        refusal,
                        dict(
                            state="http_403_final",
                            resource=resource,
                            checked_utc=datetime.now(UTC).isoformat(),
                        ),
                    )
                    raise
                if exc.code != 429:
                    raise
                self.interval *= 2
                self.rate /= 2
                delay = max(90, self.interval, retry_after(exc.headers, time.time()))
                self.next_request = time.monotonic() + delay
                write_json(
                    OUT / "rate.json",
                    dict(
                        interval=self.interval,
                        bytes_per_second=self.rate,
                        wait_until=time.time() + delay,
                    ),
                )
                if attempt == 2:
                    raise
        raise AssertionError("retry exhausted")


def availability(reader, plan):
    refs = json.loads(reader.fetch(API + "/refs", 2_000_000))
    revision = next(x["targetCommit"] for x in refs["branches"] if x["name"] == "main")
    if not re.fullmatch("[a-f0-9]{40}", revision):
        raise ValueError("invalid archive revision")
    paths = json.loads(
        reader.fetch(f"{API}/tree/{revision}/v3.1/{DAY}?limit=100", 1_000_000)
    )
    hours = sorted(x["path"].split("/")[-1] for x in paths if x["type"] == "directory")
    needed = sorted({hour_of(s) for s in plan["samples"]})
    return dict(
        checked_utc=datetime.now(UTC).isoformat(timespec="seconds"),
        revision=revision,
        published_hours=hours,
        required_hours=needed,
        missing_hours=sorted(set(needed) - set(hours)),
    )


def local_rows(plan, s):
    if s["source"] == "sources":
        base = OUT / "local"
        folder = DATA / "sources" / plan["source_segment"]
        if not (folder / "done.json").is_file():
            raise ValueError("source tape is still open")
        files = [base / (plan["source_segment"] + "-book.jsonl.gz")]
        reduced = DATA / "sources" / "reduced" / (plan["source_segment"] + ".json")
        if reduced.exists():
            expected = json.loads(reduced.read_bytes())["files"]["book.jsonl.gz"]
            if sha256(files[0].read_bytes()).hexdigest() != expected:
                raise ValueError(
                    "preserved source segment differs from sealed source hash"
                )
    elif s["source"] == "nhl":
        files = sorted(
            (DATA / "nhl/games" / plan["nhl_game"] / "tape").glob("*.jsonl.gz")
        )
    else:
        runs = list((DATA / "c4-legacy/runs").glob("*/" + plan["btc_run"]))
        if (
            len(runs) != 1
            or json.loads((runs[0] / "status.json").read_bytes())["state"] != "complete"
        ):
            raise ValueError("BTC recording is missing or open")
        files = [
            p
            for p in sorted(runs[0].glob("*.jsonl.gz"))
            if s["venue_start_ms"] // 60_000 - 1
            <= int(p.name.split(".")[0])
            <= s["venue_end_ms"] // 60_000 + 1
        ]
    if not files:
        raise ValueError("no local files for comparison")
    result = []
    markers = Counter()
    envelopes = Counter()
    ids = [i.encode() for i in [*s["tokens"], s["condition_id"]]]
    wanted_gaps = (
        {"gap", "unsubscribed"}
        if s["source"] == "btc"
        else {"gap", "segment", "connect"}
    )
    for fn in files:
        protect()
        with gzip.open(fn, "rb") as f:
            for line in f:
                if not any(t in line for t in ids) and not any(
                    k in line[:45]
                    for k in (b'"gap"', b'"segment"', b'"connect"', b'"unsubscribed"')
                ):
                    continue
                d = json.loads(line)
                kind = d.get("kind") or d.get("t")
                ns = (
                    d.get("received_ns")
                    or d.get("recv_ns")
                    or (d.get("ms", 0) * 1_000_000)
                )
                if (
                    kind in wanted_gaps
                    and s["venue_start_ms"] <= ns // 1_000_000 < s["venue_end_ms"]
                ):
                    markers[kind] += 1
                if kind in ("ws", "frame", "market"):
                    msg = d.get("payload") if kind != "market" else d.get("e")
                    if msg:
                        for e in msg if isinstance(msg, list) else [msg]:
                            if (
                                (
                                    e.get("market") == s["condition_id"]
                                    or e.get("asset_id") in s["tokens"]
                                )
                                and e.get("timestamp")
                                and s["venue_start_ms"]
                                <= int(e["timestamp"])
                                < s["venue_end_ms"]
                            ):
                                envelopes[e["event_type"]] += 1
                        result.extend(mac_events(msg, ns, s))
    return result, dict(
        files=len(files),
        mac_protocol_messages_by_kind=dict(envelopes),
        local_capture_scope_markers_by_receive_time=dict(markers),
    )


def archive_rows(hour, samples, revision, reader):
    import pyarrow as pa
    import pyarrow.compute as pc
    from latency.book_gate.one_market import Remote, FIELDS, might

    base = f"{HUB}{revision}/v3.1/{DAY}/{hour}/"
    h = DAY + "T" + hour
    blob = reader.fetch(base + h + ".manifest.json", 4_000_000)
    digest = sha256(blob).hexdigest()
    manifest = json.loads(blob)
    if manifest["hour"] != h.replace("T", "/") or manifest["layout_check"] != "PASS":
        raise ValueError("incomplete hour manifest")
    listing = json.loads(
        reader.fetch(f"{API}/tree/{revision}/v3.1/{DAY}/{hour}?limit=1000", 4_000_000)
    )
    tree = {r["path"].split("/")[-1]: r for r in listing}
    ids = {bytes.fromhex(s["condition_id"][2:]): s for s in samples}
    result = {cid: [] for cid in ids}
    got = Counter()
    types = {cid: Counter() for cid in ids}
    index_name = h + ".x_market_index." + manifest["generation"][:8] + ".parquet"
    expected = {}
    selected = {}
    if index_name in tree:
        remote = Remote(reader, base + index_name, tree[index_name]["size"])
        if json.loads(remote.meta.metadata[b"manifest_sha256"]) != digest:
            raise ValueError("market index manifest mismatch")
        for group in range(remote.meta.num_row_groups):
            fields = ["market", "files", "rows"]
            t = remote.group(group, fields)
            for e in t.filter(
                pc.is_in(t["market"], value_set=pa.array(list(ids), type=pa.binary(32)))
            ).to_pylist():
                cid = e["market"]
                if cid in expected:
                    raise ValueError("duplicate market in hour index")
                expected[cid] = e["rows"]
                selected[cid] = set(e["files"])
    indexed = index_name in tree
    lean = {x["file"]: x for x in manifest["files"] if x["role"] == "lean"}
    if any(f not in lean for names in selected.values() for f in names):
        raise ValueError("market index refers to an unknown shard")
    for name, desc in lean.items():
        if indexed and not any(name in names for names in selected.values()):
            continue
        if (
            Path(name).name != name
            or tree[name]["size"] != desc["size"]
            or tree[name]["lfs"]["oid"] != desc["sha256"]
        ):
            raise ValueError("shard does not match the pinned manifest")
        file = Remote(reader, base + name, desc["size"])
        for i in range(file.meta.num_row_groups):
            protect()
            if not any(might(file.limits(i).get("market"), cid) for cid in ids):
                continue
            col = file.group(i, ["market"])["market"]
            mask = pc.is_in(col, value_set=pa.array(list(ids), type=pa.binary(32)))
            if not pc.any(mask).as_py():
                continue
            table = file.group(i, FIELDS).filter(mask)
            for data in table.to_pylist():
                cid = data["market"]
                got[cid] += 1
                if (
                    ids[cid]["venue_start_ms"]
                    <= venue_ms(data["timestamp"])
                    < ids[cid]["venue_end_ms"]
                ):
                    types[cid][data["event_type"]] += 1
                e = archive_event(data, ids[cid])
                if e:
                    result[cid].append(e)
    if indexed and any(got[cid] != expected.get(cid, 0) for cid in ids):
        raise ValueError("rows differ from pinned market index")
    return result, dict(
        revision=revision,
        manifest_sha256=digest,
        market_index_verified=indexed,
        full_hour_rows_by_condition={cid.hex(): got[cid] for cid in ids},
        selected_interval_rows_by_condition_and_kind={
            cid.hex(): dict(v) for cid, v in types.items()
        },
    )


def execute(mode):
    plan = json.loads(COHORT.read_bytes())
    if mode == "run":
        from latency.book_gate.part_b_net import Reader as SharedReader
        from latency.disk_policy import RECORDER_STOP
        from latency.disk_usage import allocated_bytes

        reader = SharedReader("c11-november")
        clock = 0.0
        status = {"pid": os.getpid(), "stage": "select_revision"}

        def progress(**details):
            nonlocal clock
            if time.monotonic() >= clock:
                if allocated_bytes(DATA) >= RECORDER_STOP:
                    raise RuntimeError("shared disk guard")
                clock = time.monotonic() + 300
            status.update(
                details, updated_utc=datetime.now(UTC).isoformat(timespec="seconds")
            )
            write_json(OUT / "compare-status.json", status)

        reader.progress = progress
        progress()
    else:
        reader = Reader()
    OUT.mkdir(parents=True, exist_ok=True)
    if mode == "local":
        inventory = []
        for s in plan["samples"]:
            rows, info = local_rows(plan, s)
            inventory.append(
                dict(
                    slug=s["slug"],
                    start=s["venue_start_ms"],
                    end=s["venue_end_ms"],
                    events=len(rows),
                    by_type=dict(Counter(e.kind for e in rows)),
                    **info,
                )
            )
        write_json(OUT / "local-sample.json", inventory)
        return inventory
    info = availability(reader, plan)
    write_json(OUT / "availability.json", info)
    if mode == "probe" or info["missing_hours"]:
        return info
    spec = sha256(COHORT.read_bytes()).hexdigest()
    lock = OUT / "pinned-revision.json"
    if not lock.exists():
        write_json(lock, dict(revision=info["revision"], cohort_sha256=spec))
    pinned = json.loads(lock.read_bytes())
    if pinned["cohort_sha256"] != spec:
        raise ValueError("cohort changed after archive selection")
    for h in info["required_hours"]:
        path = OUT / (DAY + "T" + h + ".json")
        if path.exists():
            old = json.loads(path.read_bytes())
            if old["cohort_sha256"] != spec or old["revision"] != pinned["revision"]:
                raise ValueError("hour belongs to a different cohort or revision")
            continue
        samples = [s for s in plan["samples"] if hour_of(s) == h]
        progress(stage="reading_archive", hour=h, revision=pinned["revision"])
        groups, proof = archive_rows(h, samples, pinned["revision"], reader)
        progress(stage="comparing_local", hour=h)
        output = []
        for s in samples:
            mac, notes = local_rows(plan, s)
            stats = compare(mac, groups[bytes.fromhex(s["condition_id"][2:])])
            output.append(dict(**s, **notes, **stats))
        write_json(path, dict(hour=h, cohort_sha256=spec, **proof, samples=output))
    progress(stage="complete", hours=info["required_hours"])
    return dict(
        state="computed", hours=info["required_hours"], revision=pinned["revision"]
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("probe", "run", "local"))
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "compare.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print(json.dumps(execute(args.mode), indent=2))


if __name__ == "__main__":
    main()
