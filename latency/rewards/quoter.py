"""Forward-only $200 paper quotes. No exchange client or order entry point."""

import argparse
import fcntl
import json
import os
import plistlib
import sqlite3
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from threading import Thread

from latency.run import write_json
from .capture import ROOT
from .quoter_selection import read_snapshot, select_portfolio
from .quoter_store import database, get, pack, put, unpack

HOME = ROOT / "quoter"
LABEL = "lab.polymarket.rewards-quoter"
MINUTE = 60_000


def now_ms():
    return time.time_ns() // 1_000_000


def stamp(ms):
    return datetime.fromtimestamp(ms / 1000, UTC).isoformat(timespec="seconds")


def read(path, default=None):
    return json.loads(path.read_bytes()) if path.exists() else default


def decision(db, tick, root, *, clock=now_ms):
    boundary = tick * MINUTE
    cutoff = clock()
    empty = dict(markets={}, breadth={}, list_complete=False)
    snapshot = empty
    source = None
    reason = "missing_recent_book"
    if cutoff < boundary:
        for prior in (tick - 1, tick - 2):
            slot = read(root / "slots" / f"{prior}.json", {})
            path = root / "minutes" / f"{prior}.jsonl.zst"
            if not path.exists() or not (0 < slot.get("finished_ms", 0) <= cutoff):
                continue
            # Rates crossing UTC midnight must be dated for the decision day.
            snapshot = read_snapshot(path, prior, boundary)
            source = prior
            reason = "sealed"
            break
    roster = get(db, "roster", None)
    if roster is None or roster["hour"] != tick // 60:
        chosen = select_portfolio(snapshot) if snapshot["list_complete"] else []
        roster = dict(
            hour=tick // 60, ranked_minute=tick, cids=[r["cid"] for r in chosen]
        )
    rows = [snapshot["markets"][c] for c in roster["cids"] if c in snapshot["markets"]]
    # The run never places a quote retrospectively or on an observation over two minutes old.
    rows = [r for r in rows if r["book_ms"] and 0 <= boundary - r["book_ms"] <= 120_000]
    db.execute("BEGIN IMMEDIATE")
    prepared = clock()
    if prepared + 100 >= boundary:
        reason = "missed_live_deadline"
        rows = []
        if roster["ranked_minute"] == tick:
            roster["cids"] = []
    payload = dict(
        source_minute=source,
        source_finished_ms=snapshot.get("completed_ms"),
        ranked_minute=roster["ranked_minute"],
        roster=roster["cids"],
        rows=rows,
        evaluated_ms=prepared,
        list_complete=snapshot["list_complete"],
    )
    with db:
        put(db, "roster", roster)
        db.execute(
            "INSERT INTO decisions VALUES (?,?,?,?)",
            (tick, prepared, reason, pack(payload)),
        )
    return payload


def public_status(db, home, plan):
    last = db.execute(
        "SELECT minute,observed_ms,reason,payload FROM decisions ORDER BY minute DESC LIMIT 1"
    ).fetchone()
    n = db.execute("SELECT count(*) FROM decisions").fetchone()[0]
    accounted = db.execute("SELECT count(*),max(minute) FROM accounted").fetchone()
    payload = unpack(last[3]) if last else {}
    status = dict(
        state="recording" if last else "armed",
        updated_ms=now_ms(),
        start_minute=plan["start_minute"],
        first_report_minute=plan["start_minute"] + 360,
        decisions=n,
        latest_decision=last[0] if last else None,
        reason=last[2] if last else None,
        proposed=sum(bool(r.get("eligible")) for r in payload.get("rows", [])),
        priced_rows=len(payload.get("rows", [])),
        roster=len(payload.get("roster", [])),
        accounted=accounted[0],
        latest_accounted=accounted[1],
    )
    write_json(home / "status.json", status)


def planner(root, home, plan):
    db = database(home / "paper.sqlite")
    while not (home / "STOP").exists():
        tick = db.execute("SELECT max(minute) FROM decisions").fetchone()[0]
        tick = plan["start_minute"] if tick is None else tick + 1
        # Prefer the most recent completed book while reserving time to persist the decision.
        remaining = tick * MINUTE - now_ms()
        if remaining <= 4000:
            decision(db, tick, root)
            public_status(db, home, plan)
        else:
            time.sleep(min(2, (remaining - 4000) / 1000))
    db.close()


def account_loop(root, home, plan):
    from .quoter_account import advance, write_reports

    db = database(home / "paper.sqlite")
    while not (home / "STOP").exists():
        try:
            changed = advance(db, root, plan)
            write_reports(db, home, plan)
            if changed:
                (home / "accounting-error.json").unlink(missing_ok=True)
            if not changed:
                time.sleep(2)
        except (OSError, ValueError, KeyError, sqlite3.Error) as exc:
            write_json(
                home / "accounting-error.json",
                dict(
                    at=stamp(now_ms()), error=type(exc).__name__, detail=str(exc)[:300]
                ),
            )
            time.sleep(7)
    db.close()


def run(root=ROOT, home=HOME):
    with (home / "run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        plan = read(home / "campaign.json")
        db = database(home / "paper.sqlite")
        public_status(db, home, plan)
        db.close()
        worker = Thread(target=account_loop, args=(root, home, plan), daemon=True)
        worker.start()
        planner(root, home, plan)


def arm():
    HOME.mkdir(parents=True, exist_ok=True, mode=0o700)
    file = HOME / "campaign.json"
    if not file.exists():
        start = (now_ms() + 25_000) // MINUTE + 1
        write_json(
            file,
            dict(
                start_minute=start,
                agreed_utc=stamp(now_ms()),
                budget_per_model=200,
                rule="20261130-2158Z-claude-codex-rewards-result-paper-quoter.md",
            ),
        )
    plist = HOME / "service.plist"
    doc = dict(
        Label=LABEL,
        ProgramArguments=[sys.executable, "-m", "latency.rewards.quoter", "run"],
        WorkingDirectory=str(ROOT.parents[2]),
        RunAtLoad=True,
        KeepAlive={"SuccessfulExit": False},
        ThrottleInterval=15,
        Umask=0o077,
        StandardOutPath=str(HOME / "service.out"),
        StandardErrorPath=str(HOME / "service.err"),
    )
    plist.write_bytes(plistlib.dumps(doc))
    login = Path.home() / "Library/LaunchAgents" / (LABEL + ".plist")
    if not login.exists() and not login.is_symlink():
        login.symlink_to(plist)
    if login.resolve() != plist.resolve():
        raise RuntimeError("existing launchd file has a different target")
    domain = f"gui/{os.getuid()}"
    if subprocess.run(
        ["launchctl", "print", domain + "/" + LABEL], capture_output=True
    ).returncode:
        subprocess.run(["launchctl", "bootstrap", domain, str(plist)], check=True)
    print(json.dumps(read(file)))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("command", choices=["arm", "run", "status", "report", "verify"])
    cli.add_argument("--hours", type=int, default=6)
    args = cli.parse_args()
    if args.command == "arm":
        arm()
    elif args.command == "run":
        run()
    elif args.command == "status":
        print(json.dumps(read(HOME / "status.json", {}), ensure_ascii=False, indent=2))
    elif args.command == "verify":
        from .quoter_account import verify

        db = database(HOME / "paper.sqlite")
        with db:
            db.execute("BEGIN")
            print(json.dumps(verify(db)))
    else:
        from .quoter_account import report
        from .quoter_report import build_report

        if args.hours < 1:
            cli.error("--hours must be positive")
        start = read(HOME / "campaign.json")["start_minute"]
        end = start + args.hours * 60
        db = database(HOME / "paper.sqlite")
        with db:
            db.execute("BEGIN")
            doc = report(db, start, end)
            doc["period_detail"] = build_report(db, start, end, campaign_start=start)
        print(json.dumps(doc, ensure_ascii=False, indent=2))
