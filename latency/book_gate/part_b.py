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


def best(db, hours):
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
            hours_expected=len(expected),
            hours_read=len(observed),
            hours_missing=missing,
            hours_pending=len(expected) - len(observed) - len(missing),
            unresolved_candidate_usd=str(unresolved),
            selection_complete=len(observed) == len(expected) and unresolved == 0,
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
            started_utc=stamp(),
            stage="starting",
        )

        def update(**kw):
            s.update(**kw, updated_utc=stamp())
            write_json(OUT / "status.json", s)

        reader = Reader("c6b")
        reader.progress = lambda **kw: update(**kw)

        def checkpoint():
            report = best(db, hours())
            write_json(OUT / "selection.json", dict(as_of=stamp(), families=report))
            return report

        update()
        try:
            for hour, active in hours():
                if db.execute("SELECT 1 FROM ranked WHERE hour=?", (hour,)).fetchone():
                    continue
                resources()
                update(hour=hour, stage="reading_manifest", file=None)
                try:
                    result = rank_hour(db, reader, hour, active, update)
                    state = "ok"
                except HTTPError as e:
                    if e.code != 404:
                        raise
                    state = "missing"
                    result = dict(
                        hour=hour, active=active, error="HTTP 404 on required resource"
                    )
                blob = json.dumps(result, sort_keys=True, separators=(",", ":"))
                with db:
                    db.execute(
                        "INSERT INTO ranked VALUES(?,?,?,?)",
                        (hour, state, dig(blob), blob),
                    )
                checkpoint()
            selected = checkpoint()
            from .part_b_replay import run_selected

            run_selected(db, reader, selected, OUT, update)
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
