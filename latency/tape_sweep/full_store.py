"""Rebuild compact pages omitted by the registered 4000-row tape without replacing it."""

import argparse
from contextlib import closing, contextmanager
import fcntl
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import plistlib
import re
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.error

from . import fetch

LABEL = "lab.polymarket.c8-full-tapes"
COUNT = 12300
PAGE_LIMIT = 1000
EMPTY_DIGEST = hashlib.sha256(b"").hexdigest()
HASH = re.compile(r"[a-f0-9]{64}")
PSEUDONYM = re.compile(r"[a-f0-9]{16}")


def protect():
    fetch.sleep_to(fetch.exclusion_until(time.time(), 30))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def init(db, path):
    db.execute("ATTACH DATABASE ? AS full", (str(path),))
    db.executescript("""
        CREATE TABLE IF NOT EXISTS full.meta (key TEXT PRIMARY KEY,value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS full.pages (
            cid TEXT NOT NULL, page INTEGER NOT NULL, original_digest TEXT NOT NULL,
            n INTEGER NOT NULL, data BLOB NOT NULL, digest TEXT NOT NULL, PRIMARY KEY(cid,page));
        CREATE TABLE IF NOT EXISTS full.verified (
            cid TEXT PRIMARY KEY, source_sha TEXT NOT NULL,n INTEGER NOT NULL,
            kept_n INTEGER NOT NULL, tail_n INTEGER NOT NULL, kept_usd REAL NOT NULL,
            tail_usd REAL NOT NULL, pages INTEGER NOT NULL, verified_at INTEGER NOT NULL);
    """)
    if "tail_sha" not in {r[1] for r in db.execute("PRAGMA full.table_info(verified)")}:
        db.execute("ALTER TABLE full.verified ADD COLUMN tail_sha TEXT")
    return db


@contextmanager
def open_readonly(data=None):
    root = Path(data or fetch.DATA)
    base = (root / "state.sqlite").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(base, uri=True, timeout=15)) as db:
        db.row_factory = sqlite3.Row
        db.execute(
            "ATTACH DATABASE ? AS full",
            ((root / "full.sqlite").resolve().as_uri() + "?mode=ro",),
        )
        db.execute("PRAGMA query_only=ON")
        yield db


def get(db, key, default=None):
    row = db.execute("SELECT value FROM full.meta WHERE key=?", (key,)).fetchone()
    return row[0] if row else default


def put(db, key, value):
    db.execute("INSERT OR REPLACE INTO full.meta VALUES (?,?)", (key, str(value)))


def decode(payload):
    if payload is None:
        return []
    rows = json.loads(gzip.decompress(payload))
    if not isinstance(rows, list) or len(rows) > PAGE_LIMIT:
        raise fetch.EvidenceError("invalid compact page")
    for row in rows:
        if (
            not isinstance(row, list)
            or len(row) != 6
            or type(row[0]) is not int
            or row[0] <= 0
            or type(row[1]) is not int
            or row[1] not in (0, 1)
            or type(row[2]) is not int
            or row[2] not in (0, 1)
            or type(row[3]) not in (int, float)
            or not 0 <= row[3] <= 1
            or type(row[4]) not in (int, float)
            or not math.isfinite(row[4])
            or row[4] <= 0
            or not isinstance(row[5], str)
            or not PSEUDONYM.fullmatch(row[5])
        ):
            raise fetch.EvidenceError("invalid compact trade fields")
    return rows


def encode(rows):
    return gzip.compress(json.dumps(rows, separators=(",", ":")).encode(), mtime=0)


def cost(rows):
    return math.fsum(r[3] * r[4] for r in rows)


def market(db, cid):
    m = db.execute(
        "SELECT cid,n,done,pages,total_usd,cursor FROM main.markets WHERE cid=?", (cid,)
    ).fetchone()
    if not m or not m["done"] or m["cursor"] or m["pages"] < 1:
        raise fetch.EvidenceError("original market incomplete")
    return m


def original(db, m):
    pages = db.execute(
        "SELECT page,request,digest,data FROM main.pages WHERE cid=? ORDER BY page",
        (m["cid"],),
    ).fetchall()
    if len(pages) != m["pages"] or not pages or pages[0]["request"] != "":
        raise fetch.EvidenceError("missing original page chain")
    root = hashlib.sha256()
    for i, page in enumerate(pages):
        if (
            page["page"] != i
            or (i and not page["request"])
            or not HASH.fullmatch(page["digest"])
        ):
            raise fetch.EvidenceError("invalid original page evidence")
        # No cursor or public taker identity leaves the original collection store.
        entry = [
            i,
            sha(page["request"].encode()),
            page["digest"],
            sha(page["data"] or b""),
        ]
        root.update(json.dumps(entry, separators=(",", ":")).encode() + b"\n")
    return pages, root.hexdigest()


def tail_root(db, cid):
    root = hashlib.sha256()
    for r in db.execute(
        "SELECT page,original_digest,n,digest FROM full.pages WHERE cid=? ORDER BY page",
        (cid,),
    ):
        root.update(json.dumps(list(r), separators=(",", ":")).encode() + b"\n")
    return root.hexdigest()


def tail_rows(db, cid, page):
    raw = db.execute(
        "SELECT original_digest,n,data,digest FROM full.pages WHERE cid=? AND page=?",
        (cid, page["page"]),
    ).fetchone()
    if raw is None:
        return None
    if raw["original_digest"] != page["digest"] or sha(raw["data"]) != raw["digest"]:
        raise fetch.EvidenceError("supplement checksum mismatch")
    rows = decode(raw["data"])
    if len(rows) != raw["n"]:
        raise fetch.EvidenceError("supplement count mismatch")
    return rows


def fetch_tail(db, cid, page, kept, next_request, salt, pull):
    raw = pull(db, cid, page["request"] or None)
    rows, identities, next_cursor = fetch.rows_from(raw, cid, salt)
    if sha("".join(identities).encode()) != page["digest"]:
        raise fetch.EvidenceError("re-fetched trades differ from original page digest")
    if (next_cursor or "") != next_request:
        raise fetch.EvidenceError("re-fetched pagination differs from original")
    if len(rows) < len(kept) or rows[: len(kept)] != kept:
        raise fetch.EvidenceError(
            "re-fetched compact prefix differs from retained tape"
        )
    tail = rows[len(kept) :]
    payload = encode(tail)
    with db:
        db.execute(
            "INSERT INTO full.pages VALUES(?,?,?,?,?,?)",
            (cid, page["page"], page["digest"], len(tail), payload, sha(payload)),
        )
    return tail


def verified_pages(db, m, pages, *, pull=None, salt=None):
    cap = min(m["n"], fetch.RETAIN)
    n = 0
    kept_n = 0
    last = None
    for i, page in enumerate(pages):
        protect()
        kept = decode(page["data"])
        if kept_n + len(kept) > cap or (
            not kept and kept_n < cap and page["digest"] != EMPTY_DIGEST
        ):
            raise fetch.EvidenceError("invalid retained prefix length")
        kept_n += len(kept)
        # A page can cross the 4000 boundary before reaching its 1000-row limit.
        # Recheck that whole page and persist only its suffix, even if the suffix is empty.
        needed = (
            m["n"] > cap
            and kept_n == cap
            and len(kept) < PAGE_LIMIT
            and page["digest"] != EMPTY_DIGEST
        )
        tail = tail_rows(db, m["cid"], page)
        if needed and tail is None:
            if pull is None:
                raise fetch.EvidenceError("missing full-tape supplement")
            tail = fetch_tail(
                db,
                m["cid"],
                page,
                kept,
                pages[i + 1]["request"] if i + 1 < len(pages) else "",
                salt,
                pull,
            )
        elif not needed and tail is not None:
            raise fetch.EvidenceError("unexpected supplemented page")
        data = kept + (tail or [])
        if len(data) > PAGE_LIMIT or bool(data) == (page["digest"] == EMPTY_DIGEST):
            raise fetch.EvidenceError(
                "compact rows disagree with original empty/nonempty page"
            )
        for row in data:
            if last is not None and row[0] > last:
                raise fetch.EvidenceError("full tape timestamp inversion")
            last = row[0]
        n += len(data)
        yield kept, tail or []
    if kept_n != cap or n != m["n"]:
        raise fetch.EvidenceError("full tape count differs from original")


def same_amount(a, b):
    return math.isclose(a, b, rel_tol=1e-10, abs_tol=1e-6)


def check_market(db, m, salt, pull):
    pages, root = original(db, m)
    k = n = 0
    kept_usd = []
    tail_usd = []
    for kept, tail in verified_pages(db, m, pages, pull=pull, salt=salt):
        k += len(kept)
        n += len(tail)
        kept_usd.append(cost(kept))
        tail_usd.append(cost(tail))
    a, b = math.fsum(kept_usd), math.fsum(tail_usd)
    if not same_amount(a + b, m["total_usd"]):
        raise fetch.EvidenceError("full turnover differs from original aggregate")
    with db:
        db.execute(
            "INSERT INTO full.verified VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                m["cid"],
                root,
                m["n"],
                k,
                n,
                a,
                b,
                len(pages),
                int(time.time()),
                tail_root(db, m["cid"]),
            ),
        )


def market_pages(db, cid):
    """Yield complete verified pages newest first. Equal-timestamp provider order is preserved."""
    m = market(db, cid)
    v = db.execute("SELECT * FROM full.verified WHERE cid=?", (cid,)).fetchone()
    if not v:
        raise fetch.EvidenceError("market has no sealed full tape")
    pages, root = original(db, m)
    if root != v["source_sha"] or m["n"] != v["n"] or len(pages) != v["pages"]:
        raise fetch.EvidenceError("original tape changed after full-store verification")
    if v["tail_sha"] != tail_root(db, cid):
        raise fetch.EvidenceError("supplement root changed after verification")
    k = n = 0
    a = []
    b = []
    for kept, tail in verified_pages(db, m, pages):
        k += len(kept)
        n += len(tail)
        a.append(cost(kept))
        b.append(cost(tail))
        yield kept + tail
    if (
        k != v["kept_n"]
        or n != v["tail_n"]
        or not same_amount(math.fsum(a), v["kept_usd"])
        or not same_amount(math.fsum(b), v["tail_usd"])
        or not same_amount(math.fsum(a) + math.fsum(b), m["total_usd"])
    ):
        raise fetch.EvidenceError("verified full-store totals changed")


def require_complete(db, expected=COUNT):
    if get(db, "phase") != "complete" or get(db, "sample_blob") != fetch.SAMPLE_BLOB:
        raise fetch.EvidenceError("full archive has no completed sample seal")
    row = db.execute("""SELECT COUNT(*),SUM(m.done=1 AND m.cursor IS NULL AND v.n=m.n AND v.pages=m.pages AND length(v.tail_sha)=64)
             FROM main.markets m LEFT JOIN full.verified v ON v.cid=m.cid""").fetchone()
    if (
        row[0] != expected
        or row[1] != expected
        or db.execute("SELECT COUNT(*) FROM full.verified").fetchone()[0] != expected
    ):
        raise fetch.EvidenceError("full archive lacks all original markets")
    return True


def inventory(db):
    s = dict(
        db.execute(
            """SELECT COUNT(*) AS markets,COALESCE(SUM(done),0) AS primary_done,
        COALESCE(SUM(CASE WHEN done=1 THEN n ELSE 0 END),0) AS primary_rows_done,
        COALESCE(SUM(CASE WHEN done=1 AND n>? THEN 1 ELSE 0 END),0) AS truncated_done,
        COALESCE(SUM(CASE WHEN done=1 THEN MAX(n-?,0) ELSE 0 END),0) AS outside_rows_done
        FROM main.markets""",
            (fetch.RETAIN, fetch.RETAIN),
        ).fetchone()
    )
    v = dict(
        db.execute("""SELECT COUNT(*) AS verified_markets,COALESCE(SUM(n),0) AS verified_rows,
        COALESCE(SUM(kept_n),0) AS verified_retained_rows,COALESCE(SUM(tail_n),0) AS added_rows,
        COALESCE(SUM(kept_usd),0) AS retained_usd_verified,COALESCE(SUM(tail_usd),0) AS outside_usd_verified FROM full.verified""").fetchone()
    )
    s.update(v)
    s.update(
        phase=get(db, "phase", "waiting_for_primary"),
        worker_pid=get(db, "worker_pid"),
        worker_sha256=get(db, "worker_sha256"),
        fetch_sha256=get(db, "fetch_sha256"),
        shared_not_before=fetch.get(db, "not_before"),
        shared_stop=fetch.get(db, "stop"),
        shared_gap_s=fetch.gap_seconds(db),
        wire=fetch.wire_stats(db),
        release_pause_until=fetch.exclusion_until(time.time(), safety=30) or None,
        stop=get(db, "stop"),
        posthoc=get(db, "posthoc"),
        posthoc_error=get(db, "posthoc_error"),
        last_market=get(db, "last_market"),
        supplemented_pages=db.execute("select count(*) from full.pages").fetchone()[0],
        requests=int(fetch.get(db, "full_requests", 0)),
        shared_http_429=int(fetch.get(db, "total_429", 0)),
    )
    s["outside_usd_share_verified"] = (
        v["outside_usd_verified"]
        / (v["outside_usd_verified"] + v["retained_usd_verified"])
        if v["outside_usd_verified"] + v["retained_usd_verified"]
        else None
    )
    return s


def snapshot_turnover(db):
    """Measure the original cap materialized for the markets complete at the query start."""
    rows = db.execute(
        "SELECT cid,n,total_usd FROM main.markets WHERE done=1 ORDER BY cid"
    ).fetchall()
    clipped = outside_rows = 0
    tail_values = []
    for m in rows:
        if m["n"] <= fetch.RETAIN:
            continue
        protect()
        clipped += 1
        outside_rows += m["n"] - fetch.RETAIN
        payloads = db.execute(
            "SELECT data FROM main.pages WHERE cid=? AND data IS NOT NULL ORDER BY page",
            (m["cid"],),
        ).fetchall()
        kept = [trade for (blob,) in payloads for trade in decode(blob)]
        if len(kept) != fetch.RETAIN:
            raise fetch.EvidenceError("primary capped storage count mismatch")
        tail = m["total_usd"] - cost(kept)
        if tail < 0 and not same_amount(tail, 0):
            raise fetch.EvidenceError("negative outside turnover")
        tail_values.append(max(0, tail))
    usd = math.fsum(m["total_usd"] for m in rows)
    outside = math.fsum(tail_values)
    return dict(
        done_at_snapshot=len(rows),
        truncated_markets=clipped,
        rows=sum(m["n"] for m in rows),
        rows_outside_cap=outside_rows,
        turnover_usd=usd,
        turnover_outside_cap_usd=outside,
        turnover_outside_cap_share=outside / usd if usd else None,
    )


def size_report():
    files = [fetch.DATA / name for name in ("state.sqlite", "full.sqlite")]
    return dict(
        database_bytes=sum(f.stat().st_size for f in files if f.exists()),
        base_sqlite_bytes=files[0].stat().st_size if files[0].exists() else 0,
        supplement_sqlite_bytes=files[1].stat().st_size if files[1].exists() else 0,
        tape_directory_allocated_bytes=int(
            subprocess.check_output(["du", "-sk", str(fetch.DATA)], text=True).split()[
                0
            ]
        )
        * 1024,
    )


def held(db):
    if fetch.get(db, "stop"):
        raise fetch.EvidenceError("shared Data API acquisition is stopped")
    total, done = db.execute(
        "SELECT COUNT(*),COALESCE(SUM(done),0) FROM main.markets"
    ).fetchone()
    if total > COUNT:
        raise fetch.EvidenceError("unexpected original sample size")
    return total != COUNT or done != COUNT


def check_sample(db):
    expected = {(m["cid"], m["fam"], m["rank"]) for m in fetch.sample()}
    actual = {tuple(r) for r in db.execute("SELECT cid,family,rank FROM main.markets")}
    if actual != expected or len(expected) != COUNT:
        raise fetch.EvidenceError("backfill requires the complete frozen universe")


def watermark(db):
    # The initial recorder created this salt before its first page. Do not expose
    # it or substitute a new value; labels must remain joinable across the cap.
    raw = fetch.get(db, "salt")
    if not isinstance(raw, str) or not re.fullmatch(r"[0-9a-fA-F]{32}", raw):
        raise fetch.EvidenceError("original pseudonym context unavailable")
    tag = sha(bytes.fromhex(raw))
    if get(db, "pseudonym_context", tag) != tag:
        raise fetch.EvidenceError("original pseudonym context changed")
    with db:
        put(db, "pseudonym_context", tag)
        put(db, "sample_blob", fetch.SAMPLE_BLOB)
    return bytes.fromhex(raw)


def pull(db, cid, cursor):
    while True:
        try:
            return fetch.request(db, cid, cursor, consumer="c8-full")
        except urllib.error.HTTPError as exc:
            if exc.code in (403, 429):
                fetch.refusal(db, exc.code, exc.headers)
                if fetch.get(db, "stop"):
                    raise fetch.EvidenceError(f"shared HTTP {exc.code} stop") from None
            elif 400 <= exc.code < 500:
                raise fetch.EvidenceError(
                    f"HTTP {exc.code} while restoring an original page"
                ) from None
            else:
                with db:
                    fetch.extend_cooldown(db, time.time() + 60)
        except (TimeoutError, ConnectionError, urllib.error.URLError, EOFError):
            with db:
                retries = int(get(db, "transient_retries", 0)) + 1
                put(db, "transient_retries", retries)
                fetch.extend_cooldown(db, time.time() + min(300, 10 * retries))


def enough_disk():
    used = (
        int(
            subprocess.check_output(
                ["du", "-sk", str(fetch.DATA.parent)], text=True
            ).split()[0]
        )
        * 1024
    )
    return (
        used < fetch.DISK_BUDGET - 500_000_000
        and shutil.disk_usage(fetch.DATA).free > 500_000_000
    )


def publish_summary(db):
    path = fetch.DATA / "full-store-summary.json"
    if not path.is_file():
        report = {
            **inventory(db),
            **size_report(),
            "completed_at": get(db, "completed_at"),
        }
        fetch.atomic_json(path, report)
        print(json.dumps(report), flush=True)


def finish_posthoc(db):
    from . import uncapped

    if get(db, "posthoc") == "needs_review":
        return
    while fetch.get(db, "analysis") != "complete":
        with db:
            put(db, "posthoc", "waiting_for_registered")
        time.sleep(30)
    while True:
        protect()
        try:
            with db:
                put(db, "posthoc", "running")
            uncapped.run()
            with db:
                put(db, "posthoc", "complete")
            return
        except BlockingIOError:
            with db:
                put(db, "posthoc", "waiting_for_calculation_lock")
            time.sleep(30)
        except (
            ValueError,
            OSError,
            fetch.EvidenceError,
            subprocess.CalledProcessError,
            sqlite3.DatabaseError,
            TypeError,
            KeyError,
        ) as exc:
            with db:
                put(db, "posthoc", "needs_review")
                put(db, "posthoc_error", type(exc).__name__)
            return


def run():
    os.umask(0o077)
    fetch.DATA.mkdir(parents=True, exist_ok=True)
    with (
        (fetch.DATA / "full-store.lock").open("a") as lock,
        closing(fetch.connection()) as db,
    ):
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        db.execute("pragma busy_timeout=20000")
        init(db, fetch.DATA / "full.sqlite")
        fetch.adopt_shared_rate(db)
        with db:
            put(db, "worker_pid", os.getpid())
            put(db, "worker_sha256", sha(Path(__file__).read_bytes()))
            put(db, "fetch_sha256", sha(Path(fetch.__file__).read_bytes()))
        if get(db, "stop"):
            return
        if get(db, "phase") == "complete":
            require_complete(db)
            publish_summary(db)
            finish_posthoc(db)
            return
        with db:
            put(db, "phase", "waiting_for_primary")
        last_cid = ""
        try:
            while db.execute("SELECT COUNT(*) FROM main.markets").fetchone()[0] < COUNT:
                held(
                    db
                )  # checks the shared refusal switch even before the universe is ready
                time.sleep(5)
            protect()
            check_sample(db)
            salt = watermark(db)
            # Completed primary markets never change. Preserve the primary DB and make
            # independent receipts in the supplement, even for fully retained markets.
            with db:
                put(db, "phase", "backfilling")
            next_disk = 0

            def check_resources():
                nonlocal next_disk
                protect()
                if fetch.get(db, "stop"):
                    raise fetch.EvidenceError("shared Data API acquisition is stopped")
                while time.monotonic() >= next_disk:
                    if not enough_disk():
                        with db:
                            put(db, "phase", "waiting_for_disk")
                        time.sleep(30)
                        continue
                    with db:
                        put(db, "phase", "backfilling")
                    next_disk = time.monotonic() + 30

            def fetch_with_headroom(db, cid, cursor):
                check_resources()
                return pull(db, cid, cursor)

            while True:
                protect()
                pending = db.execute("""SELECT m.cid FROM main.markets m LEFT JOIN full.verified v ON v.cid=m.cid
                         WHERE m.done=1 AND v.cid IS NULL ORDER BY m.rank,m.family LIMIT 128""").fetchall()
                if not pending:
                    if not held(db):
                        # The primary can close its last market between the two reads. Recheck
                        # the join after observing a final, immutable primary universe.
                        if db.execute("""SELECT 1 FROM main.markets m LEFT JOIN full.verified v ON v.cid=m.cid
                                  WHERE v.cid IS NULL LIMIT 1""").fetchone():
                            continue
                        break
                    with db:
                        put(db, "phase", "waiting_for_primary")
                    time.sleep(3)
                    continue
                with db:
                    put(db, "phase", "backfilling")
                for row in pending:
                    check_resources()
                    last_cid = row["cid"]
                    check_market(db, market(db, last_cid), salt, fetch_with_headroom)
                    with db:
                        put(db, "last_market", last_cid)
                        put(db, "transient_retries", 0)
            with db:
                put(db, "phase", "complete")
                require_complete(db)
                put(db, "completed_at", int(time.time()))
        except (
            fetch.EvidenceError,
            sqlite3.IntegrityError,
            ValueError,
            TypeError,
            KeyError,
            gzip.BadGzipFile,
        ) as exc:
            reason = (
                str(exc) if isinstance(exc, fetch.EvidenceError) else type(exc).__name__
            )
            with db:
                put(db, "phase", "needs_review")
                put(db, "stop", reason)
                if last_cid:
                    put(db, "last_market", last_cid)
            print("Stopped for review:", reason, flush=True)
            return
        publish_summary(db)
        finish_posthoc(db)


def arm():
    fetch.DATA.mkdir(parents=True, exist_ok=True)
    label = LABEL
    domain = f"gui/{os.getuid()}"
    path = Path.home() / "Library" / "LaunchAgents" / (label + ".plist")
    path.parent.mkdir(parents=True, exist_ok=True)
    config = dict(
        Label=label,
        ProgramArguments=[sys.executable, "-m", "latency.tape_sweep.full_store", "run"],
        WorkingDirectory=str(fetch.ROOT),
        RunAtLoad=True,
        KeepAlive={"SuccessfulExit": False},
        ThrottleInterval=60,
        Nice=10,
        LowPriorityIO=True,
        Umask=0o077,
        StandardOutPath=str(fetch.DATA / "full-store.log"),
        StandardErrorPath=str(fetch.DATA / "full-store.err"),
    )
    if path.exists():
        old = plistlib.loads(path.read_bytes())
        if old.get("WorkingDirectory") != str(fetch.ROOT) or old.get("Label") != label:
            raise fetch.EvidenceError(
                "existing login agent belongs to another installation"
            )
    replacement = path.with_suffix(".tmp")
    replacement.write_bytes(plistlib.dumps(config))
    replacement.chmod(0o600)
    replacement.replace(path)
    if subprocess.run(
        ["launchctl", "print", domain + "/" + label], capture_output=True
    ).returncode:
        subprocess.run(["launchctl", "bootstrap", domain, str(path)], check=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=["arm", "run", "status", "audit"])
    a = p.parse_args()
    if a.command == "run":
        return run()
    if a.command == "arm":
        arm()
        return
    with open_readonly() as db:
        data = inventory(db) if a.command == "status" else snapshot_turnover(db)
    print(json.dumps({**data, **size_report()}, indent=2))


if __name__ == "__main__":
    main()
