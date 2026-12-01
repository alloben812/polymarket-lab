"""Apply the C-10 lead-three paper-ticket closure to the shared 5.3 ledger."""

import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import time

from .rules import CLOSED_TICKET_LEADS


LEDGER = Path(__file__).resolve().parents[1] / "data/forward-paper/decisions.sqlite"
LEAD = 3
TRIGGER = "paper_close_lead3_after_c10"
# Engine.offer prepends formal-<day0>/ to a formal decision's ordinary ID.
LEAD3 = "({id} GLOB '3/*' OR ({id} GLOB 'formal-*/*' AND substr({id},instr({id},'/')+1,2)='3/'))"
INSTALL = (
    f"CREATE TRIGGER {TRIGGER} BEFORE INSERT ON paper_seen "
    f"WHEN {LEAD3.format(id='NEW.id')} BEGIN SELECT RAISE(IGNORE); END"
)


def active(db):
    record = db.execute(
        "SELECT sql FROM sqlite_master WHERE type='trigger' AND name=?", (TRIGGER,)
    ).fetchone()
    if record is not None and record[0] != INSTALL:
        raise ValueError("unexpected lead-three closure trigger")
    return record is not None


def seen(db):
    return db.execute(
        "SELECT count(*) FROM paper_seen WHERE " + LEAD3.format(id="id")
    ).fetchone()[0]


def apply(db):
    """Serialize with Engine.offer; pending tickets and the existing outbox remain live."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        if not active(db):
            db.execute("""CREATE TABLE IF NOT EXISTS paper_lead3_closure
                        (lead INTEGER PRIMARY KEY CHECK(lead=3), closed_ms INTEGER NOT NULL,
                         seen_at_closure INTEGER NOT NULL)""")
            db.execute(
                "INSERT INTO paper_lead3_closure VALUES(3,?,?)",
                (time.time_ns() // 1_000_000, seen(db)),
            )
            db.execute(INSTALL)


def status(db):
    with db:
        db.execute("BEGIN")
        if not active(db):
            return {"lead": 3, "active": False}
        at, before = db.execute(
            "SELECT closed_ms,seen_at_closure FROM paper_lead3_closure WHERE lead=3"
        ).fetchone()
        return dict(
            lead=LEAD,
            active=True,
            closed_ms=at,
            seen_at_closure=before,
            seen_now=seen(db),
            pending_tickets_now=db.execute(
                "SELECT count(*) FROM paper_pending WHERE " + LEAD3.format(id="key")
            ).fetchone()[0],
        )


def heartbeat_leads(heartbeat, ledger):
    # The worker publishes a shortened heartbeat while queued for disk or a release.
    fallback = CLOSED_TICKET_LEADS if heartbeat.get("state") in {"protected", "disk"} else ()
    return effective_leads(heartbeat.get("closed_ticket_leads", fallback), ledger)


def effective_leads(reported, ledger):
    """Combine the worker heartbeat and the hot closure without waiting on a writer."""
    leads = set(reported)
    if LEAD not in leads and ledger.is_file():
        try:
            with closing(
                sqlite3.connect(
                    ledger.resolve().as_uri() + "?mode=ro", uri=True, timeout=0
                )
            ) as db:
                if active(db):
                    leads.add(LEAD)
        except (sqlite3.Error, ValueError):
            return None
    return sorted(leads)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("apply", "status"))
    action = cli.parse_args().action
    mode = "rw" if action == "apply" else "ro"
    with closing(
        sqlite3.connect(
            LEDGER.resolve().as_uri() + "?mode=" + mode, uri=True, timeout=15
        )
    ) as db:
        if action == "apply":
            apply(db)
        receipt = status(db)
        print(json.dumps(receipt))
        if receipt["active"] and receipt["seen_at_closure"] != receipt["seen_now"]:
            raise SystemExit("new lead-three decisions appeared after closure")


if __name__ == "__main__":
    main()
