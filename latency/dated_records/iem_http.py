"""One bounded, anonymous reader for the Iowa Environmental Mesonet observer."""

from contextlib import closing
from datetime import UTC, datetime
from hashlib import sha256
from http.client import HTTPException, HTTPSConnection
import fcntl
import shutil
from pathlib import Path
import sqlite3
import time
from urllib import robotparser
from urllib.parse import urlsplit

from latency.disk_policy import DATED_RECORDS_LIMIT, RECORDER_STOP
from latency.disk_usage import allocated_bytes
from latency.run import DATA, write_json
from latency.tape_sweep.fetch import exclusion_until, retry_after

ROOT = DATA / "dated-records" / "iem"
HOST = "mesonet.agron.iastate.edu"
UA = "research-probe/1.0"
MAX = 1_750_000
QUOTA = 1500


def utc(t):
    return (
        datetime.fromtimestamp(t, UTC)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


class Paused(Exception):
    pass


class Refused(Exception):
    pass


class Reader:
    def __init__(self, root=ROOT):
        self.root = Path(root)
        self.root.mkdir(exist_ok=True, parents=True)
        self.conn = sqlite3.connect(self.root / "evidence.sqlite", timeout=5)
        self.conn.executescript("""CREATE TABLE IF NOT EXISTS requests (id INTEGER PRIMARY KEY, path TEXT, sent REAL, received REAL, status INT, bytes INT, sha TEXT);
            CREATE TABLE IF NOT EXISTS policy(k TEXT PRIMARY KEY,v TEXT);""")

    def policy(self, k):
        row = self.conn.execute("SELECT v FROM policy WHERE k=?", (k,)).fetchone()
        return row[0] if row else None

    def set_policy(self, k, v):
        with self.conn:
            self.conn.execute("INSERT OR REPLACE INTO policy VALUES(?,?)", (k, str(v)))

    def read(self, path, *, policy=False, limit=MAX):
        with (self.root / "host.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            return self._read(path, policy=policy, limit=limit)

    def _read(self, path, *, policy=False, limit=MAX):
        if (
            not path.startswith("/")
            or path.startswith("//")
            or urlsplit(path).netloc
            or len(path) > 2000
        ):
            raise ValueError("unexpected IEM path")
        if self.policy("refused"):
            raise Refused(self.policy("refused"))
        robots = self.root / "policy" / "robots.txt"
        if path != "/robots.txt":
            if not robots.is_file():
                raise Paused("awaiting_robots")
            rp = robotparser.RobotFileParser()
            rp.parse(robots.read_text().splitlines())
            if not rp.can_fetch(UA, "https://" + HOST + path):
                raise Refused("robots disallows " + path.split("?")[0])
        if not policy and not self.policy("terms_receipt"):
            raise Paused("awaiting_terms_review")
        due = float(self.policy("not_before") or 0)
        now = time.time()
        if now < due:
            raise Paused("remote_backoff")
        if exclusion_until(now, safety=25):
            raise Paused("protected_macro_window")
        if (self.root / "STOP").exists() or (
            self.root == ROOT and (self.root.parent / "STOP").exists()
        ):
            raise Paused("local_stop")
        if self.root == ROOT and (
            allocated_bytes(self.root.parent) >= DATED_RECORDS_LIMIT - 12_000_000
            or allocated_bytes(DATA) >= RECORDER_STOP
        ):
            raise Paused("research_disk_quota")
        if shutil.disk_usage(self.root).free < 2_000_000_000:
            raise Paused("disk_reserve")
        n, used = self.conn.execute(
            "SELECT COUNT(*),COALESCE(SUM(bytes),0) FROM requests WHERE sent>=?",
            (now - now % 86400,),
        ).fetchone()
        last = self.conn.execute("SELECT MAX(sent) FROM requests").fetchone()[0]
        if used + limit > 140_000_000:
            raise Paused("daily_byte_quota")
        if n >= QUOTA:
            raise Paused("daily_quota")
        if last is not None:
            time.sleep(max(0, last + 2.15 - now))
        sent = time.time()
        if exclusion_until(sent, safety=25):
            raise Paused("protected_macro_window")
        with self.conn:
            req = self.conn.execute(
                "INSERT INTO requests(path,sent) VALUES(?,?)", (path, sent)
            ).lastrowid
        code = None
        try:
            with closing(HTTPSConnection(HOST, timeout=15)) as conn:
                conn.request(
                    "GET",
                    path,
                    headers={"User-Agent": UA, "Accept-Encoding": "identity"},
                )
                rsp = conn.getresponse()
                code = rsp.status
                if code == 403:
                    self.set_policy("refused", "HTTP 403 on " + path.split("?")[0])
                if code == 429:
                    self.set_policy(
                        "not_before",
                        time.time() + max(90, retry_after(rsp.headers, time.time())),
                    )
                data = rsp.read(limit + 1)
                received = time.time()
                location = rsp.getheader("Location")
        except (OSError, HTTPException) as exc:
            received = time.time()
            with self.conn:
                self.conn.execute(
                    "UPDATE requests SET received=?,status=? WHERE id=?",
                    (received, code, req),
                )
            if code == 403:
                raise Refused(self.policy("refused")) from exc
            if code == 429:
                raise Paused("remote_backoff") from exc
            raise Paused("http_incomplete_response") from exc
        digest = sha256(data).hexdigest()
        with self.conn:
            self.conn.execute(
                "UPDATE requests SET received=?,status=?,bytes=?,sha=? WHERE id=?",
                (received, code, len(data), digest, req),
            )
        if code == 403:
            raise Refused(self.policy("refused"))
        if code == 429:
            raise Paused("remote_backoff")
        if len(data) > limit:
            raise ValueError("IEM payload exceeds cap")
        return dict(
            status=code, sent=sent, received=received, sha256=digest, location=location
        ), data


def policy_file(reader, kind, path):
    root = reader.root / "policy"
    root.mkdir(exist_ok=True)
    note, raw = reader.read(path, policy=True)
    name = "robots.txt" if kind == "robots" else kind + ".html"
    if kind == "robots" and note["status"] == 404:
        raw = b""
    elif note["status"] != 200:
        raise ValueError("policy request " + str(note["status"]))
    (root / name).write_bytes(raw)
    write_json(root / (kind + ".json"), dict(path=path, **note))
    return raw
