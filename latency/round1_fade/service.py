"""One ordered, restartable historical run. All HTTP is public archival research."""

import argparse
from collections import Counter
from contextlib import closing
import csv
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import plistlib
import resource
import shutil
import subprocess
import sys
import time

from . import source
from .source import ROOT, HERE, Wire, Retry, Pause, permitted, manifest, write_json

LABEL = "lab.polymarket.round1-soccer-fade"
VERSION = 1


def utc():
    return (
        datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    )


def read(path, default=None):
    return json.loads(path.read_bytes()) if path.exists() else default


def normalize_prefix(root):
    """The initial public download was released at a complete range boundary."""
    for p in (root / "raw").glob("*.part"):
        proof = p.with_suffix(".prefix.json")
        if not proof.exists():
            with p.open("rb") as f:
                checksum = hashlib.file_digest(f, "sha256").hexdigest()
            write_json(
                proof,
                dict(
                    source_sha256=p.stem,
                    length=p.stat().st_size,
                    prefix_sha256=checksum,
                ),
            )


def sample_rows(markets, central_ids, scheduled, wanted, rows, *, in_sample):
    cohort = {
        cid: m for cid, m in markets.items() if bool(m.get("in_sample")) == in_sample
    }
    in_scope = cohort.keys() & (central_ids | scheduled | wanted.keys())
    excluded = {
        cid for cid in in_scope if cohort[cid].get("outcome_status") == "nonbinary"
    }
    unknown = {
        cid
        for cid in in_scope
        if cohort[cid].get("winner") is None and cid not in excluded
    }
    events = [
        r for r in rows if r["market_id"] in cohort and r["market_id"] not in excluded
    ]
    matches = {
        cohort[cid]["match_id"]: cohort[cid]["start_ms"]
        for cid in (scheduled & cohort.keys()) - excluded
    }
    matches.update({r["match_id"]: r["start_ms"] for r in events})
    return dict(
        markets=sorted((central_ids & cohort.keys()) - excluded),
        matches=[dict(match_id=k, start_ms=v) for k, v in sorted(matches.items())],
        events=events,
        missing_outcomes=sorted(excluded),
        unverified_outcomes=sorted(unknown),
    )


def prior_reads(h):
    overlap = set()
    if h in {"2026-10-01T00", "2026-10-01T01", "2026-10-01T19"}:
        overlap.add("season_turnover")
    f = HERE / "audit/prior-sports-reads.csv"
    if f.exists():
        with f.open() as fp:
            if any(r["candidate_utc"] == h for r in csv.DictReader(fp)):
                overlap.add("football_audit_neighbor")
    return sorted(overlap)


def collection(root, wire, h, pos):
    from . import extract, engine
    from .ranges import Cache
    from .extract import hour, milliseconds

    a = milliseconds(h)
    order = [hour(a - engine.HOUR), h, hour(a + engine.HOUR)]
    # Retrieve the registered center before supporting partitions. A support
    # hour never advances the registered order or counts as another sample.
    hs = [h, order[0], order[2]]
    proofs = {k: manifest(root, wire, k) for k in hs}
    cache = Cache(root, wire, h)
    work = root / "scratch"
    work.mkdir(exist_ok=True)
    with closing(extract.spool(work / (h + ".sqlite"))) as db:
        for k in hs:
            extract.discover(root, cache, db, k, proofs[k], a)
        central_ids = {
            r[0]
            for r in db.execute(
                "SELECT DISTINCT cid FROM tape WHERE rt>=? AND rt<?",
                (a, a + engine.HOUR),
            )
        }
        possible = extract.prospective(db, a)
        wire.update(
            stage="blind_catalog",
            archive_trade_markets=len(central_ids),
            archive_possible_markets=len(possible),
        )
        from .catalog import load, read_manifest

        initial, footprint = read_manifest(root / "catalog", include_in_sample=True)
        # The full catalogue includes zero-event matches in the interval and every
        # archived central market. Alternative catalogues are explicit diagnostics.
        scheduled = {
            cid
            for cid, m in initial.items()
            if m["start_ms"] < a + engine.HOUR and m["start_ms"] + 135 * 60000 >= a
        }
        ids = sorted(
            set(possible)
            | (
                scheduled | (central_ids & initial.keys())
                if footprint.get("catalog_complete")
                else set()
            )
        )
        markets, proof = load(
            root, wire, wire.update, condition_ids=ids, include_in_sample=True
        )
        catalog_sha = proof["catalog_sha256"]
        scored = {cid: m for cid, m in markets.items() if cid in central_ids}
        signal = {
            cid: extract.decisions(db, cid, m["tokens"], a)
            for cid, m in markets.items()
            if cid in possible
        }
        wanted = {cid: markets[cid] for cid, ts in signal.items() if ts}
        # If the registered universe later expands, do not rely on the old
        # depth selections. Normalized blind trades stay valid for any roster.
        signature = source.digest(json.dumps(sorted(wanted)).encode())
        db.execute("CREATE TABLE IF NOT EXISTS cohort(signature TEXT)")
        prev = db.execute("SELECT signature FROM cohort").fetchone()
        if not prev or prev[0] != signature:
            with db:
                db.execute("DELETE FROM rows")
                db.execute("DELETE FROM seeds")
                db.execute("DELETE FROM closures")
                db.execute("DELETE FROM groups WHERE mode!='blind_prints'")
                db.execute("DELETE FROM cohort")
                db.execute("INSERT INTO cohort VALUES(?)", (signature,))
        wire.update(
            stage="selecting_depth",
            signal_markets=len(wanted),
            matched_roster_markets=len(scored),
        )
        for k in order:
            extract.extract(root, cache, db, k, proofs[k], wanted, "depth", a)
        for k in order:
            extract.extract(root, cache, db, k, proofs[k], wanted, "resolution", a)
        for k in order[1:]:
            kh = milliseconds(k)
            need = {}
            for cid, m in wanted.items():
                query = [
                    q
                    for t, d in signal[cid]
                    for q in (t + (d + 1) * 1000, t + 600000)
                    if kh <= q < kh + engine.HOUR
                ]
                if not query:
                    continue
                early = min(query)
                seed_tokens, quote_tokens = set(), set()
                for kind, blob in db.execute(
                    "SELECT kind,raw FROM rows WHERE h=? AND cid=? AND rt<=? "
                    "AND kind IN ('book','best_bid_ask')",
                    (k, cid, early),
                ):
                    rec = extract.unpack(blob)
                    if rec["ts"] >= kh:
                        (seed_tokens if kind == "book" else quote_tokens).add(
                            rec["token"]
                        )
                if len(seed_tokens) != 1 or not seed_tokens.issubset(quote_tokens):
                    need[cid] = m
            extract.extract(root, cache, db, k, proofs[k], need, "opening", a)
        wire.update(stage="replaying", signal_markets=len(wanted))
        rows = []
        for cid, m in wanted.items():
            if m.get("outcome_status") == "nonbinary":
                continue
            extract.check_market_memory(db, cid)
            parts = []
            for k in order:
                p = extract.events(db, k, cid)
                p["rows"].extend(extract.tape_rows(db, cid, m["tokens"], k))
                parts.append(p)
            rows.extend(
                engine.assess(m, parts, a, collected_until=a + engine.HOUR + 800000)
            )
        oos = sample_rows(
            markets, central_ids, scheduled, wanted, rows, in_sample=False
        )
        ins = sample_rows(markets, central_ids, scheduled, wanted, rows, in_sample=True)
        previous_reads = prior_reads(h)
        return dict(
            hour=h,
            index=pos,
            status="ok" if proof["catalog_complete"] else "partial",
            reason=None
            if proof["catalog_complete"]
            else "catalog coverage not certified",
            catalog_sha256=catalog_sha,
            catalog_complete=bool(proof["catalog_complete"]),
            catalog_proof=proof,
            fresh_global=False if previous_reads else None,
            fresh_registered=True,
            prior_read_sources=previous_reads,
            market_scope="registered markets with trades received in the central hour",
            archive_markets_with_central_prints=len(central_ids),
            **oos,
            **{"in_sample_" + k: v for k, v in ins.items()},
            provenance=dict(
                archive=source.REVISION,
                manifests={k: v["manifest_sha256"] for k, v in proofs.items()},
                files={
                    k: [[f["file"], f["sha256"]] for f in v["files"]]
                    for k, v in proofs.items()
                },
                candidate_prefix_horizon=order,
                range_receipt=h + ".jsonl",
                verified_ranges=len(cache.trace),
                range_manifest_sha256=source.digest(
                    json.dumps(sorted(cache.trace)).encode()
                ),
                version=VERSION,
            ),
            closed_utc=utc(),
        )


def tally(root, order):
    counts = Counter()
    for i, h in enumerate(order):
        p = root / "hours" / (h + ".json")
        if not p.exists():
            break
        s = read(p)
        assert s["index"] == i and s["hour"] == h
        counts[s["status"]] += 1
    return counts


def report(root, final=False):
    from .report import checkpoint

    return checkpoint(root, final=final)


def run(root=ROOT):
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.umask(0o077)
    with (root / "worker.lock").open("a") as lk:
        try:
            fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        bins = root / "hours"
        bins.mkdir(exist_ok=True)
        order = source.hours()
        normalize_prefix(root)
        counts = tally(root, order)
        marked = sum(counts.values())
        current = {}

        def update(**kw):
            # ru_maxrss on macOS is bytes. The hard input and streaming limits
            # avoid creating large buffers; terminate work if measured use is high.
            if (
                kw.get("stage") != "memory_guard"
                and resource.getrusage(resource.RUSAGE_SELF).ru_maxrss > 2_400_000_000
            ):
                raise Pause("memory_guard")
            current.update(kw)
            current.update(
                pid=os.getpid(),
                updated_utc=utc(),
                positions_closed=sum(counts.values()),
                processed_hours=counts["ok"],
                partial_hours=counts["partial"],
                skipped_hours=counts["missing"],
            )
            write_json(root / "status.json", current)

        wire = Wire(root, update)
        for pos in range(marked, len(order)):
            h = order[pos]
            attempt = root / "attempts" / f"{h}.json"
            attempt.parent.mkdir(exist_ok=True)
            while True:
                try:
                    update(current_hour=h, stage="starting", file=None)
                    permitted(root)
                    prior_diag = read(root / "diagnostics" / (h + ".json"))
                    if prior_diag:
                        from .catalog import revision

                        available = revision(root)
                        if not available or (
                            available == prior_diag.get("input_revision")
                            and time.time() < prior_diag.get("next_catalog_check", 0)
                        ):
                            raise Pause("waiting_for_catalog")
                    source.disk(root)
                    result = collection(root, wire, h, pos)
                except Pause as exc:
                    update(stage=str(exc))
                    if str(exc) in ("local_stop", "memory_guard", "disk_guard"):
                        if counts["ok"] and str(exc) == "disk_guard":
                            report(root, final=True)
                        return
                    time.sleep(15)
                    continue
                except PermissionError as exc:
                    update(stage="refused", reason=str(exc))
                    return
                except Retry as exc:
                    n = read(attempt, {}).get("attempts", 0) + 1
                    write_json(attempt, dict(attempts=n, reason=str(exc), at=utc()))
                    if n < 3:
                        update(stage="retry_wait", reason=str(exc), attempts=n)
                        time.sleep(90)
                        continue
                    result = dict(
                        hour=h,
                        index=pos,
                        status="missing",
                        reason=str(exc),
                        attempts=n,
                        markets=[],
                        matches=[],
                        events=[],
                        catalog_complete=False,
                        fresh_global=None,
                        missing_outcomes=[],
                        closed_utc=utc(),
                    )
                except Exception as exc:
                    update(
                        stage="needs_review",
                        reason=f"{type(exc).__name__}: {str(exc)[:160]}".replace(
                            str(Path.home()), "~"
                        ),
                    )
                    return
                if result["status"] == "partial":
                    folder = root / "diagnostics"
                    folder.mkdir(exist_ok=True)
                    from .catalog import revision

                    result.update(
                        input_revision=revision(root),
                        next_catalog_check=time.time() + 86400,
                    )
                    write_json(folder / (h + ".json"), result)
                    update(
                        stage="waiting_for_catalog",
                        diagnostic_hour=h,
                        diagnostic_events=len(result["events"]),
                    )
                    time.sleep(15)
                    continue
                write_json(bins / (h + ".json"), result)
                counts[result["status"]] += 1
                total = sum(counts.values())
                update(
                    stage="sealed",
                    last_sealed=h,
                    requests=wire.requests,
                    network_bytes=wire.bytes,
                )
                if (
                    total == 1
                    or total % 100 == 0
                    or (result["status"] == "ok" and counts["ok"] == 1)
                ):
                    report(root)
                if result["status"] in ("ok", "missing"):
                    (root / "scratch" / (h + ".sqlite")).unlink(missing_ok=True)
                break
        report(root, True)
        update(stage="complete")


def arm():
    ROOT.mkdir(parents=True, exist_ok=True)
    py = HERE.parents[1] / "latency/.venv/bin/python"
    site = subprocess.check_output(
        [
            shutil.which("uv"),
            "run",
            "--offline",
            "--isolated",
            "--no-project",
            "--python",
            str(py),
            "--with",
            "pyarrow==20.0.0",
            "python",
            "-c",
            "import pathlib,pyarrow;print(pathlib.Path(pyarrow.__file__).resolve().parents[1])",
        ],
        text=True,
    ).strip()
    desc = dict(
        Label=LABEL,
        ProgramArguments=[str(py), "-m", "latency.round1_fade.service", "run"],
        WorkingDirectory=str(HERE.parents[1]),
        EnvironmentVariables=dict(
            PYTHONPATH=site,
            OMP_NUM_THREADS="1",
            ARROW_NUM_THREADS="1",
            OPENBLAS_NUM_THREADS="1",
        ),
        RunAtLoad=True,
        KeepAlive=dict(SuccessfulExit=False),
        Nice=18,
        LowPriorityIO=True,
        ThrottleInterval=60,
        Umask=0o077,
        StandardOutPath=str(ROOT / "worker.out"),
        StandardErrorPath=str(ROOT / "worker.err"),
    )
    payload = plistlib.dumps(desc)
    (ROOT / "launch.plist").write_bytes(payload)
    plist = Path.home() / "Library" / "LaunchAgents" / (LABEL + ".plist")
    plist.parent.mkdir(parents=True, exist_ok=True)
    tmp = plist.with_suffix(".tmp")
    tmp.write_bytes(payload)
    tmp.replace(plist)
    job = f"gui/{os.getuid()}/{LABEL}"
    loaded = (
        subprocess.run(["launchctl", "print", job], capture_output=True).returncode == 0
    )
    if not loaded:
        subprocess.run(
            ["launchctl", "bootstrap", f"gui/{os.getuid()}", str(plist)], check=True
        )
    else:
        subprocess.run(["launchctl", "kickstart", job], check=True)
    print(LABEL)


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("action", choices=("run", "arm", "status"))
    command = args.parse_args().action
    if command == "run":
        run()
    elif command == "arm":
        arm()
    else:
        print(json.dumps(read(ROOT / "status.json", {}), indent=2))
