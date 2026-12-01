"""Keep changes in public event rules and settlement fields from existing Gamma reads."""

import argparse
from contextlib import closing
from hashlib import sha256
import json
import re
import sqlite3
import zlib

from latency.run import DATA


DB = "settlement-history.sqlite"
EVENT = (
    "id",
    "title",
    "slug",
    "description",
    "resolutionSource",
    "closed",
    "archived",
    "closedTime",
    "endDate",
)
MARKET = (
    "id",
    "slug",
    "question",
    "groupItemTitle",
    "description",
    "resolutionSource",
    "conditionId",
    "clobTokenIds",
    "outcomes",
    "closed",
    "archived",
    "closedTime",
    "umaResolutionStatus",
)


def state(event):
    selected = {k: event[k] for k in EVENT if k in event}
    rows = []
    for m in event["markets"]:
        row = {k: m[k] for k in MARKET if k in m}
        resolved = str(m.get("umaResolutionStatus", "")).casefold() == "resolved"
        if "outcomePrices" in m and (m.get("closed") is True or resolved):
            row["outcomePrices"] = m["outcomePrices"]
        rows.append(row)
    selected["markets"] = sorted(rows, key=lambda m: str(m["id"]))
    return json.dumps(
        selected, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode()


def record(root, page):
    match = re.fullmatch(r"/events/([0-9]+)", page["request"])
    if not match:
        return
    eid = match[1]
    if len(page["events"]) != 1 or str(page["events"][0]["id"]) != eid:
        raise ValueError("direct response event identity mismatch")
    raw_sha = page["response_sha256"]
    if not re.fullmatch(r"[0-9a-f]{64}", raw_sha):
        raise ValueError("invalid upstream response digest")
    with closing(sqlite3.connect(root / DB, timeout=10)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute(
            "CREATE TABLE IF NOT EXISTS states(sha256 TEXT PRIMARY KEY, content_zlib BLOB NOT NULL)"
        )
        db.execute("""CREATE TABLE IF NOT EXISTS observations(
            event_id TEXT NOT NULL, received_ms INTEGER NOT NULL, response_sha256 TEXT NOT NULL,
            response_bytes INTEGER NOT NULL, state_sha256 TEXT NOT NULL REFERENCES states(sha256),
            PRIMARY KEY(event_id, received_ms, response_sha256))""")
        key = (eid, page["received_ms"], raw_sha)
        if db.execute(
            "SELECT 1 FROM observations WHERE event_id=? AND received_ms=? AND response_sha256=?",
            key,
        ).fetchone():
            return
        raw = state(page["events"][0])
        digest = sha256(raw).hexdigest()
        db.execute(
            "INSERT OR IGNORE INTO states VALUES (?,?)", (digest, zlib.compress(raw))
        )
        db.execute(
            "INSERT OR IGNORE INTO observations VALUES (?,?,?,?,?)",
            (*key, page["bytes"], digest),
        )


def versions(root, event_id):
    """Yield the first observation of each successive state, including reversions."""
    path = root / DB
    if not path.exists():
        return
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        prev = None
        for when, source, payload_sha, body in db.execute(
            """
            SELECT o.received_ms,o.response_sha256,o.state_sha256,s.content_zlib
            FROM observations o JOIN states s ON s.sha256=o.state_sha256 WHERE o.event_id=?
            ORDER BY o.received_ms,o.response_sha256""",
            (str(event_id),),
        ):
            if payload_sha == prev:
                continue
            raw = zlib.decompress(body)
            if sha256(raw).hexdigest() != payload_sha:
                raise ValueError("stored event state hash mismatch")
            yield dict(
                received_ms=when,
                response_sha256=source,
                state_sha256=payload_sha,
                event=json.loads(raw),
            )
            prev = payload_sha


def seed_cache(root):
    """Import only direct detail receipts already present for known dated events."""
    catalog_path = root / "catalog.json"
    events = json.loads(catalog_path.read_bytes())["events"]
    found = 0
    for event in events:
        route = "/events/" + event["event_id"]
        path = root / "gamma-pages" / (sha256(route.encode()).hexdigest() + ".json")
        if path.is_file():
            page = json.loads(path.read_bytes())
            if page["request"] != route:
                raise ValueError("unexpected cached request")
            record(root, page)
            found += 1
    return dict(known_events=len(events), direct_cached_receipts=found)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=("seed-cache", "versions"))
    p.add_argument("--event-id")
    args = p.parse_args()
    root = DATA / "dated-records"
    if args.command == "versions" and not args.event_id:
        p.error("versions requires --event-id")
    result = (
        seed_cache(root)
        if args.command == "seed-cache"
        else list(versions(root, args.event_id))
    )
    print(json.dumps(result, ensure_ascii=False))
