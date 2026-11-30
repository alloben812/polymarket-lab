"""Run the reviewed BTC5m recorder and paper engine in an ignored archive of astra/live."""

import argparse
from collections import Counter
import asyncio
import fcntl
import hashlib
import io
import json
import os
import plistlib
import shutil
import signal
import subprocess
import sys
import tarfile
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from latency.disk_policy import RECORDER_STOP
from latency.forward_paper import legacy_clock
from latency.tape_sweep.fetch import BEFORE, RELEASES, atomic_json, exclusion_until

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
DATA = ROOT / "latency/data/c4-legacy"
BASE = "d47015d457a4e3091000d1dbb4703ac59fdde8fe"
LABEL = "lab.polymarket.c4-legacy"
UA = "research-probe/1.0"
REFUSALS = {403, 429, 451}
RUN_SECONDS = 7200
SPACE_LIMIT = RECORDER_STOP
LONG_RUN_SECONDS = 48 * 3600 + 120


def prepare():
    patches = [HERE / name for name in ("book.patch", "model.patch")]
    digest = hashlib.sha256(
        BASE.encode() + b"".join(p.read_bytes() for p in patches)
    ).hexdigest()
    DATA.mkdir(parents=True, exist_ok=True)
    dest = DATA / digest
    if dest.is_dir():
        return dest
    # Only the audited public research modules are used. The private SDK and
    # order entrypoints are not present in the runtime.
    names = (
        "book",
        "doctor",
        "execution",
        "journal",
        "lockin",
        "markets",
        "paper",
        "record",
        "reference",
        "settlement",
        "validate",
    )
    files = ["live/" + s + ".py" for s in names]
    # A patch may include tests and documentation. Apply it to the exact tree,
    # then copy only the runtime modules into the immutable cache.
    with TemporaryDirectory(dir=DATA) as temp:
        tmp = Path(temp)
        archive = subprocess.check_output(["git", "archive", BASE, "live"], cwd=ROOT)
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            tar.extractall(tmp, filter="data")
        for patch in patches:
            subprocess.run(
                ["git", "apply", str(patch)],
                cwd=tmp,
                check=True,
                env={**os.environ, "GIT_CEILING_DIRECTORIES": str(DATA)},
            )
        files += [
            "live/" + s + ".py"
            for s in (
                "candle_metrics",
                "capture_clock",
                "paper_windows",
                "paper_evidence",
            )
        ]
        out = tmp / "runtime"
        (out / "live").mkdir(parents=True)
        for name in files:
            shutil.copyfile(tmp / name, out / name)
        (out / "config.json").write_text(json.dumps({"btc_windows_minutes": [5]}))
        out.rename(dest)
    return dest


def refuse(status):
    if status in REFUSALS:
        # O_EXCL also covers responses arriving concurrently.
        try:
            with (DATA / "refusal.json").open("x") as f:
                json.dump({"http_status": status, "at_ns": time.time_ns()}, f)
        except FileExistsError:
            pass


def permitted(method, url):
    p = urlsplit(url)
    if p.scheme != "https" or p.port is not None or p.username is not None:
        return False
    if p.hostname == "gamma-api.polymarket.com":
        return method == "GET" and p.path.startswith(
            ("/events/slug/btc-updown-5m-", "/markets/slug/btc-updown-5m-")
        )
    if p.hostname == "clob.polymarket.com":
        return method == "POST" and p.path == "/books"
    return (
        p.hostname == "data-api.binance.vision"
        and method == "GET"
        and p.path == "/api/v3/klines"
    )


def capture(runtime, seconds):
    from websockets.asyncio.client import connect
    from pmlab.http import build_url

    os.chdir(runtime)
    sys.path.insert(0, str(runtime))
    from live import markets, paper, record, reference

    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None

    opener = build_opener(NoRedirect)
    lock = threading.Lock()
    last_call = {}

    def gate():
        if (DATA / "refusal.json").exists() or exclusion_until(time.time(), safety=40):
            raise PermissionError("research acquisition stopped")

    def public(request, *, timeout):
        if isinstance(request, str):
            request = Request(request)
        if not permitted(request.get_method(), request.full_url):
            raise PermissionError("unexpected public endpoint")
        host = urlsplit(request.full_url).hostname
        # Cap aggregate requests from discovery, settlement, REST mirrors and
        # checkpoint threads to at most one every two seconds per host.
        with lock:
            now = time.monotonic()
            at = max(now, last_call.get(host, 0) + 2)
            last_call[host] = at
        time.sleep(max(0, at - now))
        gate()
        request.add_header("User-Agent", UA)
        try:
            return opener.open(request, timeout=timeout)
        except HTTPError as exc:
            refuse(exc.code)
            raise

    def gamma(url, params=None, *, tries, timeout):
        with public(Request(build_url(url, params)), timeout=timeout) as reply:
            return json.load(reply)

    class NoSocketRedirect(connect):
        def process_redirect(self, exc):
            return exc

    @asynccontextmanager
    async def public_socket(url, **kw):
        gate()
        if url not in {
            record.WS,
            "wss://data-stream.binance.vision/ws/btcusdt@kline_1s",
        }:
            raise PermissionError("unexpected public socket")
        try:
            async with NoSocketRedirect(url, user_agent_header=UA, **kw) as socket:
                yield socket
        except Exception as exc:
            refuse(getattr(getattr(exc, "response", None), "status_code", None))
            raise

    markets.get_json, reference.urlopen = gamma, public
    record.connect = reference.connect = public_socket
    # This command has no wallet, signing or order mode.
    from decimal import Decimal

    asyncio.run(
        paper.live(
            argparse.Namespace(
                root=DATA / "runs" / runtime.name,
                config=runtime / "config.json",
                seconds=seconds,
                latency_ms=1000,
                cash=Decimal("200"),
            )
        )
    )


def bytes_used():
    return 1024 * int(
        subprocess.check_output(["du", "-sk", str(DATA.parent)], text=True).split()[0]
    )


def run_guarded(command, runtime, *, is_capture=False):
    guard = exclusion_until(time.time(), safety=70)
    if guard or (DATA / "refusal.json").exists():
        return "refused" if (DATA / "refusal.json").exists() else "protected_window"
    if bytes_used() >= SPACE_LIMIT or shutil.disk_usage(DATA).free < 2_000_000_000:
        return "disk_guard"
    with (DATA / "worker.log").open("ab") as out:
        proc = subprocess.Popen(
            command, cwd=runtime, stdout=out, stderr=out, start_new_session=True
        )
        next_disk = time.monotonic() + 10
        reason = None
        try:
            while proc.poll() is None:
                if (DATA / "refusal.json").exists():
                    reason = "refused"
                elif exclusion_until(time.time(), safety=70):
                    reason = "protected_window"
                elif time.monotonic() >= next_disk:
                    next_disk = time.monotonic() + 10
                    if (
                        bytes_used() >= SPACE_LIMIT
                        or shutil.disk_usage(DATA).free < 2_000_000_000
                    ):
                        reason = "disk_guard"
                if reason:
                    break
                time.sleep(1)
        finally:
            if proc.poll() is None:
                # The recorder seals its last minute and asks its own paper
                # follower to finish; offline jobs can be retried verbatim.
                proc.terminate()
                try:
                    proc.wait(timeout=30 if is_capture else 5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
        return reason or ("ok" if proc.returncode == 0 else "failed")


def service():
    DATA.mkdir(parents=True, exist_ok=True)
    state_path = DATA / "status.json"
    with (DATA / "run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        previous = json.loads(state_path.read_text()) if state_path.exists() else {}
        if (DATA / "refusal.json").exists():
            atomic_json(
                state_path, {"phase": "refused", "prior": previous.get("phase")}
            )
            return
        runtime = prepare()
        runs = DATA / "runs" / runtime.name
        runs.mkdir(parents=True, exist_ok=True)

        def stamp(phase, **kw):
            atomic_json(
                state_path,
                {
                    "phase": phase,
                    "at_ns": time.time_ns(),
                    "runtime": runtime.name,
                    **kw,
                },
            )

        # After a restart only a clean two-hour run is eligible for replay.
        candidates = []
        for run in sorted(runs.glob("*")):
            status = run / "status.json"
            if (
                not (run / "b6-evidence.json").exists()
                and status.exists()
                and json.loads(status.read_text()).get("state") == "complete"
            ):
                candidates.append(run)
        phase, evidence, assessed = save_assessment(runs)
        if previous.get("phase") == "needs_review" and (
            not assessed or (previous.get("run") and previous["run"] not in assessed)
        ):
            return
        if not candidates and phase in {"reported", "needs_review"}:
            if previous.get("phase") != phase or any(
                previous.get(k) != v for k, v in evidence.items()
            ):
                stamp(phase, **evidence)
            return
        if candidates:
            run = candidates[0]
        else:
            seconds = capture_seconds(evidence, time.time())
            stamp("recording", planned_seconds=seconds, **evidence)
            result = run_guarded(
                [
                    sys.executable,
                    "-m",
                    "latency.forward_paper.legacy",
                    "_capture",
                    str(runtime),
                    str(seconds),
                ],
                ROOT,
                is_capture=True,
            )
            if result != "ok":
                stamp(result, stage="capture", coverage="interrupted")
                return
            run = sorted(runs.glob("*"))[-1]
        stamp("replay", run=run.name)
        with TemporaryDirectory(dir=DATA) as tmp:
            output = Path(tmp) / "replay"
            result = run_guarded(
                [
                    sys.executable,
                    "-m",
                    "live.paper",
                    "replay",
                    str(run),
                    "--output",
                    str(output),
                ],
                runtime,
            )
            if result != "ok":
                stamp(result, stage="replay", run=run.name)
                return
            # Compare hashes and funnel for both paths without copying raw data to git.
            result = run_guarded(
                [
                    sys.executable,
                    "-m",
                    "latency.forward_paper.legacy",
                    "_report",
                    str(runtime),
                    str(run),
                    str(output),
                ],
                ROOT,
            )
            if result != "ok":
                stamp(result, stage="report", run=run.name)
                return
        phase, evidence, _ = save_assessment(runs)
        stamp(phase, run=run.name, **evidence)


def capture_seconds(evidence, now):
    # Separate two-hour captures and their offline replays cannot be joined
    # to certify a continuous 48-hour observation. Use one longer capture
    # once its sample is large enough, stopping before a scheduled macro window.
    target = (
        LONG_RUN_SECONDS
        if evidence.get("reason") == "no_observed_live_intent"
        and not evidence.get("continuous_no_intent_48h")
        else RUN_SECONDS
    )
    future = [release - BEFORE for release in RELEASES if release - BEFORE > now]
    if future:
        # Leave the guard its 70-second safety interval plus time to seal and
        # launch replay. A protected gate prevents capture on its own boundary.
        target = min(target, max(1, int(min(future) - now) - 130))
    return target


def acceptance(reports):
    windows = qualified_windows(reports)
    flagged = [r for r in reports if r.get("sealed_with_clock_warning")]
    usable = [
        r
        for r in reports
        if r["matches"]
        and (r["validated_and_sealed"] or r.get("sealed_with_clock_warning"))
    ]
    observed = {
        slug for r in usable for slug in r["full_5m_windows_with_official_resolution"]
    }
    clocks = [r["clock_evidence"] for r in usable if r.get("clock_evidence")]
    within = {
        slug
        for c in clocks
        for slug, checks in c["windows"].items()
        if checks["binance"] and checks["ntp"] == "within"
    }
    evidence = dict(
        resolved_windows=len(windows),
        observed_windows_including_clock_warnings=len(observed),
        windows_without_binance_calibration=len(observed - windows),
        resolved_windows_without_ntp_warnings=len(within),
        continuous_no_intent_48h=any(c["continuous_no_intent_48h"] for c in clocks),
        longest_single_feed_seconds=max(
            (c["recorded_feed_seconds"] for c in clocks), default=0
        ),
        decision_seconds_by_run={
            r["run_id"]: r["clock_evidence"]["decision_seconds"]
            for r in usable
            if r.get("clock_evidence") and r.get("run_id")
        },
        decision_reasons=dict(
            sum((Counter(c["decision_reasons"]) for c in clocks), Counter())
        ),
        outcomes_by_run={
            r["run_id"]: r["clock_evidence"]["outcome"]
            for r in usable
            if r.get("clock_evidence") and r.get("run_id")
        },
        clock_flagged_runs=len(flagged),
        clock_flagged_checks=sum(
            r["capture_errors"]["clock_over_20ms"] for r in flagged
        ),
        observed_intent=any(c["observed_intent_with_binance"] for c in clocks),
        b6_accepted=False,
    )
    for r in reports:
        if not r["matches"] or not (
            r["validated_and_sealed"] or r.get("sealed_with_clock_warning")
        ):
            return "needs_review", dict(
                evidence,
                reason="recording_or_replay_failed_validation",
                validation_errors=r.get("capture_errors", {}),
            )
        coverage = r.get("strict_depth_percent_by_outcome", {})
        for window in r["full_5m_windows_with_official_resolution"]:
            sides = coverage.get(window, {})
            if (
                not isinstance(sides, dict)
                or len(sides) != 2
                or any(
                    type(p) not in (float, int) or not 0 <= p <= 100
                    for p in sides.values()
                )
            ):
                return "needs_review", dict(
                    evidence, reason="missing_window_depth_evidence", window=window
                )
    if observed and not windows:
        return "collecting_more", dict(evidence, reason="missing_binance_calibration")
    if len(windows) < 12:
        return "collecting_more", dict(
            evidence, reason="fewer_than_12_resolved_windows"
        )
    if not evidence["observed_intent"]:
        return "collecting_more", dict(evidence, reason="no_observed_live_intent")
    return "reported", dict(evidence, b6_accepted=True)


def qualified_windows(reports):
    return {
        slug
        for report in reports
        if report["matches"]
        and (report["validated_and_sealed"] or report.get("sealed_with_clock_warning"))
        for slug in report["full_5m_windows_with_official_resolution"]
        if report.get("clock_evidence", {})
        .get("windows", {})
        .get(slug, {})
        .get("binance")
        is True
    }


def save_assessment(runs):
    """Keep the evidence verdict independently of a supervisor's transient phase."""
    files = sorted(runs.glob("*/b6-evidence.json"))
    assessed = [path.parent.name for path in files]
    reports = []
    for path in files:
        report = json.loads(path.read_bytes())
        errors = report.get("capture_errors", {})
        run = path.parent
        report["sealed_with_clock_warning"] = False
        if (
            report["matches"]
            and not report["validated_and_sealed"]
            and isinstance(errors, dict)
            and set(errors) == {"clock_over_20ms"}
            and type(errors["clock_over_20ms"]) is int
            and errors["clock_over_20ms"] > 0
            and not any(run.glob("*.open"))
            and (run / "status.json").is_file()
            and (run / "paper" / "daily.json").is_file()
            and (run / "validation.json").is_file()
        ):
            validation = json.loads((run / "validation.json").read_bytes())
            report["sealed_with_clock_warning"] = (
                validation.get("records", 0) > 0
                and validation.get("errors") == errors
                and json.loads((run / "status.json").read_bytes()).get("state")
                == "complete"
                and json.loads((run / "paper" / "daily.json").read_bytes()).get(
                    "stop_reason"
                )
                == "duration"
            )
        report.pop("clock_evidence", None)
        report["run_id"] = run.name
        if report["matches"] and (
            report["validated_and_sealed"] or report["sealed_with_clock_warning"]
        ):
            clock_path = run / "b6-clock-131.json"
            evidence_sha = hashlib.sha256(path.read_bytes()).hexdigest()
            clock = json.loads(clock_path.read_bytes()) if clock_path.exists() else {}
            if clock.get("version") == 3 and clock.get("b6_sha256") == evidence_sha:
                report["clock_evidence"] = clock
            elif (run / "validation.json").is_file() and (
                run / "paper/decisions.jsonl"
            ).is_file():
                validation = json.loads((run / "validation.json").read_bytes())
                if validation.get("first_ws_ns") and validation.get("last_ws_ns"):
                    paper = runs.parent.parent.parent / "forward-paper"
                    clock = legacy_clock.measure(run, report, validation, paper)
                    clock["b6_sha256"] = evidence_sha
                    atomic_json(clock_path, clock)
                    report["clock_evidence"] = clock
        reports.append(report)
    phase, evidence = acceptance(reports)
    if assessed:
        summary = {"runtime": runs.name, "runs": assessed, "phase": phase, **evidence}
        # An already-running supervisor may still write its previous policy at
        # the end of the child capture. Keep the current policy independently.
        for directory in ("assessments-131", "assessments"):
            destination = runs.parent.parent / directory / (runs.name + ".json")
            destination.parent.mkdir(exist_ok=True)
            if (
                not destination.exists()
                or json.loads(destination.read_bytes()) != summary
            ):
                atomic_json(destination, summary)
    return phase, evidence, assessed


def save_report(run, replay):
    from live import validate
    from live.paper_evidence import report

    # The immutable report calls validate.inspect internally. Save that full
    # validation in the offline subprocess without a second pass over the tape.
    inspect = validate.inspect

    def save_validation(*args, **kwargs):
        result = inspect(*args, **kwargs)
        if not result["records"]:
            result["errors"]["empty_recording"] = 1
        atomic_json(run / "validation.json", result)
        return result

    validate.inspect = save_validation
    try:
        result = report(run, replay)
    finally:
        validate.inspect = inspect
    atomic_json(run / "b6-evidence.json", result)
    save_assessment(run.parent)


def arm():
    prepare()
    plist = DATA / "legacy.plist"
    args = [sys.executable, "-m", "latency.forward_paper.legacy", "service"]
    plist.write_bytes(
        plistlib.dumps(
            {
                "Label": LABEL,
                "ProgramArguments": args,
                "WorkingDirectory": str(ROOT),
                "RunAtLoad": True,
                "StartInterval": 300,
                "StandardOutPath": str(DATA / "launch.out"),
                "StandardErrorPath": str(DATA / "launch.err"),
            }
        )
    )
    domain = f"gui/{os.getuid()}"
    if subprocess.run(
        ["launchctl", "print", f"{domain}/{LABEL}"], capture_output=True
    ).returncode:
        subprocess.run(["launchctl", "bootstrap", domain, str(plist)], check=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "command",
        choices=[
            "prepare",
            "arm",
            "status",
            "assess",
            "service",
            "_capture",
            "_report",
        ],
    )
    p.add_argument("args", nargs="*")
    a = p.parse_args()
    if a.command == "prepare":
        print(prepare().name)
    elif a.command == "arm":
        arm()
    elif a.command == "status":
        path = DATA / "status.json"
        state = (
            json.loads(path.read_bytes()) if path.exists() else {"phase": "not_started"}
        )
        if state.get("runtime"):
            assessed = DATA / "assessments-131" / (state["runtime"] + ".json")
            if not assessed.exists():
                assessed = DATA / "assessments" / (state["runtime"] + ".json")
            if assessed.exists():
                assessment = json.loads(assessed.read_bytes())
                state.update(
                    {
                        k: v
                        for k, v in assessment.items()
                        if k not in {"phase", "runs", "runtime"}
                    }
                )
                state["assessed_runs"] = assessment["runs"]
        print(json.dumps(state))
    elif a.command == "assess":
        _, evidence, _ = save_assessment(DATA / "runs" / prepare().name)
        print(json.dumps(evidence))
    elif a.command == "service":

        def shutdown(signum, frame):
            raise SystemExit(128 + signum)

        signal.signal(signal.SIGTERM, shutdown)
        service()
    elif a.command == "_capture":
        with (DATA / "capture.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            capture(Path(a.args[0]).resolve(), int(a.args[1]))
    else:
        sys.path.insert(0, str(Path(a.args[0]).resolve()))
        save_report(Path(a.args[1]), Path(a.args[2]))


if __name__ == "__main__":
    main()
