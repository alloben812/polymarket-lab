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
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from threading import Thread

from latency.run import write_json
from .capture import ROOT
from .quoter_selection import read_snapshot, select_portfolio
from .quoter_store import database, get, pack, put, unpack
from .quoter_variants import (
    STRATEGIES,
    account_home,
    campaigns,
    qualifies,
    commit_intent,
)

HOME = ROOT / "quoter"
LABEL = "lab.polymarket.rewards-quoter"
MINUTE = 60_000


def now_ms():
    return time.time_ns() // 1_000_000


def stamp(ms):
    return datetime.fromtimestamp(ms / 1000, UTC).isoformat(timespec="seconds")


def read(path, default=None):
    return json.loads(path.read_bytes()) if path.exists() else default


def decision_input(root, tick, cutoff, *, families=False):
    boundary = tick * MINUTE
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
            snapshot = read_snapshot(
                path, prior, boundary, **({"families": True} if families else {})
            )
            source = prior
            reason = "sealed"
            break
    return snapshot, source, reason


def decision(db, tick, root, *, clock=now_ms, shared=None, strategy="A"):
    boundary = tick * MINUTE
    snapshot, source, reason = (
        shared
        if shared is not None
        else decision_input(root, tick, clock(), families=strategy == "B")
    )
    roster = get(db, "roster", None)
    if roster is None or roster["hour"] != tick // 60:
        choices = snapshot
        if strategy != "A":
            choices = {
                "markets": {
                    cid: m
                    for cid, m in snapshot["markets"].items()
                    if qualifies(m, strategy)
                }
            }
        chosen = select_portfolio(choices) if snapshot["list_complete"] else []
        roster = dict(
            hour=tick // 60, ranked_minute=tick, cids=[r["cid"] for r in chosen]
        )
        if strategy != "A":
            roster["selection_inputs"] = {
                r["cid"]: dict(
                    mid=r.get("mid"), family=r.get("family"), book_ms=r.get("book_ms")
                )
                for r in chosen
            }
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
            if strategy != "A":
                roster["selection_inputs"] = {}
    payload = dict(
        source_minute=source,
        source_finished_ms=snapshot.get("completed_ms"),
        ranked_minute=roster["ranked_minute"],
        roster=roster["cids"],
        rows=rows,
        evaluated_ms=prepared,
        list_complete=snapshot["list_complete"],
    )
    if strategy != "A":
        payload.update(strategy=strategy, selection_inputs=roster["selection_inputs"])
        if reason == "sealed":
            proof = commit_intent(db, tick, payload, clock)
            if proof:
                payload.update(proof)
            else:
                reason = "unconfirmed_before_boundary"
                payload["rows"] = []
                if roster["ranked_minute"] == tick:
                    roster.update(cids=[], selection_inputs={})
                    payload.update(roster=[], selection_inputs={})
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
    if "strategy" in plan:
        status["strategy"] = plan["strategy"]
        status["intent_persisted_ms"] = payload.get("intent_persisted_ms")
        status["intent_sha256"] = payload.get("intent_sha256")
    write_json(home / "status.json", status)


def planner(root, home, accounts):
    conns = {
        name: database(dest / "paper.sqlite") for name, (dest, _) in accounts.items()
    }
    try:
        while not (home / "STOP").exists():
            next_ticks = {}
            for name, db in conns.items():
                last = db.execute("SELECT max(minute) FROM decisions").fetchone()[0]
                next_ticks[name] = (
                    accounts[name][1]["start_minute"] if last is None else last + 1
                )
            tick = min(next_ticks.values())
            remaining = tick * MINUTE - now_ms()
            if remaining > 4000:
                time.sleep(min(2, (remaining - 4000) / 1000))
                continue
            due = [name for name, t in next_ticks.items() if t == tick]
            observation = decision_input(
                root, tick, now_ms(), families="B" in due and tick % 60 == 0
            )
            for name in due:
                db = conns[name]
                decision(db, tick, root, shared=observation, strategy=name)
                public_status(db, *accounts[name])
    finally:
        for db in conns.values():
            db.close()


def account_loop(root, home, accounts):
    from .quoter_account import advance_accounts, write_reports

    conns = {
        name: database(dest / "paper.sqlite") for name, (dest, _) in accounts.items()
    }
    try:
        while not (home / "STOP").exists():
            try:
                changed = advance_accounts(root, conns, accounts)
                for name, db in conns.items():
                    write_reports(
                        db, *accounts[name], universe_db=conns["A"], rewards_root=root
                    )
                if changed:
                    (home / "accounting-error.json").unlink(missing_ok=True)
                else:
                    time.sleep(2)
            except (OSError, ValueError, KeyError, sqlite3.Error) as exc:
                write_json(
                    home / "accounting-error.json",
                    dict(
                        at=stamp(now_ms()),
                        error=type(exc).__name__,
                        detail=str(exc)[:300],
                    ),
                )
                time.sleep(7)
    finally:
        for db in conns.values():
            db.close()


def run(root=ROOT, home=HOME):
    with (home / "run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        accounts = campaigns(home)
        for dest, plan in accounts.values():
            db = database(dest / "paper.sqlite")
            public_status(db, dest, plan)
            db.close()
        worker = Thread(target=account_loop, args=(root, home, accounts), daemon=True)
        worker.start()
        planner(root, home, accounts)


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


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("command", choices=["arm", "run", "status", "report", "verify"])
    period = cli.add_mutually_exclusive_group()
    period.add_argument("--hours", type=int, default=6)
    period.add_argument(
        "--day",
        type=int,
        help="one complete 24-hour day since this account started, numbered from 1",
    )
    cli.add_argument(
        "--original-report",
        action="store_true",
        help="reproduce the fields of the accepted first report",
    )
    cli.add_argument("--strategy", choices=["A", *STRATEGIES], default="A")
    args = cli.parse_args(argv)
    if args.day is not None and (args.command != "report" or args.day < 1):
        cli.error("--day requires report and a positive day number")
    if args.original_report and args.command != "report":
        cli.error("--original-report applies to report only")
    selected_home = account_home(HOME, args.strategy)
    if args.strategy != "A" and args.command in ("run", "arm"):
        cli.error("all strategies share one planner")
    if (
        args.command in ("verify", "report")
        and not (selected_home / "paper.sqlite").exists()
    ):
        cli.error("campaign has no ledger yet")
    if args.command == "arm":
        arm()
    elif args.command == "run":
        run()
    elif args.command == "status":
        print(
            json.dumps(
                read(selected_home / "status.json", {}), ensure_ascii=False, indent=2
            )
        )
    elif args.command == "verify":
        from .quoter_account import verify

        db = sqlite3.connect(
            (selected_home / "paper.sqlite").resolve().as_uri() + "?mode=ro", uri=True
        )
        db.execute("PRAGMA query_only=ON")
        with db:
            db.execute("BEGIN")
            print(json.dumps(verify(db)))
    else:
        from .quoter_account import campaign_day, report

        if args.hours < 1:
            cli.error("--hours must be positive")
        campaign_start = read(selected_home / "campaign.json")["start_minute"]
        if args.day is None:
            start, end = campaign_start, campaign_start + args.hours * 60
        else:
            start, end = campaign_day(campaign_start, args.day)
            if end * MINUTE > now_ms():
                cli.error(f"campaign day {args.day} ends at {stamp(end * MINUTE)}")
        rewards_root = None if args.original_report else ROOT
        db = sqlite3.connect(
            (selected_home / "paper.sqlite").resolve().as_uri() + "?mode=ro", uri=True
        )
        db.execute("PRAGMA query_only=ON")
        with db:
            db.execute("BEGIN")
            if args.day is not None:
                count = db.execute(
                    "SELECT count(*) FROM accounted WHERE minute>=? AND minute<?",
                    (start, end),
                ).fetchone()[0]
                if count != end - start:
                    cli.error(
                        f"campaign day {args.day} has {count}/{end - start} accounted minutes"
                    )
            if args.strategy == "A":
                doc = report(
                    db,
                    start,
                    end,
                    campaign_start=campaign_start,
                    rewards_root=rewards_root,
                )
            else:
                uri = (HOME / "paper.sqlite").resolve().as_uri() + "?mode=ro"
                with closing(sqlite3.connect(uri, uri=True)) as base:
                    base.execute("BEGIN")
                    doc = report(
                        db,
                        start,
                        end,
                        campaign_start=campaign_start,
                        variant=args.strategy,
                        universe_db=base,
                        rewards_root=rewards_root,
                    )
        print(json.dumps(doc, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
