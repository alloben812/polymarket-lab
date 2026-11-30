"""Checkpoint Gamma discovery before using outcomes. Each page is committed atomically."""

from datetime import date, timedelta
from decimal import Decimal
import argparse
import fcntl
import hashlib
import json
import re
import sqlite3
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from latency.forward_paper.universe import GAMMA, classify, stamp
from latency.market_capture import parse_array
from .net import DATA, Reader

FIRST, LAST = date(2026, 8, 18), date(2026, 11, 30)
TAGS = ("multi-strikes", "hit-price", "daily", "up-or-down")
NY = ZoneInfo("America/New_York")


def database(path=None):
    DATA.mkdir(exist_ok=True, parents=True)
    db = sqlite3.connect(path or DATA / "catalog.sqlite", timeout=20)
    db.execute("pragma journal_mode=WAL")
    db.executescript("""
      CREATE TABLE IF NOT EXISTS markets(cid TEXT PRIMARY KEY, end_ms INTEGER, body TEXT);
      CREATE TABLE IF NOT EXISTS pages(day TEXT,tag TEXT,closed INTEGER,cursor TEXT, next TEXT, n INTEGER, matches INTEGER, sha TEXT, PRIMARY KEY(day,tag,closed,cursor));
      CREATE TABLE IF NOT EXISTS days(day TEXT PRIMARY KEY, done INTEGER);
      CREATE TABLE IF NOT EXISTS rejected(cid TEXT, reason TEXT, PRIMARY KEY(cid,reason));
    """)
    return db


def market(e, m):
    match = classify(3, e, m)
    if not match:
        return
    _, target, asset, cluster = match
    cid = m["conditionId"].lower()
    tokens = [str(i) for i in parse_array(m["clobTokenIds"])]
    outcomes = parse_array(m["outcomes"])
    if (
        not re.fullmatch("0x[0-9a-f]{64}", cid)
        or len(set(tokens)) != 2
        or len(set(outcomes)) != 2
        or len(tokens) != 2
        or len(outcomes) != 2
    ):
        raise ValueError("invalid binary pair")
    prices = [Decimal(str(i)) for i in parse_array(m.get("outcomePrices", []))]
    winner = (
        outcomes[prices.index(Decimal(1))]
        if m.get("closed") is True and sorted(prices) == [0, 1]
        else None
    )
    return dict(
        condition_id=cid,
        slug=m["slug"],
        asset=asset,
        cluster=cluster,
        end_ms=target,
        close_ms=stamp(m.get("closedTime")),
        outcomes=outcomes,
        tokens=tokens,
        winner=winner,
        min_size=str(m.get("orderMinSize") or 5),
        actual_fee=(m.get("feeSchedule") or {}).get("rate"),
        series=e.get("seriesSlug"),
        resolution_source=m.get("resolutionSource"),
        event_slug=e["slug"],
    )


def fetch_day(db, reader, day):
    end = day + timedelta(days=1)
    for closed in (True, False):
        for tag in TAGS:
            cursor = ""
            while True:
                old = db.execute(
                    "select next from pages where day=? and tag=? and closed=? and cursor=?",
                    (str(day), tag, closed, cursor),
                ).fetchone()
                if old:
                    if not old[0]:
                        break
                    cursor = old[0]
                    continue
                query = dict(
                    limit=100,
                    tag_slug=tag,
                    closed=str(closed).lower(),
                    order="id",
                    ascending="true",
                    end_date_min=f"{day}T00:00:00Z",
                    end_date_max=f"{end}T00:00:00Z",
                )
                if cursor:
                    query["after_cursor"] = cursor
                payload = reader.fetch(
                    GAMMA + "/events/keyset?" + urlencode(query), 90_000_000
                )
                obj = json.loads(payload)
                events = obj["events"]
                nxt = obj.get("next_cursor") or ""
                if nxt and (
                    nxt == cursor
                    or db.execute(
                        "select 1 from pages where day=? and tag=? and closed=? and cursor=?",
                        (str(day), tag, closed, nxt),
                    ).fetchone()
                ):
                    raise ValueError("repeating Gamma cursor")
                matches = 0
                with db:
                    for e in events:
                        for m in e.get("markets", []):
                            try:
                                row = market(e, m)
                            except (
                                TypeError,
                                ValueError,
                                KeyError,
                                ArithmeticError,
                            ) as exc:
                                db.execute(
                                    "insert or ignore into rejected values(?,?)",
                                    (m.get("conditionId") or m.get("slug"), str(exc)),
                                )
                                continue
                            if row:
                                encoded = json.dumps(row, sort_keys=True)
                                db.execute(
                                    "insert into markets values(?,?,?) on conflict(cid) do update set body=excluded.body,end_ms=excluded.end_ms",
                                    (row["condition_id"], row["end_ms"], encoded),
                                )
                                matches += 1
                    db.execute(
                        "insert into pages values(?,?,?,?,?,?,?,?)",
                        (
                            str(day),
                            tag,
                            closed,
                            cursor,
                            nxt,
                            len(events),
                            matches,
                            hashlib.sha256(payload).hexdigest(),
                        ),
                    )
                if not nxt:
                    break
                cursor = nxt
    with db:
        db.execute("insert or replace into days values(?,1)", (str(day),))


def status(db):
    return dict(
        days=db.execute("select count(*) from days").fetchone()[0],
        markets=db.execute("select count(*) from markets").fetchone()[0],
        pages=db.execute("select count(*) from pages").fetchone()[0],
        rejected=db.execute("select count(*) from rejected").fetchone()[0],
        latest=db.execute("select max(day) from pages").fetchone()[0],
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["run", "status"])
    p.add_argument("--last", type=date.fromisoformat, default=LAST)
    args = p.parse_args()
    db = database()
    if args.command == "run":
        reader = Reader(mib_s=4)
        with (DATA / "catalog.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            day = FIRST
            while day <= args.last:
                if not db.execute(
                    "select 1 from days where day=?", (str(day),)
                ).fetchone():
                    fetch_day(db, reader, day)
                day += timedelta(days=1)
    print(json.dumps(status(db)))


if __name__ == "__main__":
    main()
