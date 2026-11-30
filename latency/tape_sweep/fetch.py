"""Read the fixed market sample, checkpoint each Data API page and retain frozen estimator inputs."""

from __future__ import annotations

import argparse
from collections import Counter
import datetime as dt
import email.utils
import fcntl
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import plistlib
import re
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
# launchd also invokes this file with python -I, without the repository on sys.path.
if not __package__:
    sys.path.insert(0, str(ROOT))
from latency.disk_policy import DATA_LIMIT  # noqa: E402

HERE = ROOT / "latency/tape_sweep"
DATA = ROOT / "latency/data/tape_sweep"
STUDY = "studies/gaps/exchange_sweep_tapes"
PIN = "ac4eb0ca57388f38bd9934be540057081e7a58d4"
LABEL = "lab.polymarket.c8-tapes"
BASE = "https://data-api.polymarket.com/v2/trades"
SAMPLE_BLOB = "b36a30b3b93dedf98b82ab0d2fbb4a62a3bcd37d"
RETAIN = 4000
DISK_BUDGET = DATA_LIMIT
BEFORE = 10 * 60
AFTER = 10 * 60
RELEASES = [
    dt.datetime.fromisoformat(x + "+00:00").timestamp()
    for x in (
        "2026-12-01T15:00",
        "2026-12-04T13:30",
        "2026-12-09T19:00",
        "2026-12-10T13:30",
    )
]


class EvidenceError(Exception):
    pass


def atomic_json(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False) + "\n")
    temp.replace(path)


def blob(path):
    return subprocess.check_output(["git", "show", f"{PIN}:{STUDY}/{path}"], cwd=ROOT)


def sample():
    pk = subprocess.check_output(
        ["git", "rev-parse", f"{PIN}:{STUDY}/sample_full.json.gz"], cwd=ROOT, text=True
    ).strip()
    if pk != SAMPLE_BLOB:
        raise EvidenceError("sample blob changed")
    markets = json.loads(gzip.decompress(blob("sample_full.json.gz")))
    if (
        len(markets) != 12300
        or len({m["cid"] for m in markets}) != len(markets)
        or sorted(Counter(m["fam"] for m in markets).values()) != [150] * 82
    ):
        raise EvidenceError("sample count or identity mismatch")
    for m in markets:
        if not re.fullmatch("0x[0-9a-f]{64}", m["cid"]):
            raise EvidenceError("invalid condition")
    return sorted(markets, key=lambda m: (m["rank"], m["fam"]))


def connection():
    DATA.mkdir(exist_ok=True, parents=True)
    db = sqlite3.connect(DATA / "state.sqlite")
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE IF NOT EXISTS state (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS markets (
            cid TEXT PRIMARY KEY, family TEXT NOT NULL, rank INTEGER NOT NULL, done INTEGER DEFAULT 0,
            pages INTEGER DEFAULT 0, n INTEGER DEFAULT 0, total_usd REAL DEFAULT 0, cutoff INTEGER,
            cursor TEXT, previous_end TEXT, same_fingerprints INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS pages (cid TEXT, page INTEGER, request TEXT, digest TEXT, data BLOB,
            PRIMARY KEY(cid,page), UNIQUE(cid,request), UNIQUE(cid,digest));
        CREATE INDEX IF NOT EXISTS market_work ON markets(done,rank,family);
    """)
    return db


def get(db, k, default=None):
    row = db.execute("SELECT value FROM state WHERE key=?", (k,)).fetchone()
    return row[0] if row else default


def put(db, k, value):
    db.execute("INSERT OR REPLACE INTO state VALUES (?,?)", (k, str(value)))


def exclusion_until(now, safety=0):
    for t in RELEASES:
        if t - BEFORE - safety <= now <= t + AFTER:
            return t + AFTER + 1
    return 0


def sleep_to(target):
    while (left := target - time.time()) > 0:
        time.sleep(min(3, left))


def retry_after(headers, now):
    value = headers.get("Retry-After", "60")
    try:
        return max(60, float(value))
    except ValueError:
        try:
            return max(60, email.utils.parsedate_to_datetime(value).timestamp() - now)
        except (TypeError, ValueError, OverflowError):
            return 60


def reserve(db, consumer="c8"):
    """Acquire one outbound Data API slot shared with the C-7 independent auditor."""
    while True:
        with db:
            db.execute("BEGIN IMMEDIATE")
            if get(db, "stop"):
                raise EvidenceError("shared Data API acquisition is stopped")
            now = time.time()
            gap = float(get(db, "gap", "1"))
            target = max(
                float(get(db, "not_before", "0")),
                float(get(db, "last_wire", get(db, "last_sent", "0"))) + gap,
            )
            target = max(target, exclusion_until(now, safety=30))
            if now >= target:
                put(db, "last_wire", now)
                if consumer == "c8":
                    put(db, "last_sent", now)
                    put(db, "requests", int(get(db, "requests", "0")) + 1)
                elif consumer == "c8-full":
                    put(db, "full_requests", int(get(db, "full_requests", "0")) + 1)
                    put(db, "last_full_sent", now)
                return now
        # Recheck the shared cursor after waking. Another worker may have acquired
        # the slot or extended a cooldown since this worker went to sleep.
        time.sleep(min(1, max(0.01, target - time.time())))


def refusal(db, code, headers):
    with db:
        db.execute("BEGIN IMMEDIATE")
        if code == 403:
            put(db, "stop", "HTTP 403 on shared Data API")
        elif code == 429:
            gap = float(get(db, "gap", "1"))
            if gap >= 5:
                put(db, "stop", "repeated HTTP 429 with interval >=5s")
            put(db, "gap", 2 * gap)
            put(
                db,
                "not_before",
                max(
                    float(get(db, "not_before", "0")),
                    time.time() + retry_after(headers, time.time()),
                ),
            )
            put(db, "total_429", int(get(db, "total_429", "0")) + 1)


def request(db, cid, cursor, consumer="c8"):
    reserve(db, consumer)
    params = {"condition": cid, "limit": 1000}
    if cursor:
        params["cursor"] = cursor
    req = urllib.request.Request(
        BASE + "?" + urllib.parse.urlencode(params),
        headers={
            "User-Agent": "research-probe/1.0",
            "Accept": "application/json",
            "Accept-Encoding": "gzip",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as response:
        if urllib.parse.urlsplit(response.geturl()).netloc != "data-api.polymarket.com":
            raise EvidenceError("unexpected host")
        payload = response.read(16_000_001)
        if len(payload) > 16_000_000:
            raise EvidenceError("oversize response")
        if response.headers.get("Content-Encoding") == "gzip":
            payload = gzip.decompress(payload)
        return json.loads(payload)


def rows_from(page, cid, salt):
    rows, fingerprints = [], []
    if not isinstance(page.get("data"), list) or len(page["data"]) > 1000:
        raise EvidenceError("invalid data envelope")
    for trade in page["data"]:
        if trade.get("condition_id") != cid or trade.get("side") not in ("BUY", "SELL"):
            raise EvidenceError("invalid condition or direction")
        oi, stamp = trade.get("outcome_index"), trade.get("timestamp")
        if (
            type(oi) is not int
            or oi not in (0, 1)
            or type(stamp) is not int
            or stamp <= 0
        ):
            raise EvidenceError("invalid outcome or timestamp")
        p, z = float(trade["price"]), float(trade["size"])
        if not (0 <= p <= 1 and math.isfinite(z) and z > 0):
            raise EvidenceError("invalid price or size")
        if rows and stamp > rows[-1][0]:
            raise EvidenceError("page timestamps not descending")
        # The frozen calculator uses the wallet's first 10 characters; preserve that
        # grouping with opaque local labels without storing wallet addresses.
        wallet = trade.get("proxy_wallet")
        if not isinstance(wallet, str) or not re.fullmatch(
            r"0x[0-9a-fA-F]{40}", wallet
        ):
            raise EvidenceError(
                "missing valid public taker for concentration measurement"
            )
        tag = hashlib.blake2b(
            wallet.lower()[:10].encode(), key=salt, digest_size=8
        ).hexdigest()
        rows.append([stamp, int(trade["side"] == "BUY"), oi, p, z, tag])
        identity = [
            trade.get(k)
            for k in (
                "transaction_hash",
                "token_id",
                "proxy_wallet",
                "timestamp",
                "side",
                "outcome_index",
                "price",
                "size",
            )
        ]
        fingerprints.append(hashlib.sha256(json.dumps(identity).encode()).hexdigest())
    pg = page.get("pagination")
    if not isinstance(pg, dict) or type(pg.get("has_more")) is not bool:
        raise EvidenceError("invalid pagination")
    more, cursor = pg["has_more"], pg.get("next_cursor")
    if (
        more != bool(cursor)
        or (more and not rows)
        or (cursor and not isinstance(cursor, str))
    ):
        raise EvidenceError("ambiguous pagination")
    return rows, fingerprints, cursor


def record_page(db, market, page, salt):
    cid = market["cid"]
    rows, fps, next_cursor = rows_from(page, cid, salt)
    if rows and market["cutoff"] is not None and rows[0][0] > market["cutoff"]:
        raise EvidenceError("cross-page time inversion")
    if next_cursor and (
        next_cursor == market["cursor"]
        or db.execute(
            "SELECT 1 FROM pages WHERE cid=? AND request=?", (cid, next_cursor)
        ).fetchone()
    ):
        raise EvidenceError("cursor cycle")
    # API exposes tx hash but no fill/log ID. Same fields can describe real
    # separate fills. Count ambiguity and preserve provider multiplicity; retries
    # are idempotent with (market,page,cursor) and full-page duplicate detection.
    repeats = len(fps) - len(set(fps))
    if rows and rows[0][0] == market["cutoff"] and market["previous_end"]:
        repeats += len(set(fps) & set(json.loads(market["previous_end"])))
    boundary = [f for f, r in zip(fps, rows) if r[0] == rows[-1][0]]
    if rows and market["cutoff"] == rows[-1][0]:
        boundary.extend(json.loads(market["previous_end"] or "[]"))
    keep = rows[: max(0, RETAIN - market["n"])]
    data = (
        gzip.compress(json.dumps(keep, separators=(",", ":")).encode(), mtime=0)
        if keep
        else None
    )
    db.execute(
        "INSERT INTO pages VALUES(?,?,?,?,?)",
        (
            cid,
            market["pages"],
            market["cursor"] or "",
            hashlib.sha256("".join(fps).encode()).hexdigest(),
            data,
        ),
    )
    db.execute(
        """UPDATE markets SET pages=pages+1,n=n+?,total_usd=total_usd+?,cursor=?,cutoff=?,
               previous_end=?,same_fingerprints=same_fingerprints+?,done=? WHERE cid=?""",
        (
            len(rows),
            sum(r[3] * r[4] for r in rows),
            next_cursor,
            rows[-1][0] if rows else market["cutoff"],
            json.dumps(boundary) if next_cursor else None,
            repeats,
            int(not next_cursor),
            cid,
        ),
    )


def status(db):
    r = db.execute(
        "SELECT COUNT(*) AS markets, SUM(done) AS complete, SUM(pages) AS pages, SUM(n) AS rows_seen, "
        "SUM(same_fingerprints) AS indistinguishable_rows FROM markets"
    ).fetchone()
    return {
        **dict(r),
        "requests": int(get(db, "requests", "0")),
        "gap_s": float(get(db, "gap", "1")),
        "wait_until": float(get(db, "not_before", "0")),
        "stop": get(db, "stop"),
        "last": get(db, "last_sent"),
        "analysis": get(db, "analysis"),
        "http_429": int(get(db, "total_429", "0")),
    }


def run():
    os.umask(0o077)
    db = connection()
    lock = (DATA / "worker.lock").open("a+")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    markets = sample()
    with db:
        db.executemany(
            "INSERT OR IGNORE INTO markets(cid,family,rank) VALUES (?,?,?)",
            [(m["cid"], m["fam"], m["rank"]) for m in markets],
        )
        if get(db, "salt") is None:
            put(db, "salt", os.urandom(16).hex())
    salt = bytes.fromhex(get(db, "salt"))
    next_disk = 0
    while not get(db, "stop"):
        row = db.execute(
            "SELECT * FROM markets WHERE done=0 ORDER BY rank,family LIMIT 1"
        ).fetchone()
        if not row:
            sys.path.insert(0, str(HERE))
            from finalize import finish, original_inputs

            while not get(db, "archived"):
                inputs = original_inputs()
                if not inputs:
                    with db:
                        put(db, "analysis", "waiting for original sample and universe")
                    time.sleep(30)
                    continue
                finish(*inputs)
                with db:
                    put(db, "archived", time.time())
                    put(db, "analysis", "complete")
                print(
                    "Full sample calculated. See latency/tape_sweep results.",
                    flush=True,
                )
            return
        sleep_to(exclusion_until(time.time(), 30))
        reason = None
        try:
            if time.time() >= next_disk:
                usage = (
                    int(
                        subprocess.check_output(
                            ["du", "-sk", str(ROOT / "latency/data")]
                        ).split()[0]
                    )
                    * 1024
                )
                if usage >= DISK_BUDGET - 500_000_000:
                    raise EvidenceError("data disk allowance reached")
                next_disk = time.time() + 30
            page = request(db, row["cid"], row["cursor"])
            with db:
                record_page(db, row, page, salt)
                put(db, "errors", 0)
                put(db, "last_ok", time.time())
        except urllib.error.HTTPError as e:
            if e.code in (403, 429):
                refusal(db, e.code, e.headers)
            elif 400 <= e.code < 500:
                reason = f"HTTP {e.code}"
            else:
                with db:
                    put(db, "not_before", time.time() + 60)
        except (TimeoutError, ConnectionError, urllib.error.URLError, EOFError) as exc:
            with db:
                n = int(get(db, "errors", "0")) + 1
                put(db, "errors", n)
                put(db, "not_before", time.time() + min(300, 10 * n))
            print(f"Transient {type(exc).__name__}", flush=True)
        except (
            EvidenceError,
            sqlite3.IntegrityError,
            ValueError,
            TypeError,
            KeyError,
        ) as exc:
            reason = (
                str(exc)[:180] if isinstance(exc, EvidenceError) else type(exc).__name__
            )
        if reason:
            with db:
                if not get(db, "stop"):
                    put(db, "stop", reason)
            print(f"Stopped: {reason}", flush=True)
    print(json.dumps(status(db)), flush=True)


def arm():
    DATA.mkdir(exist_ok=True, parents=True)
    domain = f"gui/{os.getuid()}"
    target = domain + "/" + LABEL
    if (
        subprocess.run(["launchctl", "print", target], capture_output=True).returncode
        == 0
    ):
        print("Already registered", LABEL)
        return
    path = DATA / "worker.plist"
    path.write_bytes(
        plistlib.dumps(
            {
                "Label": LABEL,
                "ProgramArguments": [
                    sys.executable,
                    "-I",
                    str(Path(__file__).resolve()),
                    "run",
                ],
                "WorkingDirectory": str(ROOT),
                "RunAtLoad": True,
                "KeepAlive": {"SuccessfulExit": False},
                "ThrottleInterval": 60,
                "Umask": 0o077,
                "StandardOutPath": str(DATA / "worker.log"),
                "StandardErrorPath": str(DATA / "worker.err"),
            }
        )
    )
    path.chmod(0o600)
    subprocess.run(["launchctl", "bootstrap", domain, str(path)], check=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["arm", "run", "status"])
    a = p.parse_args().action
    if a == "status":
        print(json.dumps(status(connection()), indent=2))
    elif a == "arm":
        arm()
    else:
        run()
