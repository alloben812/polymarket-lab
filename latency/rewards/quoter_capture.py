"""Continue public books and trades after the fixed C-12 campaign, for C-13 only."""

import argparse
import fcntl
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import time

from latency.run import write_json

from . import capture, service, trades

ROOT = capture.ROOT
LABEL = "lab.polymarket.rewards-quoter-capture"


def schedule(root):
    base = service.load(root / "campaign.json", {})
    plan = service.load(root / "quoter" / "campaign.json", {})
    boundary = base.get("end_minute")
    if boundary is None or not plan:
        return boundary, None, None
    start = max(boundary, plan["start_minute"])
    return boundary, start, plan.get("end_minute")


def pause_reason(root, tick, *, trades_only=False):
    if (root / "quoter" / "STOP").exists():
        return "operator_stop"
    if (root / "refused.json").exists():
        return "book_refused"
    boundary, start, end = schedule(root)
    if boundary is None or start is None:
        return "waiting_for_campaign"
    if tick < start:
        return "waiting_for_boundary"
    if not trades_only and end is not None and tick >= end:
        return "campaign_ended"
    return None


class QuoterClient(capture.Client):
    def __init__(self, root):
        super().__init__(on_refusal=lambda e: service.respect_refusal(root, e))
        self.root = root

    def request(self, stage, deadline, **kwargs):
        tick = int(time.time() // 60)
        why = pause_reason(self.root, tick)
        if why:
            raise capture.Failure(stage, why)
        return super().request(stage, deadline, **kwargs)


def trade_pass(root, now=None):
    # An orphaned worker can outlive a recorder restart. Serialize its cursor as
    # well as the transport lock shared with C-12, so progress can only advance.
    with (root / "quoter" / "capture-trade.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        _trade_pass(root, time.time() if now is None else now)


def _trade_pass(root, now):
    tick = int(now // 60)
    if pause_reason(root, tick, trades_only=True) or service.exclusion_until(
        now, safety=35
    ):
        return
    stage = root / "quoter"
    state = stage / "capture-trades.json"
    cursor = service.load(state, {})
    boundary, first, end = schedule(root)
    # Let C-12 finish collecting its own closed interval. Its reporter may still be
    # publishing asynchronously; all 1440 immutable print seals constitute the hand-off.
    if (root / "trades" / "refused.json").exists():
        if cursor.get("state") != "trade_refused":
            write_json(state, {**cursor, "state": "trade_refused", "at": now})
        return
    if not cursor.get("c12_trade_handoff"):
        base = service.load(root / "campaign.json", {})
        if not all(
            trades.slot_path(root, i).exists()
            for i in range(base["start_minute"], boundary)
        ):
            write_json(state, {"state": "waiting_for_c12_trades", "at": now})
            return
    first = max(first, cursor.get("next_minute", first))
    stop = min(tick, end) if end is not None else tick
    # Only read trade intervals after the matching book slot has a receipt, even if
    # that receipt records a gap. It determines which anonymous token prints to retain.
    latest = service.load(stage / "capture-cursor.json", {}).get(
        "last_processed_minute", first - 1
    )
    stop = min(stop, latest + 1)

    def permitted():
        return pause_reason(root, int(time.time() // 60), trades_only=True) is None

    detail = stage / "capture-trade-detail.json"
    if first < stop:
        trades.run(
            root=root, slot_range=(first, stop), permitted=permitted, status_path=detail
        )
    while first < stop and trades.slot_path(root, first).exists():
        first += 1
    write_json(
        state,
        dict(
            state="trade_refused"
            if (root / "trades" / "refused.json").exists()
            else "observing",
            c12_trade_handoff=True,
            next_minute=first,
            through_exclusive=stop,
            at=now,
        ),
    )


def maybe_trades(root, proc):
    if (proc is None or proc.poll() is not None) and not service.exclusion_until(
        time.time(), safety=35
    ):
        with (root / "quoter" / "capture-trades.log").open("ab") as log:
            return subprocess.Popen(
                [sys.executable, "-m", "latency.rewards.quoter_capture", "trades"],
                cwd=root.parents[2],
                stdout=log,
                stderr=log,
                start_new_session=True,
            )
    return proc


def cycle(root, client, proc):
    now = time.time()
    current = int(now // 60)
    stage = root / "quoter"
    boundary, start, end = schedule(root)
    reason = pause_reason(root, current)
    status = stage / "capture-status.json"

    def show(state, **more):
        # Keep the timestamp of the latest change while waiting, without an idle heartbeat write.
        details = dict(
            state=state,
            label=LABEL,
            c12_end_minute=boundary,
            start_minute=start,
            end_minute=end,
            requests_this_process=client.requests,
            **more,
        )
        old = service.load(status, {})
        if details != {k: v for k, v in old.items() if k != "updated_utc_s"}:
            write_json(status, {**details, "updated_utc_s": time.time()})

    if reason and reason != "campaign_ended":
        show(reason)
        if reason == "waiting_for_boundary":
            return min(30, max(0, start * 60 - now)), proc
        return 15, proc
    cursor = stage / "capture-cursor.json"
    prev = service.load(cursor, {}).get("last_processed_minute", start - 1)
    tick = max(start, prev + 1)
    if end is not None and tick >= end:
        trade = service.load(stage / "capture-trades.json", {})
        if (
            trade.get("next_minute", start) < end
            and trade.get("state") != "trade_refused"
        ):
            show("books_finished_waiting_for_trades", last_processed_minute=prev)
            return 45, maybe_trades(root, proc)
        show("campaign_ended", last_processed_minute=prev)
        return 60, proc
    if tick > current:
        return min(2, max(0, tick * 60 - now)), proc
    receipt = root / "slots" / f"{tick}.json"
    rate = service.load(root / "rate.json", {})
    client.gap = rate.get("gap", capture.DEFAULT_GAP)
    show(
        "recovering" if tick < current else "capturing",
        minute=tick,
        last_processed_minute=prev,
    )
    saved = service.load(receipt, None)
    if saved is None:
        saved = service.observe(client, root, tick, now, rate)
        receipt.parent.mkdir(exist_ok=True)
        write_json(receipt, saved)
    if saved["minute"] != tick:
        raise ValueError("shared slot receipt does not match UTC minute")
    write_json(cursor, {"last_processed_minute": tick})
    show("recording", last_processed_minute=tick, last=saved)
    # The fixed C-12 coverage log, reports, and process status remain scoped to C-12.
    if tick == current:
        proc = maybe_trades(root, proc)
    return 0, proc


def run(root=ROOT):
    stage = root / "quoter"
    stage.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (stage / "capture.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        client = QuoterClient(root)
        process = None
        while True:
            delay, process = cycle(root, client, process)
            time.sleep(delay)


def arm(root=ROOT):
    stage = root / "quoter"
    stage.mkdir(parents=True, exist_ok=True, mode=0o700)
    plist = stage / "capture.plist"
    descriptor = dict(
        Label=LABEL,
        ProgramArguments=[
            sys.executable,
            "-m",
            "latency.rewards.quoter_capture",
            "run",
        ],
        WorkingDirectory=str(root.parents[2]),
        RunAtLoad=True,
        KeepAlive={"SuccessfulExit": False},
        ThrottleInterval=30,
        Umask=0o077,
        StandardOutPath=str(stage / "capture.out"),
        StandardErrorPath=str(stage / "capture.err"),
    )
    plist.write_bytes(plistlib.dumps(descriptor))
    login = Path.home() / "Library" / "LaunchAgents" / (LABEL + ".plist")
    login.parent.mkdir(parents=True, exist_ok=True)
    if not login.is_symlink() and not login.exists():
        login.symlink_to(plist)
    if login.resolve() != plist.resolve():
        raise ValueError("launch agent has different target")
    domain = f"gui/{os.getuid()}"
    if subprocess.run(
        ["launchctl", "print", domain + "/" + LABEL], capture_output=True
    ).returncode:
        subprocess.run(["launchctl", "bootstrap", domain, str(plist)], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["arm", "run", "trades", "status"])
    action = parser.parse_args().action
    if action == "arm":
        arm()
    elif action == "run":
        run()
    elif action == "trades":
        trade_pass(ROOT)
    else:
        print(
            json.dumps(
                service.load(
                    ROOT / "quoter" / "capture-status.json", {"state": "not_started"}
                ),
                indent=2,
            )
        )
