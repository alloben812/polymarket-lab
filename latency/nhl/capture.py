"""Record each public NHL match-winner subscription from the local receipt clock."""

from decimal import Decimal, InvalidOperation
import gzip
import json
from pathlib import Path
import time

from websockets.exceptions import InvalidStatus, WebSocketException
from websockets.sync.client import connect
from latency.market_capture import WS, ReceiptConnection
from latency.sources.watcher import UA, persist


def load(path, default=None):
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return default


class Tape:
    """Independent short gzip members limit the damaged tail after a power loss."""

    def __init__(self, directory):
        self.directory = directory
        self.directory.mkdir(parents=True, exist_ok=True)
        self.minute = None
        self.file = None

    def write(self, kind, stamp=None, **fields):
        ns = time.time_ns() if stamp is None else stamp
        minute = ns // 60_000_000_000
        if minute != self.minute or self.file is None:
            self.close()
            self.file = gzip.open(
                self.directory / f"{time.time_ns()}.jsonl.gz", "xt", compresslevel=1
            )
            self.minute = minute
        self.file.write(
            json.dumps(dict(kind=kind, received_ns=ns, **fields), separators=(",", ":"))
            + "\n"
        )

    def close(self):
        if self.file:
            self.file.close()
            self.file = None


def ws_winner(payload, market):
    for event in payload if isinstance(payload, list) else [payload]:
        if (
            isinstance(event, dict)
            and event.get("event_type") == "market_resolved"
            and event.get("market") == market["condition_id"]
            and event.get("winning_asset_id") in market["tokens"].values()
        ):
            return event["winning_asset_id"]


def gamma_winner(row, market):
    if (
        not row
        or str(row.get("id")) != market["market_id"]
        or row.get("conditionId") != market["condition_id"]
    ):
        return
    if not row.get("closed") or row.get("umaResolutionStatus") not in (
        None,
        "",
        "resolved",
    ):
        return

    def array(x):
        return json.loads(x) if isinstance(x, str) else x

    tokens = array(row.get("clobTokenIds"))
    prices = array(row.get("outcomePrices"))
    if (
        tokens != list(market["tokens"].values())
        or not isinstance(prices, list)
        or len(prices) != 2
    ):
        return
    try:
        result = [Decimal(str(price)) for price in prices]
    except InvalidOperation:
        return
    if set(result) == {Decimal(0), Decimal(1)}:
        return tokens[result.index(1)]


def record(market, folder: Path, stop, note_limit):
    old = load(folder / "progress.json", {})
    started_ns = old.get("started_ns") or time.time_ns()
    progress = dict(
        old, started_ns=started_ns, frames=old.get("frames", 0), gaps=old.get("gaps", 0)
    )
    tokens = list(market["tokens"].values())
    since = old.get("last_ns", (market["start_ms"] - 1_800_000) * 1_000_000)
    tape = Tape(folder / "tape")

    def gap(reason, code=None):
        tape.write("gap", since_ns=since, reason=reason, code=code)
        progress["gaps"] += 1

    def update():
        progress["checked_ms"] = time.time_ns() // 1_000_000
        persist(folder / "progress.json", progress)
        if tape.file:
            tape.file.flush()

    def finish(token, source, ns):
        # Gamma is observed by a separate thread. Keep the original HTTP receipt
        # as evidence and apply its result after every frame already drained.
        applied_ns = max(time.time_ns(), since, ns) if source == "gamma" else ns
        tape.write(
            "resolution",
            applied_ns,
            winning_asset_id=token,
            source=source,
            source_received_ns=ns,
        )
        tape.close()
        persist(
            folder / "resolution.json",
            dict(
                winning_asset_id=token,
                received_ns=applied_ns,
                source_received_ns=ns,
                source=source,
            ),
        )
        update()

    try:
        gap("start_or_resume")
        update()
        backoff = 2
        while not stop.is_set():
            try:
                with connect(
                    WS,
                    create_connection=ReceiptConnection,
                    open_timeout=6,
                    close_timeout=1,
                    ping_interval=None,
                    proxy=None,
                    max_size=16 << 20,
                    max_queue=64,
                    user_agent_header=UA,
                ) as sock:
                    sock.send(
                        json.dumps(
                            dict(
                                type="market",
                                assets_ids=tokens,
                                custom_feature_enabled=True,
                            )
                        )
                    )
                    tape.write("connect", tokens=tokens)
                    session_seen = False
                    last_rx = last_ping = last_update = time.monotonic()
                    while not stop.is_set():
                        current = time.monotonic()
                        if current - last_update >= 3:
                            update()
                            last_update = current
                            rest = load(folder / "gamma-resolution.json")
                            if rest:
                                finish(
                                    rest["winning_asset_id"],
                                    "gamma",
                                    rest["received_ns"],
                                )
                                return
                        if current - last_ping >= 5:
                            sock.send("PING")
                            last_ping = current
                        try:
                            msg = sock.recv(timeout=1, decode=False)
                        except TimeoutError:
                            if time.monotonic() - last_rx > 18:
                                raise ConnectionError("silence")
                            continue
                        wall_ns, mono_ns = sock.receipts.get_nowait()
                        if session_seen and (
                            wall_ns < since or wall_ns - since > 18_000_000_000
                        ):
                            raise ConnectionError("clock_or_transport_gap")
                        since = wall_ns
                        last_rx = time.monotonic()
                        session_seen = True
                        progress["last_ns"] = wall_ns
                        if msg in (b"PONG", b"pong", b"PING", b"ping"):
                            tape.write("heartbeat", wall_ns, monotonic_ns=mono_ns)
                            if msg.lower() == b"ping":
                                sock.send("PONG")
                        else:
                            payload = json.loads(msg)
                            tape.write(
                                "frame", wall_ns, monotonic_ns=mono_ns, payload=payload
                            )
                            progress["frames"] += 1
                            backoff = 2
                            if winner := ws_winner(payload, market):
                                finish(winner, "market_ws", wall_ns)
                                return
            except (OSError, WebSocketException, ValueError) as exc:
                code = (
                    exc.response.status_code if isinstance(exc, InvalidStatus) else None
                )
                gap(
                    str(exc) if type(exc) is ConnectionError else type(exc).__name__,
                    code,
                )
                update()
                if code in (403, 429, 451):
                    note_limit(code)
                    break
                # The public market may resolve while the stream is unavailable.
                rest = load(folder / "gamma-resolution.json")
                if rest:
                    finish(rest["winning_asset_id"], "gamma", rest["received_ns"])
                    return
                stop.wait(backoff)
                backoff = min(backoff * 2, 60)
    finally:
        if not (folder / "resolution.json").exists():
            gap("stream_paused")
        update()
        tape.close()
