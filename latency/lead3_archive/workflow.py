"""Process complete Gamma days chronologically and checkpoint each day's derived decisions."""

from collections import defaultdict
from datetime import UTC, datetime, timedelta
import fcntl
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import time
from urllib.error import HTTPError

from latency.run import write_json
from .net import ARCHIVE_REVISION as REVISION, BASE
from latency.book_gate.preflight import DATASET
from .catalog import database, FIRST, LAST, status as catalog_status
from .net import DATA, Reader, protect
from .archive import Archive, HOUR, hour_label

ROOT = Path(__file__).resolve().parents[2]
PROTOCOL = "e214b0801823597dc03f7be4a12ab9d6756ae1bbf4cf67b17cc1f1ab082658a2"
FAIR = "1644485f71669e6557ac02ac84c0c2295f3c34e2fcbb9c49f8d3c34c8961dd1e"
STATS = "7cc7da999a2f0b667679ee6ab958cfa27e3c3357b3beaab089cd0a768f318ba9"
END = int(datetime(2026, 12, 1, tzinfo=UTC).timestamp() * 1000)
START = int(datetime(2026, 8, 18, tzinfo=UTC).timestamp() * 1000)


def identity():
    protocol = subprocess.check_output(
        ["git", "show", "4bab15b:studies/gaps/leads_archive_replay/protocol.md"],
        cwd=ROOT,
    )
    for data, expected in (
        (protocol, PROTOCOL),
        ((ROOT / "pmlab/fair.py").read_bytes(), FAIR),
        ((ROOT / "pmlab/stats.py").read_bytes(), STATS),
    ):
        if sha256(data).hexdigest() != expected:
            raise ValueError("registered source hash mismatch")
    files = [
        "latency/lead3_archive/" + f + ".py"
        for f in ("archive", "catalog", "market_replay", "workflow", "net")
    ]
    files += [
        "latency/forward_paper/engine.py",
        "latency/forward_paper/universe.py",
        "latency/book_gate/frames.py",
        "latency/book_gate/hours.py",
        "pmlab/fees.py",
    ]
    hashes = {f: sha256((ROOT / f).read_bytes()).hexdigest() for f in files}
    runtime = sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()
    return dict(
        protocol=PROTOCOL,
        archive_revision=REVISION,
        fair=FAIR,
        stats=STATS,
        runtime_sha256=runtime,
    )


def published_bounds(reader):
    edges = []
    for day in (FIRST, LAST):
        prefix = f"v3.1/{day}/"
        url = f"https://huggingface.co/api/datasets/{DATASET}/tree/{REVISION}/v3.1/{day}?limit=100"
        response = reader.fetch(url, 250000)
        items = json.loads(response)
        hours = sorted(
            int(item["path"][-2:])
            for item in items
            if item["type"] == "directory"
            and item["path"].startswith(prefix)
            and len(item["path"]) == len(prefix) + 2
            and item["path"][-2:].isdigit()
        )
        if not hours or len(set(hours)) != len(hours) or hours[-1] >= 24:
            raise ValueError("invalid boundary directory listing")
        edges.append(
            dict(day=str(day), hours=hours, listing_sha256=sha256(response).hexdigest())
        )
    return dict(
        start_ms=START + edges[0]["hours"][0] * HOUR,
        end_ms=END - (23 - edges[-1]["hours"][-1]) * HOUR,
        listings=edges,
    )


def eligible(rows, bounds):
    good = []
    excluded = []
    for m in rows:
        why = None
        close = m["close_ms"]
        opening = m["end_ms"] - HOUR
        if opening < bounds["start_ms"]:
            why = "before_first_published_hour"
        elif close is None or close > bounds["end_ms"]:
            why = (
                "after_last_published_hour"
                if close is not None and close <= END
                else "window_not_contained"
            )
        elif close <= opening:
            why = "closed_before_window"
        if why:
            excluded.append(dict(slug=m["slug"], reason=why))
        else:
            good.append(m)
    return good, excluded


def plan(markets, bounds):
    groups = defaultdict(list)
    for m in markets:
        start = m["end_ms"] - HOUR
        first = (start // HOUR) * HOUR - HOUR
        last = ((m["close_ms"] - 1) // HOUR) * HOUR
        for stamp in range(max(first, bounds["start_ms"]), last + 1, HOUR):
            groups[stamp].append(m)
    return groups


def read_day(day, db, archive, source, bounds):
    start = int(
        datetime.combine(day, datetime.min.time(), tzinfo=UTC).timestamp() * 1000
    )
    rows = [
        json.loads(x[0])
        for x in db.execute(
            "select body from markets where end_ms>=? and end_ms<? order by cid",
            (start, start + 86_400_000),
        )
    ]
    markets, excluded = eligible(rows, bounds)
    events = defaultdict(list)
    canonical = {}
    manifest = []
    errors = []
    groups = plan(markets, bounds)
    missing = defaultdict(list)
    for when, members in sorted(groups.items()):
        archive.update(
            archive_hour=hour_label(when),
            stage="manifest",
            bytes=archive.reader.bytes,
            requests=archive.reader.requests,
        )
        try:
            e, p, info = archive.hour(when, members)
        except HTTPError as exc:
            if exc.code in (403, 429):
                raise
            if exc.code not in (404, 410, 408, 500, 502, 503, 504):
                raise
            err = f"HTTP {exc.code}"
        except (OSError, ValueError, KeyError) as exc:
            err = f"{type(exc).__name__}: {exc}"
        else:
            manifest.append(info)
            for k, rows in e.items():
                events[k].extend(rows)
            for k, (primary, _) in p.items():
                if k in canonical and canonical[k] != primary:
                    raise ValueError("canonical token changed within market")
                canonical[k] = primary
            continue
        errors.append(dict(hour=hour_label(when), reason=err))
        for m in members:
            missing[m["condition_id"]].append(hour_label(when))
    from .market_replay import run_market, save_day

    outputs = []
    for m in markets:
        protect()
        cid = bytes.fromhex(m["condition_id"][2:])
        outputs.append(
            run_market(
                m,
                canonical.get(cid),
                events.pop(cid, []),
                missing.get(m["condition_id"], []),
            )
        )
    save_day(day, outputs, manifest, excluded, errors, source, bounds)


def run():
    # Import the scorer before taking the runtime fingerprint. A later checkout
    # change cannot silently switch the implementation halfway through the series.
    from . import market_replay

    assert callable(market_replay.run_market)
    db = database()
    DATA.mkdir(exist_ok=True, parents=True)
    (DATA / "days").mkdir(exist_ok=True)
    reader = Reader(mib_s=1.0)
    source = identity()

    def update(**kw):
        write_json(
            DATA / "status.json",
            dict(
                state="replaying",
                day=str(day),
                checked_ms=time.time_ns() // 1000000,
                **source,
                **kw,
            ),
        )

    reader.progress = lambda url: update(
        stage="download",
        file=url.rsplit("/", 1)[-1],
        bytes=reader.bytes,
        requests=reader.requests,
    )
    arc = Archive(reader, update)
    day = FIRST
    with (BASE / "replay.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            update(stage="checking_published_boundaries")
            bounds = published_bounds(reader)
            write_json(DATA / "archive-boundaries.json", bounds)
            while day <= LAST:
                protect()
                if not db.execute(
                    "select 1 from days where day=?", (str(day),)
                ).fetchone():
                    update(stage="waiting_for_gamma", **catalog_status(db))
                    time.sleep(10)
                    continue
                checkpoint = DATA / "days" / f"{day}.json"
                if checkpoint.is_file():
                    if json.loads(checkpoint.read_bytes()).get("source") != source:
                        raise ValueError(
                            f"checkpoint {day} has a different runtime or archive revision"
                        )
                    day += timedelta(days=1)
                    continue
                update(stage="reading")
                read_day(day, db, arc, source, bounds)
                # A seal is durable before scoring. A restart can rebuild a report
                # without changing the decisions or the protocol fingerprints.
                if day == FIRST or day == LAST or (day - FIRST).days % 7 == 0:
                    from .report import write_reports

                    write_reports()
                day += timedelta(days=1)
            from .report import write_reports

            write_reports()
            update(stage="complete")
        except Exception as exc:
            update(stage="halted", reason=f"{type(exc).__name__}: {exc}")
            raise


if __name__ == "__main__":
    run()
