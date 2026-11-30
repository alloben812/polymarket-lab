"""Select the eight highest-turnover archive hours in each in-season family, then replay them."""

import argparse
from datetime import datetime, UTC
from decimal import Decimal
from hashlib import sha256
import fcntl
import json
import os
from pathlib import Path
import plistlib
import shutil
import sqlite3
import subprocess
import time
from urllib.error import HTTPError

from latency.run import DATA, write_json
from latency.disk_policy import RECORDER_STOP
from .part_b_net import Reader, protect

OUT = DATA / "book_gate" / "part-b"
LABEL = "lab.polymarket.c6b-season"
ROOT = Path(__file__).resolve().parents[2]


def init(out):
    out.mkdir(exist_ok=True, parents=True)
    db = sqlite3.connect(out / "coverage.sqlite", timeout=20)
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE IF NOT EXISTS metadata(cid TEXT PRIMARY KEY,family TEXT NOT NULL,slug TEXT,event TEXT,rate REAL);
        CREATE TABLE IF NOT EXISTS ranked(hour TEXT PRIMARY KEY, status TEXT NOT NULL, digest TEXT NOT NULL, doc TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS replay(family TEXT,hour TEXT,digest TEXT NOT NULL,doc TEXT NOT NULL,PRIMARY KEY(family,hour));
    """)
    return db


def dig(doc):
    return sha256(doc.encode()).hexdigest()


def best(db, hours, *, exhaustive=False):
    rows = {}
    for r in db.execute("SELECT * FROM ranked ORDER BY hour"):
        if dig(r["doc"]) != r["digest"]:
            raise ValueError("ranked hour digest changed")
        rows[r["hour"]] = (r["status"], json.loads(r["doc"]))
    families = {}
    plan = list(hours)
    for family in ("lol", "mlb"):
        expected = [h for h, a in plan if family in a]
        observed = [
            (h, rows[h][1]) for h in expected if h in rows and rows[h][0] == "ok"
        ]
        missing = [h for h in expected if h in rows and rows[h][0] != "ok"]
        ranked = sorted(observed, key=lambda x: (-Decimal(x[1]["usd"][family]), x[0]))
        unresolved = sum(Decimal(r["usd"]["unknown"]) for h, r in observed)
        families[family] = dict(
            scope="all_archive_trades" if exhaustive else "archive_family_tags",
            hours_expected=len(expected),
            hours_read=len(observed),
            hours_missing=missing,
            hours_pending=len(expected) - len(observed) - len(missing),
            unresolved_candidate_usd=str(unresolved),
            selection_complete=exhaustive
            and len(observed) == len(expected)
            and unresolved == 0,
            top=[
                dict(
                    hour=h,
                    turnover_usd=r["usd"][family],
                    trades=r["trade_rows"][family],
                )
                for h, r in ranked[:8]
            ],
        )
    return families


def stamp():
    return datetime.now(UTC).isoformat(timespec="seconds")


def resources():
    protect()
    while (
        int(subprocess.check_output(["du", "-sk", str(DATA)], text=True).split()[0])
        * 1024
        >= RECORDER_STOP
        or int(subprocess.check_output(["du", "-sk", str(OUT)], text=True).split()[0])
        * 1024
        >= 20_000_000_000
        or shutil.disk_usage(DATA).free < 1_000_000_000
    ):
        time.sleep(30)
        protect()


def run():
    from .part_b_source import REVISION, PROTO, hours, rank_hour

    OUT.mkdir(exist_ok=True, parents=True)
    with (OUT / "worker.lock").open("a") as lock, init(OUT) as db:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        s = dict(
            revision=REVISION,
            protocol_commit=PROTO,
            pid=os.getpid(),
            worker_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
            rank_sha256=sha256(
                Path(__file__).with_name("part_b_source.py").read_bytes()
            ).hexdigest(),
            started_utc=stamp(),
            stage="starting",
        )

        def update(**kw):
            s.update(**kw, updated_utc=stamp())
            write_json(OUT / "status.json", s)

        reader = Reader("c6b")
        reader.progress = lambda **kw: update(**kw)

        def sweep(session, folder, exhaustive, *, first_hour_only=False):
            from .part_b_replay import run_selected

            scope = "all_archive_trades" if exhaustive else "archive_family_tags"

            def checkpoint():
                report = best(session, hours(), exhaustive=exhaustive)
                write_json(
                    folder / "selection.json",
                    dict(as_of=stamp(), scope=scope, families=report),
                )
                return report

            checkpoint()
            for hour, active in hours():
                if first_hour_only and hour != next(hours())[0]:
                    break
                if session.execute(
                    "SELECT 1 FROM ranked WHERE hour=?", (hour,)
                ).fetchone():
                    continue
                resources()
                update(scope=scope, hour=hour, stage="reading_manifest", file=None)
                try:
                    result = rank_hour(
                        session, reader, hour, active, update, all_categories=exhaustive
                    )
                    state = "ok"
                except HTTPError as e:
                    if e.code != 404:
                        raise
                    state = "missing"
                    result = dict(
                        hour=hour,
                        active=active,
                        error="HTTP 404 on required archive resource",
                    )
                blob = json.dumps(result, sort_keys=True, separators=(",", ":"))
                with session:
                    session.execute(
                        "INSERT INTO ranked VALUES(?,?,?,?)",
                        (hour, state, dig(blob), blob),
                    )
                checkpoint()
            if first_hour_only:
                return
            run_selected(
                session, reader, checkpoint(), folder, update, exhaustive=exhaustive
            )

        update()
        try:
            absolute = OUT / "all-trades"
            with init(absolute) as exhaustive:
                with exhaustive:
                    exhaustive.executemany(
                        "INSERT OR IGNORE INTO metadata VALUES (?,?,?,?,?)",
                        (
                            tuple(r)
                            for r in db.execute(
                                "SELECT * FROM metadata WHERE family!='unknown'"
                            )
                        ),
                    )
                # A full opening-hour check exercises the final all-category coverage gate
                # early, then remains a normal checkpoint of the exhaustive pass.
                sweep(exhaustive, absolute, True, first_hour_only=True)
                sweep(db, OUT, False)
                sweep(exhaustive, absolute, True)
            update(stage="finished", bytes=reader.bytes, requests=reader.requests)
        except (PermissionError, ValueError, KeyError, TypeError, HTTPError) as e:
            update(
                stage="needs_review",
                error=str(e)[:250]
                if isinstance(e, (ValueError, PermissionError))
                else type(e).__name__,
            )
            return


def arm():
    OUT.mkdir(exist_ok=True, parents=True)
    py = ROOT / "latency/.venv/bin/python"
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
    plist = dict(
        Label=LABEL,
        ProgramArguments=[str(py), "-m", "latency.book_gate.part_b", "run"],
        WorkingDirectory=str(ROOT),
        EnvironmentVariables={
            "PYTHONPATH": site,
            "OMP_NUM_THREADS": "1",
            "ARROW_NUM_THREADS": "1",
        },
        RunAtLoad=True,
        KeepAlive={"SuccessfulExit": False},
        Nice=15,
        LowPriorityIO=True,
        ThrottleInterval=60,
        Umask=0o077,
        StandardOutPath=str(OUT / "worker.log"),
        StandardErrorPath=str(OUT / "worker.err"),
    )
    path = Path.home() / "Library/LaunchAgents" / (LABEL + ".plist")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and plistlib.loads(path.read_bytes()).get(
        "WorkingDirectory"
    ) != str(ROOT):
        raise ValueError("existing agent belongs to another checkout")
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(plistlib.dumps(plist))
    tmp.chmod(0o600)
    tmp.replace(path)
    domain = f"gui/{os.getuid()}"
    if subprocess.run(
        ["launchctl", "print", domain + "/" + LABEL], capture_output=True
    ).returncode:
        subprocess.run(["launchctl", "bootstrap", domain, str(path)], check=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=["run", "arm", "status"])
    a = p.parse_args()
    if a.command == "arm":
        arm()
    elif a.command == "run":
        run()
    else:
        for name in ("status", "selection", "results"):
            path = OUT / (name + ".json")
            if path.exists():
                print(name, path.read_text())
