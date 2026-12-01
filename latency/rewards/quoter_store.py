"""Transactional storage for the live-only C-13 decisions and coverage."""

import json
import sqlite3
import zlib


def pack(value):
    return zlib.compress(
        json.dumps(
            value, ensure_ascii=False, separators=(",", ":"), allow_nan=False
        ).encode(),
        4,
    )


def unpack(value):
    return json.loads(zlib.decompress(value))


def database(path):
    db = sqlite3.connect(path, timeout=15)
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS decisions (
            minute INTEGER PRIMARY KEY, observed_ms INTEGER NOT NULL,
            reason TEXT NOT NULL, payload BLOB NOT NULL);
        CREATE TABLE IF NOT EXISTS accounted (
            minute INTEGER PRIMARY KEY, records BLOB NOT NULL, audit BLOB NOT NULL);
        CREATE TABLE IF NOT EXISTS checkpoint (key TEXT PRIMARY KEY, payload BLOB NOT NULL);
        CREATE TABLE IF NOT EXISTS breadth (
            minute INTEGER PRIMARY KEY, list_complete INTEGER, totals BLOB NOT NULL);
        CREATE TABLE IF NOT EXISTS transitions (
            minute INTEGER NOT NULL, cid TEXT NOT NULL, kind TEXT NOT NULL,
            old_rate REAL, new_rate REAL);
        CREATE INDEX IF NOT EXISTS transitions_time ON transitions(minute);
        CREATE TABLE IF NOT EXISTS spells (
            cid TEXT NOT NULL, bucket INTEGER NOT NULL, start INTEGER NOT NULL,
            end INTEGER NOT NULL, left_censored INTEGER NOT NULL, right_censored INTEGER NOT NULL);
        CREATE INDEX IF NOT EXISTS spells_period ON spells(end,start);
    """)
    return db


def get(db, key, default):
    raw = db.execute("SELECT payload FROM checkpoint WHERE key=?", (key,)).fetchone()
    return unpack(raw[0]) if raw else default


def put(db, key, value):
    db.execute("INSERT OR REPLACE INTO checkpoint VALUES (?,?)", (key, pack(value)))


def coverage(db, tick, snap):
    # Absence on an incomplete listing is unknown. Gaps censor both ends of a streak.
    complete = bool(snap.get("list_complete"))
    previous = get(db, "universe", {})
    current = {}
    spells, changes = [], []
    for cid in previous.keys() | snap["markets"].keys():
        row = snap["markets"].get(cid)
        before = previous.get(cid)
        rate = row.get("rate") if row else None
        comp = row.get("observed_competitor") if row else None
        seen = row is not None
        after = [rate, None, None]
        if (
            before
            and seen
            and rate is not None
            and before[0] is not None
            and rate != before[0]
        ):
            changes.append((tick, cid, "rate", before[0], rate))
        if before and not seen and complete:
            changes.append((tick, cid, "removed", before[0], None))
        for idx, threshold in enumerate((0, 10), 1):
            known = comp is not None
            qualifies = known and (comp == 0 if threshold == 0 else comp < 10)
            old = before[idx] if before else None
            if qualifies:
                if isinstance(old, list):
                    after[idx] = old
                else:
                    after[idx] = [tick, old is not False]
            elif isinstance(old, list):
                spells.append(
                    (
                        cid,
                        threshold,
                        old[0],
                        tick,
                        old[1],
                        not known and not (complete and not seen),
                    )
                )
            if known and not qualifies:
                after[idx] = False
        if seen:
            current[cid] = after
    db.executemany("INSERT INTO transitions VALUES (?,?,?,?,?)", changes)
    db.executemany("INSERT INTO spells VALUES (?,?,?,?,?,?)", spells)
    db.execute(
        "INSERT INTO breadth VALUES (?,?,?)", (tick, complete, pack(snap["breadth"]))
    )
    put(db, "universe", current)


def period_coverage(db, start, end):
    rows = list(
        db.execute(
            "SELECT list_complete,totals FROM breadth WHERE minute>=? AND minute<? ORDER BY minute",
            (start, end),
        )
    )
    rules = (
        "zero",
        "lt10",
        "zero_pool_usd_day",
        "lt10_pool_usd_day",
        "known",
        "listed",
        "scored",
        "unknown",
        "half_zero",
        "half_lt10",
    )
    ranges = {}
    snapshots = [unpack(raw) for _, raw in rows]
    # A zero count of measured empty bands has no denominator when no book was
    # scored. A confirmed empty listing, on the other hand, really has zero.
    observed = [
        s
        for (complete, _), s in zip(rows, snapshots)
        if (s.get("scored") or 0) > 0 or (complete and s.get("listed") == 0)
    ]
    competition = {
        "zero",
        "lt10",
        "zero_pool_usd_day",
        "lt10_pool_usd_day",
        "half_zero",
        "half_lt10",
    }
    for key in rules:
        source = observed if key in competition else snapshots
        values = [s[key] for s in source if s.get(key) is not None]
        if values:
            ranges[key] = dict(
                minutes=len(values),
                minimum=min(values),
                maximum=max(values),
                mean=sum(values) / len(values),
            )
    churn = {
        kind: dict(changes=n, markets=c)
        for kind, n, c in db.execute(
            "SELECT kind,count(*),count(DISTINCT cid) FROM transitions WHERE minute>=? AND minute<? GROUP BY kind",
            (start, end),
        )
    }
    # Add spells still open at the latest observation. Duration is observed minutes only.
    bounds = list(
        db.execute(
            "SELECT bucket,start,end,left_censored,right_censored FROM spells WHERE end>? AND start<?",
            (start, end),
        )
    )
    last = db.execute("SELECT max(minute) FROM breadth").fetchone()[0]
    if last is not None:
        for state in get(db, "universe", {}).values():
            for idx, bucket in enumerate((0, 10), 1):
                tag = state[idx]
                if isinstance(tag, list) and tag[0] < end:
                    bounds.append((bucket, tag[0], last + 1, tag[1], True))
    stats = {}
    for bucket in (0, 10):
        spans = [
            (min(b, end) - max(a, start), bool(left or right or a < start or b >= end))
            for k, a, b, left, right in bounds
            if k == bucket and a < end and b > start
        ]
        lengths = sorted(x[0] for x in spans)
        stats[str(bucket)] = dict(
            observed_spells=len(spans),
            censored=sum(x[1] for x in spans),
            max_observed_minutes=max(lengths, default=None),
            median_observed_minutes=(
                lengths[(len(lengths) - 1) // 2] + lengths[len(lengths) // 2]
            )
            / 2
            if lengths
            else None,
        )
    return dict(
        minutes_expected=end - start,
        minutes_with_public_inputs=sum(bool(s) for s in snapshots),
        competition_observed_minutes=len(observed),
        complete_list_minutes=sum(r[0] for r in rows),
        observations=ranges,
        changes=churn,
        spells=stats,
    )
