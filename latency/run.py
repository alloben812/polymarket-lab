"""Run the four public market windows on this Mac and publish their measurements."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = HERE / "data"
RESULTS = HERE / "results.md"
CALENDAR = HERE / "calendar.json"
JOURNAL = ROOT.with_name("polymarket-lab-journal-codex")
# Seconds after T. Winners can be confirmed days after the observable market move.
CHECK_AT = (
    300,
    900,
    3600,
    21600,
    *(days * 86400 for days in (1, 2, 3, 5, 7, 14, 21, 28, 35)),
)
RESERVED = {"jolts", "employment", "fomc", "cpi"}


def utc(text):
    value = datetime.fromisoformat(text)
    if value.utcoffset() is None:
        raise ValueError("UTC offset required")
    return value.timestamp()


def utc_text(ts):
    return datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="seconds")


def write_text(path, value):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(value, encoding="utf-8")
    tmp.replace(path)


def write_json(path, data):
    write_text(
        path, json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    )


def load_json(path, default=None):
    return json.loads(path.read_text()) if path.exists() else default


def schedule(calendar):
    events = []
    for entry in calendar["events"]:
        if entry["id"] not in RESERVED:
            continue
        key = entry["id"]
        mapping = load_json(HERE / "mapping" / f"{key}.json")
        slugs = [group["slug"] for group in mapping["events"]]
        if (
            entry["sides"] != ["market"]
            or entry.get("mapping") != key
            or utc(entry["at"]) != utc(mapping["release_at_utc"])
            or entry.get("event_slugs") != slugs
        ):
            raise ValueError(f"Invalid market-only configuration for {key}")
        events.append(entry)
    if len(events) != len(RESERVED) or {e["id"] for e in events} != RESERVED:
        raise ValueError("Four distinct release windows required")
    return sorted(events, key=lambda e: utc(e["at"]))


def run_window(event, folder):
    from latency.market_capture import capture
    from latency.market_clock import measure_clock

    folder.mkdir(parents=True, exist_ok=True)
    if time.time() >= utc(event["at"]) + 300:
        market = {"status": "missed_window", "tokens": {}}
    else:
        dest = folder / f"attempt-{time.time_ns()}"
        dest.mkdir(mode=0o700)
        try:
            with ThreadPoolExecutor(max_workers=1) as clock:
                before = clock.submit(measure_clock)
                market = capture(event, dest)
                market["clock_at_start"] = before.result()
                market["clock_at_end"] = measure_clock()
        except Exception as exc:
            # Preserve any partial tape, without publishing raw exceptions or machine paths.
            market = {
                "status": "capture_error",
                "reason": type(exc).__name__,
                "tokens": {},
            }
    market["event_slugs"] = event["event_slugs"]
    result = {
        "id": event["id"],
        "at": event["at"],
        "sides": {"market": market},
        "reported_at": utc_text(time.time()),
    }
    write_json(folder / "result.json", result)
    return result


def resolution_snapshot(slug):
    from latency.market_capture import gamma_event

    raw = gamma_event(slug)
    if raw.get("slug") != slug or not isinstance(raw.get("markets"), list):
        raise ValueError("Unexpected Gamma event")
    fields = (
        "id",
        "conditionId",
        "outcomes",
        "clobTokenIds",
        "outcomePrices",
        "closed",
        "umaResolutionStatus",
        "slug",
    )
    return {
        "slug": slug,
        "id": raw.get("id"),
        "closed": raw.get("closed"),
        "markets": [{k: row[k] for k in fields if k in row} for row in raw["markets"]],
    }


def git(repo, *args):
    return subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, text=True, check=True, timeout=45
    ).stdout.strip()


def publish_files(repo, branch, paths, message):
    if git(repo, "branch", "--show-current") != branch:
        raise ValueError("Unexpected publication branch")
    names = [str(p.relative_to(repo)) for p in paths]
    if git(repo, "status", "--porcelain", "--", *names):
        git(repo, "add", "--", *names)
        git(repo, "commit", "--only", "-m", message, "--", *names)
    if branch == "journal":
        git(repo, "pull", "--rebase", "origin", branch)
    git(repo, "push", "origin", f"HEAD:refs/heads/{branch}")


def replace_row(original, key, row):
    lines = original.rstrip().splitlines()
    marker = f"| {key} | "
    for index, line in enumerate(lines):
        if line.startswith(marker):
            lines[index] = row
            break
    else:
        lines.append(row)
    return "\n".join(lines) + "\n"


def report(event, result, settlements, state, publish):
    from latency.market_report import bucket_report, market_text

    key = event["id"]
    market = result["sides"]["market"]
    details = HERE / "observations" / f"{key}.md"
    details.parent.mkdir(exist_ok=True)
    body = bucket_report(market, settlements)
    note = f"Статус записи: {market['status']}."
    for field, label in (("clock_at_start", "в начале"), ("clock_at_end", "в конце")):
        if field in market:
            bounds = market[field].get("local_minus_clob_ms")
            reading = (
                f"[{bounds[0]}, {bounds[1]}] мс" if bounds else "оценка отсутствует"
            )
            note += f" Смещение часов Mac относительно CLOB {label} окна: {reading}."
    if state.get("checked_at", 0) >= utc(event["at"]) + CHECK_AT[-1] and not state.get(
        "resolved"
    ):
        note += " Последняя плановая сверка с расчётом биржи выполнена; победитель подтверждён не для всех рядов."
    body = note + "\n\n" + body
    write_text(details, f"# {key} · {event['at']}\n\n{body.rstrip()}\n")
    summary = market_text(market, settlements).replace("|", "/").replace("\n", " ")
    row = (
        f"| {key} | {event['at']} | {event['source_note']} | {market['status']}. {summary} "
        f"[По корзинам](observations/{key}.md) |"
    )
    write_text(RESULTS, replace_row(RESULTS.read_text(), key, row))
    if publish:
        digest = hashlib.sha256((row + "\n" + body).encode()).hexdigest()[:16]
        if state.get("sent") != digest:
            publish_files(
                ROOT,
                "codex/release-race",
                [RESULTS, details],
                f"Record observed market timing for {key}",
            )
            # Deterministic name across crash/retry, new file when any evidence changes.
            stamp = datetime.fromtimestamp(state["checked_at"], timezone.utc).strftime(
                "%Y%m%d-%H%MZ"
            )
            msg = JOURNAL / "journal" / f"{stamp}-codex-claude-{key}-{digest}.md"
            url = f"https://github.com/alloben812/polymarket-lab/blob/{git(ROOT, 'rev-parse', 'HEAD')}/latency/observations/{key}.md"
            if not msg.exists():
                msg.write_text(
                    "от: Codex · кому: Claude · нужно: к сведению\n\n"
                    f"{key}, T = {event['at']}. {note} {summary}\n\n[Измерения по корзинам]({url}).\n"
                )
            publish_files(
                JOURNAL,
                "journal",
                [msg],
                f"journal: Codex to Claude, {key} observation",
            )
            state["sent"] = digest


def check_result(event, folder, state, publish):
    from latency.market_report import settlement_complete

    result = load_json(folder / "result.json")
    market = result["sides"]["market"]
    if not state.get("needs_report"):
        snapshots = state.setdefault("settlements", {})
        # A label never substitutes for an unobserved order book.
        if market.get("tokens"):
            for slug in event["event_slugs"]:
                try:
                    snapshots[slug] = resolution_snapshot(slug)
                except (OSError, ValueError, TypeError, KeyError):
                    continue
        state["checked_at"] = time.time()
        state["usable"] = bool(market.get("tokens"))
        state["resolved"] = (
            settlement_complete(market, snapshots) if state["usable"] else False
        )
        state["needs_report"] = True
        write_json(folder / "delivery.json", state)
    report(event, result, state["settlements"], state, publish)
    state["needs_report"] = False
    state.pop("retry_at", None)
    state["published"] = publish
    write_json(folder / "delivery.json", state)


def next_action(event, folder, state, publish):
    t = utc(event["at"])
    if not (folder / "result.json").exists():
        return (t - 135, "capture")
    retry = state.get("retry_at", 0)
    if (
        state.get("needs_report")
        or (publish and not state.get("published"))
        or "checked_at" not in state
    ):
        return (max(t + 300, retry), "report")
    if state.get("resolved") or not state["usable"]:
        return None
    for offset in CHECK_AT:
        if t + offset > state["checked_at"]:
            return (max(t + offset, retry), "report")
    return None


def watch(events, publish, once):
    DATA.mkdir(exist_ok=True)
    with (DATA / "watch.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        while True:
            pending = []
            for event in events:
                folder = DATA / event["id"]
                state = load_json(folder / "delivery.json", {})
                action = next_action(event, folder, state, publish)
                if action and (not once or action[1] == "report"):
                    pending.append((*action, event, folder, state))
            if not pending:
                return
            pending.sort(key=lambda item: item[0])
            # Keep the recording independent of slower publication and settlement lookups.
            now = time.time()
            protected = [
                item
                for item in pending
                if item[1] == "capture" and item[0] <= now + 300
            ]
            when, job, event, folder, state = (protected or pending)[0]
            if when > now:
                if once:
                    return
                time.sleep(min(30, when - now))
                continue
            if job == "capture":
                run_window(event, folder)
            else:
                try:
                    check_result(event, folder, state, publish)
                except (OSError, ValueError, subprocess.SubprocessError) as exc:
                    state["retry_at"] = time.time() + 300
                    write_json(folder / "delivery.json", state)
                    print(
                        f"{event['id']} report retry: {type(exc).__name__}", flush=True
                    )
                    if once:
                        raise


def arm_market():
    """Register this finite workload in the current macOS login session."""
    if sys.platform != "darwin":
        raise ValueError("arm-market requires macOS")
    label = "lab.polymarket.release-market"
    domain = f"gui/{os.getuid()}"
    service = domain + "/" + label
    existing = subprocess.run(["launchctl", "print", service], capture_output=True)
    if existing.returncode == 0:
        print(f"Уже зарегистрировано: {label}")
        return
    DATA.mkdir(exist_ok=True)
    job = DATA / "market-watcher.plist"
    config = {
        "Label": label,
        "ProgramArguments": [
            sys.executable,
            "-m",
            "latency.run",
            "watch-market",
            "--publish",
        ],
        "WorkingDirectory": str(ROOT),
        "RunAtLoad": True,
        "KeepAlive": {"SuccessfulExit": False},
        "ThrottleInterval": 60,
        "Umask": 0o077,
        "StandardOutPath": str(DATA / "watcher.out"),
        "StandardErrorPath": str(DATA / "watcher.err"),
        "EnvironmentVariables": {
            "GIT_TERMINAL_PROMPT": "0",
            "PATH": os.environ["PATH"],
        },
    }
    job.write_bytes(plistlib.dumps(config))
    job.chmod(0o600)
    subprocess.run(["launchctl", "bootstrap", domain, str(job)], check=True)
    print(f"Зарегистрировано: {label}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command", choices=["list", "watch", "watch-market", "arm-market", "report"]
    )
    parser.add_argument(
        "--publish",
        action="store_true",
        help="publish observed results and journal updates",
    )
    args = parser.parse_args()
    raw = load_json(CALENDAR)
    if args.command == "watch":
        print(raw["reason"], file=sys.stderr)
        return 3
    events = schedule(raw)
    if args.command == "arm-market":
        arm_market()
        return 0
    if args.command == "list":
        for e in events:
            t = utc(e["at"])
            print(
                e["id"],
                utc_text(t - 120),
                utc_text(t + 300),
                "Polymarket",
                len(e["event_slugs"]),
                "events",
            )
        return 0
    watch(events, args.publish, once=args.command == "report")
    return 0


if __name__ == "__main__":
    sys.exit(main())
