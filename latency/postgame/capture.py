"""Read-only postgame tape. Run python -m latency.postgame.capture on the measurement Mac."""

import argparse
from collections import Counter, deque
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import signal
import time

import zstandard
from websockets.exceptions import WebSocketException
from websockets.sync.client import connect

from latency.dated_records.recorder import raw, utc
from latency.dated_records.service import read, record_http_status
from latency.disk_policy import RECORDER_STOP
from latency.disk_usage import allocated_bytes
from latency.market_capture import ReceiptConnection, WS, safe_events
from latency.run import DATA, write_json
from latency.tape_sweep.fetch import exclusion_until


ROOT = DATA / "postgame"
S = 10**9
ROTATE = 30 * S
MAX_RECONNECT_DELAY = 90
WIRE = frozenset(
    (
        "connected",
        "book",
        "price_change",
        "best_bid_ask",
        "last_trade_price",
        "tick_size_change",
        "market_resolved",
        "heartbeat",
    )
)
SPORTS = {"soccer", "nba", "nfl", "ncaa-football", "tennis", "dota2", "cs2"}
ID = re.compile(r"0x[0-9a-fA-F]{64}")
TRADE_ID = re.compile(
    r"(?:[0-9]{1,40}|[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12})"
)


def catalog(doc):
    if doc.get("schema_version") != 1 or not isinstance(doc.get("observed_ms"), int):
        raise ValueError("catalog schema")
    markets, tokens = {}, {}
    for m in doc["markets"]:
        pair = m["tokens"]
        cid = m["condition_id"]
        if (
            not isinstance(cid, str)
            or not ID.fullmatch(cid)
            or cid in markets
            or not isinstance(pair, list)
            or len(pair) != 2
            or pair[0] == pair[1]
            or any(
                not isinstance(t, str)
                or not re.fullmatch("[0-9]{1,78}", t)
                or not 0 < int(t) < 2**256
                or t in tokens
                for t in pair
            )
            or m["sport"] not in SPORTS
        ):
            raise ValueError("catalog identity")
        confirmed = m.get("winning_asset_id") or m.get("winner_token")
        if confirmed is not None and (
            confirmed not in pair or m.get("closed") is not True
        ):
            raise ValueError("catalog settlement")
        row = {
            k: m.get(k)
            for k in (
                "condition_id",
                "tokens",
                "outcomes",
                "sport",
                "family",
                "event_id",
                "event_slug",
                "slug",
                "tick_size",
                "min_order_size",
                "closed",
                "closed_ms",
                "active",
                "recordable",
                "eligible",
                "earliest_event_ms",
                "metadata_stale",
            )
        }
        row["watch_from_ms"] = m.get("watch_from_ms") or (
            m["earliest_event_ms"] - 900_000 if m.get("earliest_event_ms") else None
        )
        row.update(
            game_start_ms=m["start_ms"], start_ms=m["start_ms"], winner_token=confirmed
        )
        markets[cid] = row
        tokens.update({t: {"condition_id": cid} for t in pair})
    return markets, tokens


def normalized(payload, tokens):
    """Receive clocks are added to each event by the segment reader; sibling rows stay ordered."""
    for msg in payload if isinstance(payload, list) else [payload]:
        if not isinstance(msg, dict):
            raise ValueError("non-object WS event")
        if msg.get("event_type") == "market_resolved":
            cid = msg.get("market")
            winner = msg.get("winning_asset_id")
            if winner in tokens and tokens[winner]["condition_id"] == cid:
                ts = msg.get("timestamp")
                yield dict(
                    kind="market_resolved",
                    condition_id=cid,
                    winning_asset_id=winner,
                    winner_token=winner,
                    venue_ms=int(ts) if str(ts).isdigit() else None,
                )
            continue
        for event in safe_events(msg, tokens):
            kind = event.pop("event_type")
            ts = event.pop("timestamp", None)
            if ts is not None and not ts.isdigit():
                raise ValueError("noninteger venue clock")
            asset = event["asset_id"]
            base = dict(
                kind=kind,
                condition_id=tokens[asset]["condition_id"],
                asset_id=asset,
                venue_ms=int(ts) if ts else None,
            )
            if kind == "price_change":
                for level in event["price_changes"]:
                    yield {**base, **level}
            elif kind == "book":
                for side in ("bids", "asks"):
                    levels = [[v["price"], v["size"]] for v in event[side]]
                    if len({v[0] for v in levels}) != len(levels):
                        raise ValueError("duplicate snapshot level")
                    event[side] = levels
                yield {**base, **event}
            else:
                if kind == "last_trade_price":
                    for key, pattern in (
                        ("transaction_hash", ID),
                        ("trade_id", TRADE_ID),
                    ):
                        value = msg.get(key)
                        if value is not None and pattern.fullmatch(str(value)):
                            event[key] = sha256(str(value).lower().encode()).hexdigest()
                yield {**base, **event}


class Segment:
    """The digest and record count seal a sequence of complete application-receipt frames."""

    def __init__(self, folder, start):
        folder.mkdir(exist_ok=True, parents=True)
        self.start = start
        self.path = folder / f"{start:020d}.jsonl.zst"
        if self.path.exists():
            raise FileExistsError("sealed tape name already in use")
        self.partial = Path(str(self.path) + ".open")
        self.file = self.partial.open("xb")
        self.out = zstandard.ZstdCompressor(level=3, write_checksum=True).stream_writer(
            self.file, closefd=False
        )
        self.digest = sha256()
        self.n = 0
        self.frames = 0
        self.out.write(raw({"schema": 1, "source": WS, "start_ns": start}) + b"\n")

    def put(self, ns, mono, rows, *, rotate=True):
        line = raw([ns, mono, rows]) + b"\n"
        self.out.write(line)
        self.digest.update(line)
        self.n += len(rows)
        self.frames += 1

    def seal(self):
        self.out.write(
            raw(dict(sha256=self.digest.hexdigest(), events=self.n, frames=self.frames))
            + b"\n"
        )
        self.out.close()
        self.file.flush()
        os.fsync(self.file.fileno())
        self.file.close()
        os.replace(self.partial, self.path)


def compressed_lines(path):
    """Consume the zstd checksum and reject a truncated trailer, even after the last JSON line."""
    decompressor = zstandard.ZstdDecompressor().decompressobj()
    pending = b""
    with path.open("rb") as f:
        while chunk := f.read(32768):
            if decompressor.eof:
                raise ValueError("bytes after compressed frame")
            data = pending + decompressor.decompress(chunk)
            lines = data.split(b"\n")
            pending = lines.pop()
            for line in lines:
                yield line + b"\n"
    if not decompressor.eof or decompressor.unused_data or pending:
        raise ValueError("truncated or trailing zstd frame")


def parse_segment(path):
    digest = sha256()
    count = frames = 0
    footer = None
    lines = compressed_lines(path)
    head = json.loads(next(lines, b"null"))
    if (
        not isinstance(head, dict)
        or head.get("schema") != 1
        or head.get("source") != WS
        or head.get("start_ns") != int(path.name.split(".")[0])
    ):
        raise ValueError("segment header mismatch")
    for line in lines:
        if footer is not None:
            raise ValueError("data after segment footer")
        frame = json.loads(line)
        if isinstance(frame, dict):
            footer = frame
            continue
        ns, mono, rows = frame
        digest.update(line)
        for e in rows:
            count += 1
            yield {**e, "recv_ns": ns, "monotonic_ns": mono, "frame_index": frames}
        frames += 1
    if footer != dict(sha256=digest.hexdigest(), events=count, frames=frames):
        raise ValueError("missing or mismatched segment footer")


def read_segment(path):
    """Consumers commit after the iterator exhausts and verifies the receipt digest."""
    path = Path(path)
    if not path.name.endswith(".jsonl.zst"):
        raise ValueError("only sealed segments")
    yield from parse_segment(path)


def sealed_cursors(paths):
    """Find the last persisted row and independent wire boundary, including legacy files."""
    last_row = None
    for path in reversed(paths):
        tail = last_wire = None
        for row in read_segment(path):
            tail = row["recv_ns"]
            if row["kind"] in WIRE:
                last_wire = tail
        if last_row is None:
            last_row = tail
        if last_wire is not None:
            return last_row, last_wire
    return last_row, None


def gap_audit(paths):
    """Find legacy controls that could have advanced timers past durable wire coverage."""
    trailing = []
    suspicious = []
    wire = None
    active = False
    count = 0
    for path in paths:
        for index, row in enumerate(read_segment(path)):
            kind, stamp = row["kind"], row["recv_ns"]
            if kind in WIRE:
                wire = stamp
                active = True
                trailing.clear()
            elif kind == "gap" and not row.get("condition_id"):
                count += 1
                if active and trailing:
                    # A historic restart may report the last LOCAL row in since_ns.
                    # The wire receipt has precedence for this diagnostic.
                    since = (
                        min(wire, row["since_ns"])
                        if row.get("since_ns") is not None
                        else wire
                    )
                    affected = [r for r in trailing if r["recv_ns"] > since]
                    if affected:
                        suspicious.append(
                            dict(
                                file=path.name,
                                row=index,
                                reason=row.get("reason"),
                                last_wire_ns=wire,
                                since_ns=row.get("since_ns"),
                                detected_ns=row.get("detected_ns", stamp),
                                local_rows=affected,
                            )
                        )
                active = False
                trailing.clear()
            elif active:
                trailing.append(
                    dict(file=path.name, row=index, kind=kind, recv_ns=stamp)
                )
    return dict(
        segments=len(paths),
        global_gaps=count,
        suspect_count=len(suspicious),
        suspect_gaps=suspicious,
        last_wire_ns=wire,
    )


class Recorder:
    def __init__(self, root):
        self.root = root
        self.folder = root / "segments"
        self.folder.mkdir(exist_ok=True, parents=True)
        self.old = read(root / "capture-status.json", {})
        self.partial = []
        # A process can stop between closing/fsync and renaming. Recover that
        # complete segment; retain interrupted streams separately and mark a gap.
        for f in sorted(self.folder.glob("*.open")):
            try:
                for _ in parse_segment(f):
                    pass
            except (ValueError, zstandard.ZstdError):
                partial = f.with_suffix(".partial")
                f.rename(partial)
                self.partial.append(partial.name)
            else:
                f.rename(f.with_suffix(""))
        sealed = sorted(self.folder.glob("*.jsonl.zst"))
        self.last_sealed, self.durable_wire = sealed_cursors(sealed)
        self.seg = None
        self.segment_wire = None
        self.last_event = self.last_sealed
        self.confirmed = self.confirmed_mono = None
        self.first_wire_mono = None
        self.first_book = self.old.get("first_book_ns")
        self.last_book = self.old.get("last_book_ns")
        self.first_pair = self.old.get("first_seeded_pair_ns")
        self.last_data = self.old.get("last_data_ns")
        self.counts = Counter(self.old.get("events", {}))
        self.markets = {}
        self.known_tokens = {}
        self.active = {}
        self.seeded = set()
        self.subscribed = set()
        self.pending = deque()
        self.stat = None
        self.pressure = None
        self.bytes_used = None
        self.last_disk = 0
        self.last_status = 0
        self.source_ms = None
        self.stop = False
        self.gap_open = True
        self.gap_start = self.durable_wire
        self.segment_count = len(sealed)
        self.state = ""
        self.last_gap = self.old.get("last_gap")

    def status(self, state, force=False):
        now = time.monotonic()
        if not force and self.state == state and now - self.last_status < 4:
            return
        self.last_status, self.state = now, state
        pairs = sum(
            all(t in self.seeded for t in m["tokens"]) for m in self.active.values()
        )
        write_json(
            self.root / "capture-status.json",
            dict(
                state=state,
                pid=os.getpid(),
                updated_utc=utc(time.time_ns()),
                source=WS,
                active_markets=len(self.active),
                subscribed_assets=len(self.subscribed),
                seeded_assets=len(self.seeded & self.subscribed),
                seeded_markets=pairs,
                events=dict(self.counts),
                first_book_ns=self.first_book,
                last_book_ns=self.last_book,
                first_seeded_pair_ns=self.first_pair,
                last_data_ns=self.last_data,
                last_data_utc=utc(self.last_data),
                last_confirmed_ns=self.confirmed,
                last_sealed_ns=self.last_sealed,
                last_sealed_wire_ns=self.durable_wire,
                gap_order_version=2,
                sealed_segments=self.segment_count,
                open_segment=self.seg.path.name if self.seg else None,
                gap_since_ns=self.gap_start if self.gap_open else None,
                last_gap=self.last_gap,
                recovered_partial_files=self.partial,
                catalog_observed_ms=self.source_ms,
                shared_data_bytes=self.bytes_used,
                shared_stop_bytes=RECORDER_STOP,
            ),
        )

    def put(self, ns, mono, rows, *, rotate=True):
        if not rows:
            return
        if self.last_event is not None and ns < self.last_event:
            raise ValueError("nonmonotonic local receipt clock")
        if rotate and self.seg and ns // ROTATE != self.seg.start // ROTATE:
            self.seal()
        if self.seg is None:
            self.seg = Segment(self.folder, ns)
        self.seg.put(ns, mono, rows)
        if any(r["kind"] in WIRE for r in rows):
            self.segment_wire = ns
        self.last_event = ns
        self.counts.update(e["kind"] for e in rows)

    def seal(self):
        if self.seg:
            self.seg.seal()
            self.last_sealed = self.last_event
            if self.segment_wire is not None:
                self.durable_wire = self.segment_wire
            self.segment_wire = None
            self.segment_count += 1
            self.seg = None

    def control(self, *rows):
        if rows:
            self.pending.append((time.time_ns(), time.monotonic_ns(), list(rows)))

    def put_control(self, ns, mono, rows, *, rotate=True):
        # A wall-clock step during a gap can put a control before immutable tape.
        # Record the physical control clock separately. Market receipts are never retimed.
        if self.last_event is not None and (
            ns < self.last_event or ns == self.last_event and self.seg is None
        ):
            if not self.gap_open:
                raise ConnectionError("receipt_clock_or_silence")
            rows = [dict(r, control_observed_ns=ns) for r in rows]
            ns = self.last_event + int(self.seg is None)
        self.put(ns, mono, rows, rotate=rotate)

    def flush_controls(self, until, *, rotate=True):
        while self.pending and self.pending[0][0] <= until:
            self.put_control(*self.pending[0], rotate=rotate)
            self.pending.popleft()

    def received(self, ns, mono, rows):
        # Publish earlier local controls together with the real frame that proves
        # their interval. A crash during rotation cannot expose an unverified tail.
        if self.seg and ns // ROTATE != self.seg.start // ROTATE:
            self.seal()
        self.flush_controls(ns, rotate=False)
        if self.gap_open:
            rows.insert(0, dict(kind="connected", since_ns=self.gap_start, until_ns=ns))
            self.first_wire_mono = mono
            self.gap_open = False
            self.gap_start = None
        if not rows:
            rows = [dict(kind="heartbeat", source="ws_data_frame_no_tracked_events")]
        self.put(ns, mono, rows, rotate=False)
        self.confirmed, self.confirmed_mono = ns, mono

    def refresh(self):
        path = self.root / "catalog.json"
        if not path.exists():
            return
        st = path.stat()
        signature = (st.st_ino, st.st_mtime_ns, st.st_size)
        if signature == self.stat:
            self.update_active()
            return
        doc = json.loads(path.read_bytes())
        markets, tokens = catalog(doc)
        for t, identity in tokens.items():
            if t in self.known_tokens and identity != self.known_tokens[t]:
                raise ValueError("token remapped")
        self.known_tokens.update(tokens)
        rows = []
        by_cid = {m["condition_id"]: m for m in doc["markets"]}
        for cid, m in markets.items():
            if self.markets.get(cid) == m:
                continue
            observed = by_cid[cid].get("observed_ms") or doc["observed_ms"]
            rows.append(dict(kind="market", **m, source_received_ms=observed))
            if m["closed"] is True:
                rows.append(
                    dict(
                        kind="settlement",
                        condition_id=cid,
                        winner_token=m["winner_token"],
                        winning_asset_id=m["winner_token"],
                        closed_ms=m["closed_ms"],
                        source_received_ms=observed,
                    )
                )
        self.control(*rows)
        self.markets = markets
        self.update_active()
        self.source_ms = doc["observed_ms"]
        self.stat = signature

    def update_active(self):
        ms = time.time_ns() // 1_000_000
        self.active = {
            cid: m
            for cid, m in self.markets.items()
            if not m["closed"]
            and (
                m["recordable"] is True
                or (
                    m["eligible"]
                    and not m.get("metadata_stale")
                    and m["watch_from_ms"] is not None
                    and ms >= m["watch_from_ms"]
                )
            )
        }

    def guard(self):
        now = time.time()
        if self.last_event is not None and time.time_ns() < self.last_event:
            return "receipt_clock_or_silence"
        if (self.root / "STOP").exists():
            return "operator_stop"
        if exclusion_until(now, safety=65):
            return "protected_macro_window"
        for policy in (
            self.root / "ws-policy.json",
            DATA / "dated-records/recorder/ws-policy.json",
            DATA / "forward-paper/market.refused",
        ):
            p = read(policy, {})
            if p.get("refused") or p.get("status") in (403, 451):
                return "ws_host_refused"
            until = max(
                p.get("until", 0),
                p.get("ts_ms", 0) / 1000 + 90 if p.get("status") == 429 else 0,
            )
            if until > now:
                return "rate_pause"
        if time.monotonic() - self.last_disk >= 30 or self.bytes_used is None:
            self.last_disk = time.monotonic()
            self.bytes_used = allocated_bytes(DATA)
            self.pressure = (
                self.bytes_used >= RECORDER_STOP
                or shutil.disk_usage(self.root).free < 2_000_000_000
            )
        if self.pressure:
            return "disk_guard"

    def end_session(self, reason, retry_delay_s=None):
        detected, detected_mono = time.time_ns(), time.monotonic_ns()
        since = self.confirmed if self.confirmed is not None else self.gap_start
        self.last_gap = dict(
            reason=reason,
            since_ns=since,
            detected_ns=detected,
            detected_monotonic_ns=detected_mono,
        )
        if retry_delay_s is not None:
            self.last_gap["planned_retry_delay_s"] = retry_delay_s
        gap = dict(kind="gap", **self.last_gap)
        self.gap_open = True
        if self.confirmed is not None:
            # The marker is ordered at the last proven wire receipt. The distinct
            # detection time is retained even when the pending controls cross it.
            self.put(self.confirmed, self.confirmed_mono, [gap])
            self.flush_controls(float("inf"))
        else:
            # Startup/retry is already censored; no seeded market has coverage.
            self.flush_controls(float("inf"))
            self.put_control(detected, detected_mono, [gap])
        self.gap_start = since
        self.confirmed = self.confirmed_mono = None
        self.first_wire_mono = None
        self.seal()
        self.subscribed.clear()
        self.seeded.clear()

    def run_socket(self):
        self.confirmed = self.confirmed_mono = None
        with connect(
            WS,
            user_agent_header="research-probe/1.0",
            create_connection=ReceiptConnection,
            proxy=None,
            open_timeout=6,
            close_timeout=1,
            ping_interval=None,
            max_size=24 << 20,
            max_queue=64,
        ) as ws:
            last_rx = last_check = last_ping = time.monotonic()
            last_send = 0
            previous = None
            started = False
            while not self.stop:
                now = time.monotonic()
                if now - last_check >= 0.5 or not started:
                    if hold := self.guard():
                        return hold
                    self.refresh()
                    last_check = now
                if not self.active:
                    return "no_recordable_markets"
                if now - last_rx > 15:
                    raise ConnectionError("no_receipts")
                if now - last_send >= 2.05:
                    wanted = {t for m in self.active.values() for t in m["tokens"]}
                    removed = sorted(self.subscribed - wanted)
                    added = [
                        t
                        for m in self.active.values()
                        for t in m["tokens"]
                        if t not in self.subscribed
                    ]
                    if now - last_ping >= 8:
                        ws.send("PING")
                        last_ping = last_send = now
                    elif removed or added:
                        group = (removed or added)[:128]
                        operation = "unsubscribe" if removed else "subscribe"
                        env = (
                            {"operation": operation} if started else {"type": "market"}
                        )
                        ws.send(
                            json.dumps(
                                {
                                    **env,
                                    "assets_ids": group,
                                    "custom_feature_enabled": True,
                                }
                            )
                        )
                        started = True
                        self.control(
                            dict(kind="subscription", operation=operation, assets=group)
                        )
                        if removed:
                            for cid in sorted(
                                {self.known_tokens[t]["condition_id"] for t in group}
                            ):
                                self.control(
                                    dict(
                                        kind="gap",
                                        condition_id=cid,
                                        since_ns=time.time_ns(),
                                        reason="catalog_unsubscribe",
                                    )
                                )
                            self.subscribed.difference_update(group)
                            self.seeded.difference_update(group)
                        else:
                            self.subscribed.update(group)
                        last_send = now
                try:
                    msg = ws.recv(timeout=0.5, decode=False)
                except TimeoutError:
                    self.status("streaming" if self.seeded else "awaiting_snapshots")
                    continue
                ns, mono = ws.receipts.get_nowait()
                if previous and (
                    ns < previous[0]
                    or mono - previous[1] > 15 * S
                    or abs((ns - previous[0]) - (mono - previous[1])) > 250_000_000
                ):
                    raise ConnectionError("receipt_clock_or_silence")
                if time.monotonic_ns() - mono > 12 * S:
                    raise ConnectionError("reader_backlog")
                previous = (ns, mono)
                if msg.lower() in (b"ping", b"pong"):
                    rows = [dict(kind="heartbeat")]
                else:
                    rows = list(normalized(json.loads(msg), self.known_tokens))
                self.received(ns, mono, rows)
                if any(e["kind"] not in ("connected", "heartbeat") for e in rows):
                    self.last_data = ns
                for e in rows:
                    if e["kind"] == "book":
                        self.first_book = self.first_book or ns
                        self.last_book = ns
                        self.seeded.add(e["asset_id"])
                        cid = e["condition_id"]
                        if (
                            self.first_pair is None
                            and cid in self.active
                            and all(
                                t in self.seeded for t in self.active[cid]["tokens"]
                            )
                        ):
                            self.first_pair = ns
                last_rx = time.monotonic()
                self.status("streaming" if self.seeded else "awaiting_snapshots")
            return "shutdown"

    def serve(self):
        while self.last_sealed is not None and time.time_ns() <= self.last_sealed:
            self.status("clock_behind_sealed_tape")
            if self.stop:
                return
            time.sleep(1)
        since = self.durable_wire
        self.control(
            dict(
                kind="gap",
                since_ns=since,
                reason="process_restart"
                if self.last_sealed is not None or self.partial
                else "startup",
            )
        )
        self.flush_controls(float("inf"))
        self.seal()
        backoff = 2
        while not self.stop:
            try:
                self.refresh()
                reason = self.guard() or (
                    "no_recordable_markets" if not self.active else None
                )
                if reason:
                    self.flush_controls(float("inf"))
                    self.seal()
                    self.status(reason)
                    time.sleep(2)
                    continue
                self.status("connecting", True)
                reason = self.run_socket() or "disconnected"
                backoff = 2
            except (
                OSError,
                WebSocketException,
                ValueError,
                TypeError,
                KeyError,
                ConnectionError,
            ) as exc:
                code = record_http_status(self.root, exc, time.time())
                reason = f"ws_http_{code}" if code else type(exc).__name__
                if (
                    isinstance(exc, ConnectionError)
                    and exc.args
                    and exc.args[0]
                    in ("no_receipts", "receipt_clock_or_silence", "reader_backlog")
                ):
                    reason = exc.args[0]
                # A sustained stream starts a new failure sequence. Time spent
                # waiting for a connection or a retry is outside wire coverage.
                if (
                    self.first_wire_mono is not None
                    and self.confirmed_mono is not None
                    and self.confirmed_mono - self.first_wire_mono
                    >= MAX_RECONNECT_DELAY * S
                ):
                    backoff = 2
                backoff = min(MAX_RECONNECT_DELAY, backoff * 2)
            self.end_session(reason, retry_delay_s=None if self.stop else backoff)
            self.status(reason, True)
            if not self.stop:
                time.sleep(backoff)
        self.status("stopped", True)


def main(root=ROOT):
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (root / "capture.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        runner = Recorder(root)

        def stop(*unused):
            runner.stop = True

        signal.signal(signal.SIGTERM, stop)
        signal.signal(signal.SIGINT, stop)
        try:
            runner.serve()
        finally:
            runner.seal()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--audit-gaps",
        action="store_true",
        help="read sealed files and report possibly exposed timer intervals",
    )
    if parser.parse_args().audit_gaps:
        print(
            json.dumps(
                gap_audit(sorted((ROOT / "segments").glob("*.jsonl.zst"))), indent=2
            )
        )
    else:
        main()
