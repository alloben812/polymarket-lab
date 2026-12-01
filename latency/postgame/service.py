"""Install the three Mac jobs or process sealed postgame recordings locally."""

import argparse
import fcntl
import json
import os
from pathlib import Path
import plistlib
import signal
import subprocess
import sys
import threading
import time

from latency.run import DATA, write_json

ROOT = DATA / "postgame"
REPO = Path(__file__).resolve().parents[2]
SECOND = 1_000_000_000
WEEK = 7 * 86400 * SECOND
WIRE = {"book", "price_change", "best_bid_ask", "last_trade_price",
        "tick_size_change", "market_resolved", "heartbeat"}
JOBS = {
    "catalog": (["-m", "latency.postgame.catalog"], 300),
    "capture": (["-m", "latency.postgame.capture"], None),
    "paper": (["-m", "latency.postgame.service", "follow"], None),
}


def configuration(job, root, python):
    args, interval = JOBS[job]
    config = dict(
        Label="lab.polymarket.postgame-" + job,
        ProgramArguments=[python, *args],
        WorkingDirectory=str(REPO),
        RunAtLoad=True,
        ProcessType="Background",
        Nice=10,
        Umask=0o077,
        StandardOutPath=str(root / (job + ".out")),
        StandardErrorPath=str(root / (job + ".err")),
    )
    if interval:
        config["StartInterval"] = interval
    else:
        config.update(KeepAlive=True, ThrottleInterval=20)
    return config


def install(job):
    ROOT.mkdir(parents=True, exist_ok=True, mode=0o700)
    config = configuration(job, ROOT, sys.executable)
    label = config["Label"]
    dest = ROOT / (label + ".plist")
    domain = f"gui/{os.getuid()}"
    loaded = not subprocess.run(
        ["launchctl", "print", domain + "/" + label], capture_output=True
    ).returncode
    content = plistlib.dumps(config)
    link = Path.home() / "Library" / "LaunchAgents" / dest.name
    link.parent.mkdir(parents=True, exist_ok=True)
    if (link.exists() or link.is_symlink()) and link.resolve() != dest.resolve():
        raise RuntimeError(f"{link.name} belongs to another service")
    if loaded and (not dest.exists() or content != dest.read_bytes()):
        raise RuntimeError(f"loaded job {label} has a different configuration")
    if not loaded:
        tmp = dest.with_suffix(".tmp")
        tmp.write_bytes(content)
        tmp.replace(dest)
    if not link.is_symlink():
        link.symlink_to(dest)
    if not loaded:
        subprocess.run(["launchctl", "bootstrap", domain, str(dest)], check=True)
    return label


def empty_coverage():
    return dict(first_book_ns=None, last_book_ns=None, last_wire_ns=None,
                last_gap_ns=None, confirmed_ns=0, gaps=0, books=0, prints=0, segments=0)


def meter(events, coverage):
    # The time between two real frames is credited only on the same connection.
    # Per-market signal validation still needs both books and its own liveness test.
    previous = coverage.get("last_wire_ns")
    for event in events:
        kind, when = event["kind"], event["recv_ns"]
        if kind in {"gap", "connected"} and not event.get("condition_id"):
            if kind == "gap" and event.get("reason") != "startup":
                coverage["gaps"] += 1
                coverage["last_gap_ns"] = event.get("since_ns") or when
            previous = coverage["last_wire_ns"] = None
        if kind in WIRE:
            if kind == "book":
                coverage["first_book_ns"] = coverage["first_book_ns"] or when
                coverage["last_book_ns"] = when
                coverage["books"] += 1
            if kind == "last_trade_price":
                coverage["prints"] += 1
            if previous is not None and coverage["first_book_ns"] and 0 <= when - previous <= 15 * SECOND:
                coverage["confirmed_ns"] += max(0, when - max(previous, coverage["first_book_ns"]))
            previous = coverage["last_wire_ns"] = when
        yield event


def apply_sealed(root, engine):
    from latency.postgame.capture import read_segment

    # This second small checkpoint is written AFTER the engine's atomic commit.
    # On interruption the same sealed file is verified and accounted for on restart.
    db = engine.db
    db.execute("CREATE TABLE IF NOT EXISTS capture_meter(name TEXT PRIMARY KEY,state TEXT NOT NULL)")
    latest = db.execute("SELECT name,state FROM capture_meter ORDER BY name DESC LIMIT 1").fetchone()
    after, coverage = (latest[0], json.loads(latest[1])) if latest else ("", empty_coverage())
    for file in sorted((root / "segments").glob("*.jsonl.zst")):
        if file.name <= after:
            continue
        engine.process_segment(file.name, meter(read_segment(file), coverage))
        coverage["segments"] += 1
        with db:
            db.execute("INSERT INTO capture_meter VALUES (?,?)", (file.name, json.dumps(coverage)))
        after = file.name
    summary = engine.summary()
    summary.update(coverage=coverage, last_segment=after or None,
                   updated_ns=time.time_ns(), state="following")
    first = coverage["first_book_ns"]
    summary["first_week_utc_ns"] = first + WEEK if first else None
    write_json(root / "retain.json", dict(condition_ids=engine.watched()))
    write_json(root / "paper-status.json", summary)
    return summary


def consume(root, once=False):
    from latency.postgame.engine import Engine

    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (root / "consumer.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        stop = threading.Event()
        for sig in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, lambda *_: stop.set())
        with Engine(root / "paper.sqlite") as engine:
            while not stop.is_set():
                try:
                    summary = apply_sealed(root, engine)
                except Exception as exc:
                    write_json(root / "paper-health.json", dict(
                        state="error", updated_ns=time.time_ns(), error=f"{type(exc).__name__}: {exc}"))
                    raise
                write_json(root / "paper-health.json", dict(
                    state="following", updated_ns=summary["updated_ns"],
                    last_segment=summary["last_segment"]))
                if once:
                    return summary
                stop.wait(15)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("arm", "follow", "apply", "status"))
    parser.add_argument("--job", choices=JOBS)
    args = parser.parse_args()
    if args.command == "arm":
        for job in ([args.job] if args.job else JOBS):
            print(install(job))
    elif args.command in ("apply", "follow"):
        consume(ROOT, once=args.command == "apply")
    else:
        for file in ("capture-status.json", "paper-health.json", "paper-status.json"):
            path = ROOT / file
            print(file, path.read_text() if path.exists() else "pending")


if __name__ == "__main__":
    main()
