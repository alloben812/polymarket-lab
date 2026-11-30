"""Maintain the 1,440 real UTC slots. Record omissions and recover sealed files."""

import argparse
import fcntl
import json
import os
import plistlib
import shutil
import subprocess
import sys
import time
from pathlib import Path

from latency.disk_policy import RECORDER_STOP
from latency.forward_paper.legacy import bytes_used
from latency.run import write_json
from latency.tape_sweep.fetch import exclusion_until

from . import capture

LABEL = "lab.polymarket.rewards"
ROOT = capture.ROOT


def load(path, default):
    return json.loads(path.read_bytes()) if path.exists() else default


def respect_refusal(root, failure):
    if failure.reason in ("http_401", "http_403"):
        write_json(
            root / "refused.json",
            dict(stage=failure.stage, reason=failure.reason, at=time.time()),
        )
    elif failure.reason == "http_429":
        p = root / "rate.json"
        previous = load(p, {})
        # Persist at receipt so that a crash cannot reset the embargo.
        write_json(
            p,
            dict(
                until=max(
                    previous.get("until", 0), time.time() + max(90, failure.retry)
                ),
                gap=min(30, previous.get("gap", capture.DEFAULT_GAP) * 2),
            ),
        )


def sealed(path, tick):
    last = None
    with capture.records(path) as rows:
        for row in rows:
            last = row
    if not last or last.pop("type") != "end" or last["minute"] != tick:
        raise ValueError("sealed minute lacks matching end record")
    return {**last, "bytes": path.stat().st_size}


def observe(client, root, tick, now, rate):
    path = root / "minutes" / f"{tick}.jsonl.zst"
    if path.exists():
        return sealed(path, tick)
    if tick < int(now // 60):
        why = "unobserved_slot"
    elif now < rate.get("until", 0):
        why = "rate_limited"
    elif exclusion_until(now, safety=10):
        why = "protected_macro_window"
    elif bytes_used() >= RECORDER_STOP or shutil.disk_usage(root).free < 2_000_000_000:
        why = "disk_guard"
    else:
        return capture.capture(client, tick, root)
    return dict(minute=tick, complete=False, reason=why)


def record_slot(root, info):
    # Individual receipts are authoritative. The append-only convenience log is deduplicated on recovery.
    store = root / "slots" / f"{info['minute']}.json"
    store.parent.mkdir(exist_ok=True)
    if not store.exists():
        with (root / "coverage.jsonl").open("a+") as f:
            f.seek(0)
            exists = any(
                json.loads(line)["minute"] == info["minute"]
                for line in f
                if line.strip()
            )
            if not exists:
                f.write(json.dumps(info, separators=(",", ":")) + "\n")
        write_json(store, info)


def maintain(root=ROOT):
    from . import trades

    now = time.time()
    if exclusion_until(now, safety=70):
        return
    with (root / "maintenance.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        plan = load(root / "campaign.json", {})
        if not plan:
            return
        saved = load(root / "status.json", {})
        for hours in (2, 24):
            start = plan["start_minute"]
            end = start + hours * 60
            if now < end * 60 or saved.get("last_processed_minute", 0) < end - 1:
                continue
            marker = root / f"report-{hours}h-status.json"
            prior = load(marker, {})
            missing = sum(
                not trades.slot_path(root, t).exists() for t in range(start, end)
            )
            # Publish at due time with exact missing slots, then once more after the public feed catches up.
            if prior.get("ok") and (
                prior.get("missing_trade_minutes") == 0 or missing > 0
            ):
                continue
            if exclusion_until(time.time(), safety=70):
                return
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "latency.rewards.protocol_report",
                    "--hours",
                    str(hours),
                ],
                cwd=root.parents[2],
                check=False,
            )
            write_json(
                marker,
                dict(
                    ok=result.returncode == 0,
                    hours=hours,
                    missing_trade_minutes=missing,
                    returncode=result.returncode,
                    at=time.time(),
                ),
            )


def launch_worker(process, root, *, offline):
    if (process is not None and process.poll() is None) or exclusion_until(
        time.time(), safety=70
    ):
        return process
    if offline:
        # This process never enters a network queue. A long Data API cooldown or fetch
        # already in progress must not delay reporting sealed books and available prints.
        command = [sys.executable, "-m", "latency.rewards.service", "maintain"]
        logfile = "maintenance.log"
    else:
        command = [sys.executable, "-m", "latency.rewards.trades"]
        logfile = "trades.log"
    with (root / logfile).open("ab") as out:
        return subprocess.Popen(
            command,
            cwd=root.parents[2],
            stdout=out,
            stderr=out,
            start_new_session=True,
        )


def run(root=ROOT):
    root.mkdir(parents=True, exist_ok=True)
    root.chmod(0o700)
    with (root / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        path = root / "campaign.json"
        if not path.exists():
            first = int(time.time() // 60) + 1
            write_json(path, dict(start_minute=first, end_minute=first + 1440))
        plan = load(path, {})
        state = root / "status.json"
        saved = load(state, {})
        if saved.get("state") == "completed":
            return
        client = capture.Client(on_refusal=lambda err: respect_refusal(root, err))
        offline_worker = None
        trade_worker = None
        tick = max(
            plan["start_minute"],
            saved.get("last_processed_minute", plan["start_minute"] - 1) + 1,
        )
        if not (root / "rate.json").exists() and saved.get("retry_at"):
            write_json(
                root / "rate.json",
                dict(until=saved["retry_at"], gap=saved["request_gap_seconds"]),
            )
        while tick < plan["end_minute"]:
            if (root / "refused.json").exists() or saved.get("state") == "refused":
                write_json(state, {**saved, **plan, "state": "refused"})
                return
            now = time.time()
            left = tick * 60 - now
            if left > 0:
                if not state.exists():
                    write_json(state, dict(state="waiting", **plan))
                time.sleep(min(left, 2))
                continue
            if tick == plan["start_minute"] + 120:
                offline_worker = launch_worker(offline_worker, root, offline=True)
            rate = load(root / "rate.json", {})
            client.gap = rate.get("gap", capture.DEFAULT_GAP)
            write_json(
                state, {**saved, **plan, "state": "capturing", "current_minute": tick}
            )
            receipt = root / "slots" / f"{tick}.json"
            info = load(receipt, None) or observe(client, root, tick, now, rate)
            record_slot(root, info)
            rate = load(root / "rate.json", {})
            saved = dict(
                state="recording",
                **plan,
                last_processed_minute=tick,
                retry_at=rate.get("until", 0),
                request_gap_seconds=rate.get("gap", client.gap),
                last=info,
            )
            write_json(state, saved)
            offline_worker = launch_worker(offline_worker, root, offline=True)
            trade_worker = launch_worker(trade_worker, root, offline=False)
            tick += 1
        if offline_worker is not None:
            offline_worker.wait()
        while True:
            # The last minute's prints are often indexed several minutes after the scheduled end.
            trade_worker = launch_worker(trade_worker, root, offline=False)
            maintain(root)
            report = load(root / "report-24h-status.json", {})
            refused = (root / "trades" / "refused.json").exists()
            if report.get("ok") and (report["missing_trade_minutes"] == 0 or refused):
                break
            write_json(
                state,
                {
                    **saved,
                    "state": "capture_finished_waiting_for_report",
                    "report": report,
                },
            )
            time.sleep(60)
        write_json(state, {**saved, "state": "completed", "final_report": report})


def arm():
    ROOT.mkdir(parents=True, exist_ok=True)
    domain = f"gui/{os.getuid()}"
    plist = ROOT / "service.plist"
    doc = dict(
        Label=LABEL,
        ProgramArguments=[sys.executable, "-m", "latency.rewards.service", "run"],
        WorkingDirectory=str(ROOT.parents[2]),
        RunAtLoad=True,
        KeepAlive={"SuccessfulExit": False},
        ThrottleInterval=30,
        Umask=0o077,
        StandardOutPath=str(ROOT / "service.out"),
        StandardErrorPath=str(ROOT / "service.err"),
    )
    plist.write_bytes(plistlib.dumps(doc))
    ROOT.chmod(0o700)
    login = Path.home() / "Library" / "LaunchAgents" / (LABEL + ".plist")
    login.parent.mkdir(parents=True, exist_ok=True)
    if not login.is_symlink() and not login.exists():
        login.symlink_to(plist)
    if login.resolve() != plist.resolve():
        raise ValueError("existing login agent with different target")
    if (
        subprocess.run(
            ["launchctl", "print", domain + "/" + LABEL], capture_output=True
        ).returncode
        == 0
    ):
        return
    subprocess.run(["launchctl", "bootstrap", domain, str(plist)], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["arm", "run", "status", "maintain"])
    command = parser.parse_args().command
    if command == "arm":
        arm()
    elif command == "maintain":
        maintain()
    elif command == "run":
        run()
    else:
        print(
            json.dumps(load(ROOT / "status.json", {"state": "not_started"}), indent=2)
        )
