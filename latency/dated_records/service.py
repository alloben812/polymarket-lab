"""One public market WebSocket for both dated campaigns. No exchange order client."""

import argparse
from collections import Counter
import fcntl
import json
import os
from pathlib import Path
import plistlib
import shutil
import signal
import subprocess
import sys
import time

from websockets.exceptions import WebSocketException
from websockets.sync.client import connect

from latency.disk_policy import DATED_RECORDS_LIMIT as LOCAL_LIMIT, RECORDER_STOP
from latency.disk_usage import allocated_bytes
from latency.market_capture import ReceiptConnection, WS
from latency.tape_sweep.fetch import exclusion_until, retry_after
from latency.run import DATA, write_json
from . import MACRO_GUARD_SAFETY_SECONDS
from .recorder import (
    ROOT,
    S,
    ROTATE_NS,
    STUDIES,
    Universe,
    Ledger,
    Segment,
    catalog,
    raw,
    utc,
)

LABEL = "lab.polymarket.dated-records"
UA = "research-probe/1.0"


def read(path, default=None):
    try:
        return json.loads(path.read_bytes())
    except FileNotFoundError:
        return default


def net_hold(root, now):
    home = root / "recorder"
    if (root / "STOP").exists() or (home / "STOP").exists():
        return "operator_stop"
    if exclusion_until(now, safety=MACRO_GUARD_SAFETY_SECONDS):
        return "protected_macro_window"
    policy = read(home / "ws-policy.json", {})
    shared = read(DATA / "forward-paper/market.refused", {})
    if policy.get("refused") or shared.get("status") in (403, 451):
        return "ws_host_refused"
    if shared.get("status") == 429 and shared.get("ts_ms", 0) / 1000 + 90 > now:
        return "rate_pause"
    if policy.get("until", 0) > now:
        return "rate_pause"
    return None


def disk_hold(root):
    if (
        allocated_bytes(root) >= LOCAL_LIMIT - 12_000_000
        or allocated_bytes(DATA) >= RECORDER_STOP
        or shutil.disk_usage(root).free < 2_000_000_000
    ):
        return "disk_guard"


def record_http_status(home, error, now):
    code = getattr(getattr(error, "response", None), "status_code", None)
    if code in (403, 451):
        write_json(
            home / "ws-policy.json",
            dict(refused=True, status=code, at=utc(int(now * S))),
        )
    if code == 429:
        duration = max(90, retry_after(error.response.headers, now))
        write_json(
            home / "ws-policy.json",
            dict(status=code, at=utc(int(now * S)), until=now + duration),
        )
    return code


class Runner:
    def __init__(self, root):
        self.root = root
        self.home = root / "recorder"
        self.home.mkdir(exist_ok=True, parents=True, mode=0o700)
        self.old = read(self.home / "status.json", {})
        self.u = Universe([])
        self.l = Ledger(self.u)
        self.seg = None
        self.session = None
        self.subscribed = set()
        self.prog = self.home / "status.json"
        self.stop = False
        self.stamp = 0
        self.catalog_stamp = None
        self.catalog_error = None
        self.counts = {
            s: Counter(
                self.old.get("by_study", {}).get(s, {}).get("message_counts", {})
            )
            for s in STUDIES
        }
        self.latest = {
            s: self.old.get("by_study", {}).get(s, {}).get("last_data_ns")
            for s in STUDIES
        }
        self.gaps = self.old.get("gaps", 0)
        self.state = None
        self.last_confirmed = None
        self.last_data = None
        self.segments = self.old.get("sealed_segments", 0)
        self.used = 0
        self.check_disk_at = 0
        self.disk_reason = None
        self.gap_start = self.old.get("last_confirmed_ns") or time.time_ns()
        self.gap_why = "process_restart" if self.old else "startup"
        self.last_gap = None
        self.last_data = self.old.get("last_data_ns")
        folder = self.home / "segments"
        folder.mkdir(exist_ok=True)
        for f in folder.glob("*.open"):
            f.rename(f.with_suffix(".partial"))

    def log(self, doc, *, filename="gaps.jsonl"):
        with (self.home / filename).open("ab") as out:
            out.write(raw(doc) + b"\n")

    def gap(self, since, why, planned):
        if self.gap_start is not None and self.gap_why == why:
            return
        self.close_gap(since)
        self.gap_start = since
        self.gap_why = why
        self.gaps += 1
        self.log(
            dict(
                kind="gap_start",
                since_ns=since,
                detected_ns=time.time_ns(),
                reason=why,
                planned=planned,
            )
        )

    def close_gap(self, end):
        if self.gap_start is not None:
            self.last_gap = dict(
                kind="gap_end", since_ns=self.gap_start, end_ns=end, reason=self.gap_why
            )
            self.log(self.last_gap)
            self.gap_start = None
            self.gap_why = None

    def composition(self):
        path = self.root / "catalog.json"
        try:
            stat = path.stat()
            ident = (stat.st_mtime_ns, stat.st_ino, stat.st_size)
            if self.catalog_stamp == ident:
                return self.u
            new = Universe(catalog(path))
            self.catalog_stamp = ident
            self.catalog_error = None
            return new
        except FileNotFoundError:
            self.catalog_error = "missing_catalog"
            return Universe([])
        except (ValueError, KeyError, TypeError):
            self.catalog_error = "invalid_catalog"
            return Universe([])

    def guard(self):
        now = time.time()
        hold = net_hold(self.root, now)
        if hold:
            return hold
        if time.monotonic() >= self.check_disk_at:
            self.disk_reason = disk_hold(self.root)
            self.check_disk_at = time.monotonic() + 15
            self.used = allocated_bytes(self.root)
        if (
            self.seg
            and self.seg.bytes > 8_000_000
            and self.used + self.seg.bytes >= LOCAL_LIMIT - 4_000_000
        ):
            return "disk_guard"
        return self.disk_reason

    def status(self, state, force=False):
        now = time.monotonic()
        if not force and now - self.stamp < 4 and state == self.state:
            return
        self.stamp = now
        self.state = state
        by = {}
        for s in STUDIES:
            counts = self.counts[s]
            markets = sum(m["study"] == s for m in self.u.markets)
            seeded = sum(
                d.sides is not None and self.u.studies[i] == s
                for i, d in self.l.depths.items()
            )
            by[s] = dict(
                markets=markets,
                subscribed_assets=sum(self.u.studies[i] == s for i in self.subscribed)
                if self.seg
                else 0,
                seeded_markets=seeded,
                unseeded_markets=markets - seeded,
                two_sided_markets=sum(
                    bool(d.sides and all(d.sides)) and self.u.studies[i] == s
                    for i, d in self.l.depths.items()
                ),
                seeded_assets=seeded,
                trades=counts["t"],
                message_counts=dict(counts),
                last_data_ns=self.latest[s],
                last_data_utc=utc(self.latest[s]),
            )
        all_counts = sum(self.counts.values(), Counter())
        write_json(
            self.prog,
            dict(
                state=state,
                pid=os.getpid(),
                updated_utc=utc(time.time_ns()),
                source=WS,
                markets=len(self.u.markets),
                assets=len(self.u.tokens),
                seeded_assets=sum(x["seeded_assets"] for x in by.values()),
                trades=all_counts["t"],
                delta_count=all_counts["d"],
                snapshot_count=all_counts["s"],
                mirror_snapshot_count=all_counts["m"],
                last_data_ns=self.last_data,
                last_data_utc=utc(self.last_data),
                last_confirmed_ns=self.last_confirmed,
                catalog_sha256=self.u.digest,
                catalog_error=self.catalog_error,
                gaps=self.gaps,
                gap_since_ns=self.gap_start,
                gap_reason=self.gap_why,
                byte_usage_last_scan=self.used,
                bytes=self.used,
                sealed_segments=self.segments,
                segment=self.seg.path.name if self.seg else None,
                by_study=by,
                continuity_basis="observed WebSocket connection, heartbeat, snapshot and receipt clocks; no venue sequence numbers",
                trade_unit="WS last_trade_price messages, both token identities; no unique execution ID",
                depth_unit="one canonical token per market; complementary asset has observed top controls",
            ),
        )

    def close_segment(self, why, confirmed_until=None):
        if self.seg:
            self.seg.close(
                time.time_ns(),
                time.monotonic_ns(),
                confirmed_until or self.last_confirmed,
                why,
            )
            self.segments += 1
            self.seg = None

    def start_segment(self, wall, mono):
        self.seg = Segment(
            self.home, wall, mono, self.l, self.session, self.last_confirmed
        )

    def socket(self):
        with connect(
            WS,
            user_agent_header=UA,
            create_connection=ReceiptConnection,
            proxy=None,
            open_timeout=6,
            close_timeout=1,
            ping_interval=None,
            max_queue=64,
            max_size=24 << 20,
        ) as ws:
            if hold := self.guard():
                return hold
            ordered = sorted(
                range(len(self.u.ids)), key=lambda i: self.u.studies[i] != "RND2-04"
            )
            rain = sum(s == "RND2-04" for s in self.u.studies)
            first = min(rain or 128, 128)
            batches = [ordered[:first]] + [
                ordered[i : i + 128] for i in range(first, len(ordered), 128)
            ]
            self.subscribed = set()

            def subscribe(first=False):
                group = batches.pop(0)
                envelope = {"type": "market"} if first else {"operation": "subscribe"}
                ws.send(
                    json.dumps(
                        {
                            **envelope,
                            "assets_ids": [self.u.ids[i] for i in group],
                            "custom_feature_enabled": True,
                        }
                    )
                )
                self.subscribed.update(group)
                self.seg.add(["subscribe", time.time_ns(), time.monotonic_ns(), group])

            wall, mono = time.time_ns(), time.monotonic_ns()
            self.session = wall
            self.last_confirmed = None
            self.l = Ledger(self.u)
            self.start_segment(wall, mono)
            subscribe(first=True)
            self.status("awaiting_snapshots", True)
            last_rx = time.monotonic()
            ping = last_rx + 8
            last_send = last_rx
            check = last_rx
            prior_wall = wall
            prior_mono = mono
            while not self.stop:
                now = time.monotonic()
                if now >= check:
                    if hold := self.guard():
                        return hold
                    new = self.composition()
                    if new.digest != self.u.digest:
                        self.catalog_stamp = None
                        return "catalog_changed"
                    check = now + 1
                if now - last_rx > 15:
                    raise ConnectionError("no_receipts")
                if now - last_send >= 2.05:
                    if now >= ping:
                        ws.send("PING")
                        ping = now + 8
                        last_send = now
                    elif batches:
                        subscribe()
                        last_send = now
                try:
                    msg = ws.recv(timeout=0.6, decode=False)
                except TimeoutError:
                    self.seg.flush()
                    self.status("streaming" if self.l.latest else "awaiting_snapshots")
                    continue
                wall, mono = ws.receipts.get_nowait()
                if (
                    wall < prior_wall
                    or abs((wall - prior_wall) - (mono - prior_mono)) > 250_000_000
                    or (mono - prior_mono) > 15 * S
                ):
                    error = ConnectionError("receipt_clock_or_silence")
                    try:
                        self.log(
                            dict(
                                kind="receipt_clock_rejection",
                                session_ns=self.session,
                                previous_is_session_start=self.last_confirmed is None,
                                previous_wall_ns=prior_wall,
                                previous_monotonic_ns=prior_mono,
                                rejected_wall_ns=wall,
                                rejected_monotonic_ns=mono,
                            ),
                            filename="receipt-clock-rejections.jsonl",
                        )
                    except OSError as log_error:
                        raise error from log_error
                    raise error
                if (time.monotonic_ns() - mono) > 12 * S:
                    raise ConnectionError("reader_backlog")
                prior_wall, prior_mono = wall, mono
                last_rx = time.monotonic()
                if wall // ROTATE_NS != self.seg.start // ROTATE_NS:
                    self.close_segment("rotate", wall)
                    self.start_segment(wall, mono)
                if msg.lower() in (b"ping", b"pong"):
                    if msg.lower() == b"ping":
                        ws.send("PONG")
                    self.seg.add(["heartbeat", wall, mono, None])
                else:
                    events = self.u.compact(json.loads(msg))
                    self.seg.add(["frame", wall, mono, events])
                    self.l.ingest(wall, events)
                    for e in events:
                        s = self.u.studies[e[1]]
                        self.counts[s][e[0]] += 1
                        self.latest[s] = wall
                    if events:
                        self.last_data = wall
                self.close_gap(wall)
                self.last_confirmed = wall
                self.status("streaming" if self.l.latest else "awaiting_snapshots")
        return "operator_stop"

    def run(self):
        backoff = 2
        try:
            while not self.stop:
                self.u = self.composition()
                self.l = Ledger(self.u)
                why = self.guard() or (
                    ("waiting_for_catalog" if self.catalog_error else "empty_catalog")
                    if not self.u.tokens
                    else None
                )
                if why:
                    self.gap(
                        self.gap_start if self.gap_why == why else time.time_ns(),
                        why,
                        True,
                    )
                    self.status(why)
                    time.sleep(2)
                    continue
                self.status("connecting", True)
                try:
                    why = self.socket() or "connection_closed"
                    planned = True
                    backoff = 2
                except (
                    OSError,
                    TimeoutError,
                    WebSocketException,
                    ValueError,
                    TypeError,
                    KeyError,
                ) as exc:
                    code = record_http_status(self.home, exc, time.time())
                    why = (
                        f"ws_http_{code}"
                        if code
                        else (
                            f"stream_{exc.args[0]}"
                            if isinstance(exc, ConnectionError)
                            and exc.args
                            and exc.args[0]
                            in (
                                "reader_backlog",
                                "receipt_clock_or_silence",
                                "no_receipts",
                            )
                            else type(exc).__name__
                        )
                    )
                    planned = False
                    backoff = min(
                        30,
                        2
                        if self.last_confirmed
                        and time.time_ns() - self.last_confirmed < 5 * S
                        else backoff * 2,
                    )
                finally:
                    self.close_segment(why or "shutdown")
                self.gap(self.last_confirmed or time.time_ns(), why, planned)
                self.l = Ledger(self.u)
                self.status(why, True)
                if not self.stop:
                    time.sleep(backoff)
        finally:
            self.close_segment("shutdown")
            self.status("stopped", True)


def run(root=ROOT):
    dest = root / "recorder"
    dest.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (dest / "service.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        r = Runner(root)

        def stop(*unused):
            r.stop = True

        signal.signal(signal.SIGTERM, stop)
        signal.signal(signal.SIGINT, stop)
        r.run()


def arm(root=ROOT):
    home = root / "recorder"
    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    dest = home / "service.plist"
    doc = dict(
        Label=LABEL,
        ProgramArguments=[sys.executable, "-m", "latency.dated_records.service", "run"],
        WorkingDirectory=str(Path(__file__).resolve().parents[2]),
        RunAtLoad=True,
        KeepAlive=True,
        ThrottleInterval=15,
        Nice=10,
        Umask=0o077,
        StandardOutPath=str(home / "service.out"),
        StandardErrorPath=str(home / "service.err"),
    )
    dest.write_bytes(plistlib.dumps(doc))
    link = Path.home() / "Library/LaunchAgents" / (LABEL + ".plist")
    if not link.exists() and not link.is_symlink():
        link.symlink_to(dest)
    if link.resolve() != dest.resolve():
        raise RuntimeError("launchd path belongs to another job")
    domain = f"gui/{os.getuid()}"
    if subprocess.run(
        ["launchctl", "print", domain + "/" + LABEL], capture_output=True
    ).returncode:
        subprocess.run(["launchctl", "bootstrap", domain, str(dest)], check=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=("arm", "run", "status"))
    args = p.parse_args()
    if args.command == "run":
        run()
    elif args.command == "arm":
        arm()
    else:
        print(
            json.dumps(
                read(ROOT / "recorder/status.json", {"state": "not_started"}),
                ensure_ascii=False,
                indent=2,
            )
        )
