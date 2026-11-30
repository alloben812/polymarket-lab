"""Run the dated public captures on this Mac and publish idempotent release reports."""
import argparse
import concurrent.futures
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from datetime import datetime, timezone

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = HERE / "data"
RESULTS = HERE / "results.md"
CALENDAR = HERE / "calendar.json"
JOURNAL = ROOT.with_name(ROOT.name + "-journal") if not ROOT.name.endswith("-codex") else ROOT.with_name("polymarket-lab-journal-codex")


def utc(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()


def write_json(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    tmp.replace(path)


def capture_side(side, entry, folder):
    if side == "market":
        from latency.market_capture import capture
    else:
        from latency.source_capture import capture
    dest = folder / side
    dest.mkdir(exist_ok=True)
    return capture({**entry, "mode": side}, dest)


def run_window(event, folder):
    folder.mkdir(parents=True, exist_ok=True)
    # A separate timestamped attempt never overwrites partial tapes after a crash.
    attempt = folder / f"attempt-{time.time_ns()}"
    attempt.mkdir()
    result = {"id": event["id"], "at": event["at"], "sides": {}}
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        jobs = {pool.submit(capture_side, side, event, attempt): side for side in event["sides"]}
        for job in concurrent.futures.as_completed(jobs):
            side = jobs[job]
            try:
                summary = job.result()
            except Exception as err:
                # Never persist remote response bodies, credentials, or local paths in a report.
                summary = {"status": "error", "reason": type(err).__name__}
            result["sides"][side] = summary
            write_json(folder / "progress.json", result)
    result["reported_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    write_json(folder / "result.json", result)
    return result


def printable(text):
    return str(text).replace("|", "/").replace("\n", " ")[:240]


def release_row(event, result):
    source = result["sides"].get("source", {})
    if source:
        fields = []
        for name, path in source.get("paths", {}).items():
            label = f"{name} {path['status']}"
            if path.get("latency_ms") is not None:
                label += f" {path['latency_ms']:+.0f} мс"
            if path.get("value") is not None:
                label += f" ({path['value']})"
            fields.append(printable(label))
        s = printable(source.get("status", "unknown")) + (": " + ", ".join(fields) if fields else "")
    else:
        s = event.get("source_note", "Опрос источника не назначен")
    market = result["sides"].get("market", {})
    if market:
        m = market_text(market)
    else:
        m = event.get("market_note", "Рынок не найден")
    return f"| {event['id']} | {event['at']} | {s} | {m} |"


def market_text(market):
    moves = []
    trades = []
    for token, row in market.get("tokens", {}).items():
        for side, label in (("first_moved_bid", "bid"), ("first_moved_ask", "ask")):
            change = row.get(side)
            if isinstance(change, dict) and change.get("latency_ms") is not None:
                moves.append((change["latency_ms"], label))
        trade = row.get("first_trade")
        if isinstance(trade, dict) and trade.get("latency_ms") is not None:
            trades.append(trade["latency_ms"])
    move = "подтверждённого изменения нет" if not moves else "%+.0f мс (%s)" % min(moves)
    trade = "сделка не зафиксирована" if not trades else "сделка %+.0f мс" % min(trades)
    return f"{printable(market['status'])}, {move}, {trade}, разрывов {len(market.get('gaps', []))}"


def git(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True,
                          check=True, timeout=90).stdout.strip()


def publish_file(repo, branch, path, message):
    if git(repo, "branch", "--show-current") != branch:
        raise ValueError("Unexpected publication branch")
    rel = str(path.relative_to(repo))
    if git(repo, "status", "--porcelain", "--", rel):
        git(repo, "add", "--", rel)
        git(repo, "commit", "--only", "-m", message, "--", rel)
    # Only the journal has multiple writers. A concurrent fast-forward is safe to retry.
    for attempt in range(3):
        if branch == "journal":
            git(repo, "pull", "--rebase", "origin", branch)
        try:
            git(repo, "push", "origin", f"HEAD:refs/heads/{branch}")
            return
        except subprocess.CalledProcessError:
            if attempt == 2:
                raise


def report(event, result, publish):
    row = release_row(event, result)
    original = RESULTS.read_text()
    marker = f"| {event['id']} | "
    if not any(line.startswith(marker) for line in original.splitlines()):
        tmp = RESULTS.with_suffix(".tmp")
        tmp.write_text(original.rstrip() + "\n" + row + "\n")
        os.replace(tmp, RESULTS)
    if publish:
        publish_file(ROOT, "codex/release-race", RESULTS, f"Record public measurements for {event['id']}")
        stamp = datetime.fromisoformat(result["reported_at"]).strftime("%Y%m%d-%H%MZ")
        msg = JOURNAL / "journal" / f"{stamp}-codex-claude-{event['id']}.md"
        content = ("от: Codex · кому: Claude · нужно: к сведению\n\n"
                   "Измерение с Mac, время T в UTC, см. latency/results.md в ветке codex/release-race.\n\n"
                   "| Релиз | T | Первый разбор числа по каналам | Рынок |\n|---|---|---|---|\n" + row + "\n")
        if msg.exists() and msg.read_text() != content:
            raise ValueError("Different journal entry at same name")
        if not msg.exists():
            msg.write_text(content)
        publish_file(JOURNAL, "journal", msg, f"journal: Codex to Claude, {event['id']}")
    print(row, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["list", "watch", "report"])
    parser.add_argument("--publish", action="store_true", help="push measurements and the coordinator journal")
    args = parser.parse_args()
    calendar = json.loads(CALENDAR.read_text())
    if args.command == "watch" and calendar.get("status") != "active":
        print(calendar.get("reason", "Capture schedule is stopped."), file=sys.stderr)
        return 3
    events = calendar["events"]
    events.sort(key=lambda e: utc(e["at"]))
    ids = [e["id"] for e in events]
    if len(ids) != len(set(ids)) or not all(re.fullmatch(r"[a-z0-9-]+", i) for i in ids):
        raise ValueError("Bad event IDs")
    for e in events:
        if args.command == "list":
            print(e["at"], e["id"], ",".join(e["sides"]))
    if args.command == "list":
        return 0
    DATA.mkdir(exist_ok=True)
    with (DATA / "watch.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for event in events:
            folder = DATA / event["id"]
            done = folder / ("published" if args.publish else "reported")
            if done.exists():
                continue
            result_path = folder / "result.json"
            if result_path.exists():
                result = json.loads(result_path.read_text())
            elif args.command == "report":
                continue
            else:
                t = utc(event["at"])
                pre = 120 if "market" in event["sides"] else 60
                while time.time() < t - pre:
                    time.sleep(min(30, max(0, t-pre-time.time())))
                result = run_window(event, folder)
            report(event, result, args.publish)
            done.touch()
            if result["sides"].get("source", {}).get("status") == "blocked":
                print("Publisher refused access. Stopping the capture schedule.", file=sys.stderr)
                return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
