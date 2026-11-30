#!/usr/bin/env python3
"""Offline verdict for football (forward-tests v1.3, lead 4). No recorder or replay is run.

--matches takes the live_goals tape directory or all matching dated hourly files.
An optional --replay-manifest is an operator attestation, NOT an output of frozen paper.py.
With only --fills and --matches the report calculates a research result from all
supplied rows. The official paper verdict stays null until replay origin is attested.
It describes an already completed, single offline replay over every available recording.
JSON keys: source_commit (full SHA), paper_sha256, mode ("single-offline"),
all_recorded_files (true), completed (true), started_at and finished_at (ISO with zone),
fills_sha256 and matches_sha256 (map of "YYYY-MM-DD/matches-HH.jsonl[.gz]" to SHA256,
including recorder variants). Do not create such an attestation without replay evidence.
The frozen replay overwrites fills.jsonl, starts IDs again, and stops at the end of the
recorded streams; missing exits are possible. Its output has no run ID or completion marker.
"""
from __future__ import annotations

import argparse
import bisect
import gzip
import hashlib
import io
import json
import math
import re
import runpy
import subprocess
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FROZEN = "dcf35edee07c7f6e865ee9b2143a8d0b21791e5f"
V13 = "cddcc827553811d8d1ae4e30ce0f0159e17a341f"
V13_SHA = "9ddb94fe61c8fbff27a5c74e04052a4f76b5f23b562914cdaa83e94b5fe84cd1"
FROZEN_HASHES = {
    "studies/live_goals/protocol.md": "83e0304747ca62f68bc503e1a4b5b4cfabda3a88fcd5610651a863d8b8f68c91",
    "studies/live_goals/recorder.py": "23eb20a0b7e02ab4129222d5122db0a4bb66761f92cfb462630875a577a7cf8b",
    "studies/live_goals/paper.py": "bfddd636a40dfe26b79036044686e4c2f0ea586da94c02f4c92537687979f058",
    "studies/live_goals/report.py": "4319c0ea87870c4f5e35ba13a7168d849ff869338b652210c4cc6bff2cfb1e78",
    "pmlab/stats.py": "7cc7da999a2f0b667679ee6ab958cfa27e3c3357b3beaab089cd0a768f318ba9",
}
SPLIT = "2026-11-29T00:00:00Z"
CUTOFF = "2026-11-30T00:00:00Z"
DEADLINE = "2026-11-30T04:00:00Z"
SOURCES = ("pm_sports", "espn_sb", "espn_sum", "livescore", "s365", "bbc")
STATUSES = ("filled", "no_fill", "no_model", "ws_gap", "no_book_msg_120s")
EXIT_GROUPS = ("book_ok", "ws_gap", "no_book_msg_120s", "no_book", "missing", "wrong_time")
FEE_FIELDS = ("fee.exponent", "fee.takerOnly", "feeType")
FILENAME = re.compile(r"matches-(?P<hour>[0-2][0-9])(?:\.(?P<variant>g\d+|0))?\.jsonl(?:\.gz)?$")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def timestamp(value, *, gamma=False):
    require(isinstance(value, str), f"Expected ISO timestamp, got {value!r}")
    s = value.strip().replace("Z", "+00:00")
    if re.search(r"[+-]\d\d$", s) and ("T" in s or " " in s):
        s += ":00"
    dt = datetime.fromisoformat(s)
    if gamma and dt.tzinfo is None:  # same convention as the frozen recorder
        dt = dt.replace(tzinfo=timezone.utc)
    require(dt.tzinfo is not None, f"Timestamp needs a timezone: {value!r}")
    return dt.timestamp() * 1000


def iso(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).isoformat().replace("+00:00", "Z")


def number(row, field):
    n = row.get(field)
    require(type(n) in (int, float) and math.isfinite(n), f"Missing or invalid {field}: {n!r}")
    return n


def load_ratio():
    # Check the published bytes independently of any subsequent recorder/replay edits.
    for revision, path, expected in [
        (V13, "docs/forward-tests.md", V13_SHA),
        *((FROZEN, path, digest) for path, digest in FROZEN_HASHES.items()),
    ]:
        blob = subprocess.check_output(["git", "cat-file", "blob", f"{revision}:{path}"], cwd=ROOT)
        require(sha(blob) == expected, f"Unexpected frozen SHA256: {path}")
    stats = ROOT / "pmlab/stats.py"
    require(sha(stats.read_bytes()) == FROZEN_HASHES["pmlab/stats.py"], "Local pmlab/stats.py differs from frozen bytes")
    return runpy.run_path(str(stats))["ratio_cluster"]


def match_files(inputs):
    """Use frozen Reader._hour_files identity/order, preferring plain files over gzip copies."""
    chosen = {}
    for path in inputs:
        paths = sorted(path.glob("20*/matches-*.jsonl*")) if path.is_dir() else [path]
        for item in paths:
            m = FILENAME.fullmatch(item.name)
            require(m and re.fullmatch(r"20\d\d-\d\d-\d\d", item.parent.name),
                    f"Expected a dated hourly matches JSONL stream: {item}")
            variant = m["variant"] or "0"
            key = item.parent.name, m["hour"], int(variant.lstrip("g"))
            old = chosen.get(key)
            if old is None or (old.suffix == ".gz" and item.suffix != ".gz"):
                chosen[key] = item
            elif old.suffix == item.suffix:
                require(old.resolve() == item.resolve(), f"Ambiguous recording for {key}: {old}, {item}")
    require(chosen, "No dated hourly matches streams")
    return [chosen[k] for k in sorted(chosen)]


def relative_name(path):
    return f"{path.parent.name}/{path.name}"


def checked_rows(path, actual, key, expected=None):
    # Hash the exact bytes consumed, including a gzip envelope, before decoding.
    data = path.read_bytes()
    actual[key] = sha(data)
    require(expected is None or actual[key] == expected, f"Input SHA256 mismatch: {path}")
    stream = gzip.GzipFile(fileobj=io.BytesIO(data)) if path.suffix == ".gz" else io.BytesIO(data)
    with stream:
        for line_no, line in enumerate(stream, 1):
            require(line.endswith(b"\n"), f"Partial line in {path}:{line_no}")
            try:
                row = json.loads(line)
            except ValueError as exc:
                raise ValueError(f"Invalid JSON in {path}:{line_no}: {exc}") from exc
            require(isinstance(row, dict), f"Expected a record in {path}:{line_no}")
            yield row


def replay_evidence(path, files, as_of):
    raw = path.read_bytes()
    att = json.loads(raw)
    require(isinstance(att, dict), "Replay attestation must be a JSON object")
    require(att.get("source_commit") == FROZEN and att.get("paper_sha256") == FROZEN_HASHES["studies/live_goals/paper.py"],
            "Attestation does not identify the frozen producer")
    require(att.get("mode") == "single-offline" and att.get("all_recorded_files") is True and att.get("completed") is True,
            "Need one completed non-follow replay over all recorded files")
    start = timestamp(att.get("started_at"))
    end = timestamp(att.get("finished_at"))
    require(timestamp(DEADLINE) < start <= end and (as_of is None or end <= as_of),
            "Require deadline < replay start <= finish <= as-of")
    hashes = att.get("matches_sha256")
    require(isinstance(hashes, dict) and set(hashes) == {relative_name(p) for p in files},
            "Supplied matches streams and attested file inventory differ")
    require(all(isinstance(h, str) and re.fullmatch(r"[0-9a-f]{64}", h)
                for h in [att.get("fills_sha256"), *hashes.values()]), "Invalid attested input SHA256")
    return att, sha(raw)


def read_fills(rows):
    entries, exits, seen_entry, seen_exit = {}, {}, set(), set()
    all_statuses = Counter()
    for row in rows:
        kind = row.get("kind")
        require(kind in ("entry", "exitA"), f"Unknown replay row kind: {kind!r}")
        tid = row.get("id")
        d, f = number(row, "d"), number(row, "f")
        require(type(tid) is int and tid > 0 and d in (1, 3) and f in (0.5, 0.8), "Invalid frozen replay key")
        key = tid, d, f
        seen = seen_entry if kind == "entry" else seen_exit
        require(key not in seen, f"Duplicate {kind} {key}, possibly mixed replays")
        seen.add(key)
        if kind == "entry":
            status = row.get("status")
            require(status in STATUSES, f"Unknown frozen entry status {status!r}")
            all_statuses[status] += 1
        if (d, f) == (3, 0.5):
            if kind == "entry":
                require(isinstance(row.get("match"), str) and row["match"] and row.get("first_src") in SOURCES,
                        f"Invalid match or confirmation source on entry {key}")
                number(row, "t_dec")
                number(row, "t_x_exch")
                if status == "filled":
                    require(number(row, "cost") > 0 and number(row, "fee_in") >= 0 and number(row, "shares") > 0
                            and isinstance(row.get("token"), str) and row["token"], f"Invalid fill {key}")
                entries[key] = row
            else:
                exits[key] = row
    require(not (seen_exit - seen_entry), "Replay contains orphan exits")
    return entries, exits, all_statuses


class MatchHistory:
    """Compact, per-slug/per-token as-of histories in frozen file/line order for tied timestamps."""
    def __init__(self, entries, files, actual, expected, finished):
        wanted = {e["match"] for e in entries.values()}
        tokens = {(e["match"], e["token"]) for e in entries.values() if e["status"] == "filled"}
        self.starts = defaultdict(list)
        self.rules = defaultdict(list)
        self.first_by_cid = {}
        self.snapshots = 0
        for path in files:
            name = relative_name(path)
            for row in checked_rows(path, actual, name, expected.get(name)):
                r = number(row, "r")
                matches = row.get("matches")
                require(isinstance(matches, dict) and r <= finished, "Invalid or post-replay matches snapshot")
                self.snapshots += 1
                for slug in wanted.intersection(matches):
                    match = matches[slug]
                    require(isinstance(match, dict), f"Invalid recorded match: {slug}")
                    self.starts[slug].append((r, match.get("start")))
                    for market in match.get("markets") or []:
                        # Metadata can precede role assignment or even token discovery.
                        # Baseline is the first recording of the market's condition ID.
                        cid = market.get("cid")
                        fee = market.get("fee") or {}
                        fields = {"fee.exponent": fee.get("exponent"), "fee.takerOnly": fee.get("takerOnly"),
                                  "feeType": market.get("feeType"), "delay": market.get("delay"), "cid": cid}
                        if cid is not None:
                            old = self.first_by_cid.get((slug, cid))
                            if old is None or r < old[0]:
                                self.first_by_cid[slug, cid] = (r, fields)
                        for tok in market.get("tokens") or []:
                            key = slug, str(tok)
                            if key in tokens:
                                self.rules[key].append((r, fields))
        require(self.snapshots, "No recorded matches snapshots")
        for histories in (self.starts, self.rules):
            for key, observations in histories.items():
                observations.sort(key=lambda p: p[0])
                histories[key] = tuple(zip(*observations))

    @staticmethod
    def index(times, t):
        i = bisect.bisect_right(times, t) - 1
        require(i >= 0, f"No recorded as-of metadata at {iso(t)}")
        return i

    def start(self, slug, t):
        times, values = self.starts.get(slug, ((), ()))
        return timestamp(values[self.index(times, t)], gamma=True)

    def market(self, entry):
        times, values = self.rules.get((entry["match"], entry["token"]), ((), ()))
        td = entry["t_dec"]
        i = self.index(times, td)
        # The replay freezes delay at the trigger; confirmation/decision may follow
        # up to 600 seconds later. Fills do not retain the trigger's receive time.
        before = bisect.bisect_right(times, td - 600_000) - 1
        delays = {float(fields["delay"]) if fields["delay"] is not None else 1.0
                  for fields in values[max(0, before):i + 1]}
        baseline = self.first_by_cid.get((entry["match"], values[i]["cid"]), (times[0], values[0]))
        return baseline, (times[i], values[i]), delays


def exit_value(entry, out, delays, as_of):
    loss = -(entry["cost"] + entry["fee_in"])
    if out is None:
        return "missing", loss, None
    if out.get("status") == "no_book":
        require("net" not in out, "Contradictory no_book exit")
        return "no_book", loss, None
    net = number(out, "net")
    require(type(out.get("book_ok")) is bool and out.get("match") == entry["match"], "Invalid matched exit")
    if not out["book_ok"]:
        require(out.get("why") in ("ws_gap", "no_book_msg_120s"), "Unknown unreliable exit reason")
        return out["why"], loss, net
    tx = number(out, "t_x_exch")
    # Both exchange times are rounded to whole ms. A later sale cannot replace
    # the prescribed bid snapshot. book_ok is the replay's <=120 s freshness check.
    elapsed = tx - entry["t_x_exch"]
    if tx > as_of or not any(abs(elapsed - (300 + d) * 1000) <= 1 for d in delays):
        return "wrong_time", loss, None
    return "book_ok", net, None


def statistics(trades, ratio):
    by_match = defaultdict(list)
    for trade in trades:
        by_match[trade["match"]].append(trade)
    groups = [by_match[slug] for slug in sorted(by_match)]
    sums = [sum(t["net"] for t in group) for group in groups]
    counts = [len(group) for group in groups]
    shares = [sum(t["shares"] for t in group) for group in groups]
    avg, se, t = ratio(sums, counts)
    cps, cps_se, _ = ratio([100 * n for n in sums], shares)
    def finite(x):
        return x if math.isfinite(x) else None
    return {
        "trades": len(trades), "matches": len(groups), "decision_days_utc": len({x["day"] for x in trades}),
        "losses": sum(x["net"] < 0 for x in trades), "net_usd": sum(sums), "usd_per_trade": finite(avg),
        "se_usd": finite(se), "lower_90_usd": finite(avg - 1.2816 * se), "t": finite(t),
        "ci95_usd": [finite(avg - 1.96 * se), finite(avg + 1.96 * se)],
        "cents_per_share": finite(cps), "se_cents_per_share": finite(cps_se),
    }


def evaluate(fills, matches, manifest=None, as_of=None):
    as_ms = timestamp(as_of) if as_of else None
    files = match_files(matches)
    att, manifest_sha = replay_evidence(manifest, files, as_ms) if manifest else ({}, None)
    finished = timestamp(att["finished_at"]) if att else math.inf
    # Without either a manifest or a requested as-of, consume the supplied input in full.
    limit = as_ms if as_ms is not None else finished
    ratio = load_ratio()
    hashes = {"matches": {}}
    if manifest:
        hashes["replay_manifest"] = manifest_sha
    entries, exits, statuses = read_fills(checked_rows(fills, hashes, "fills", att.get("fills_sha256")))
    history = MatchHistory(entries, files, hashes["matches"], att.get("matches_sha256", {}), finished)
    counts = {k: {"rows": 0, "net_usd": 0.0} for k in STATUSES}
    exit_counts = {k: {"rows": 0, "net_usd": 0.0} for k in EXIT_GROUPS}
    for reason in ("ws_gap", "no_book_msg_120s"):
        exit_counts[reason]["recorded_net_usd_for_information"] = 0.0
    outside = Counter()
    after_as_of = 0
    trades, markets = [], {}
    split, cutoff = timestamp(SPLIT), timestamp(CUTOFF)
    for key, entry in sorted(entries.items(), key=lambda item: (item[1]["t_dec"], item[0])):
        slug, td, status = entry["match"], entry["t_dec"], entry["status"]
        require(td <= finished, "Entry decision occurred after attested replay finish")
        if td > limit:
            after_as_of += 1
            continue
        require(status == "filled" or key not in exits, f"Exit without a filled entry: {key}")
        start = history.start(slug, td)
        if start >= cutoff:
            outside[status] += 1
            continue
        counts[status]["rows"] += 1
        if status != "filled":
            continue
        (r0, baseline), (r, current), delays = history.market(entry)
        reason, net, recorded = exit_value(entry, exits.get(key), delays, limit)
        counts[status]["net_usd"] += net
        bucket = exit_counts[reason]
        bucket["rows"] += 1
        bucket["net_usd"] += net
        if recorded is not None:
            bucket["recorded_net_usd_for_information"] += recorded
        trades.append({"match": slug, "day": iso(td)[:10], "part": "early" if start < split else "late",
                       "net": net, "shares": entry["shares"]})
        m = markets.setdefault((slug, entry["token"]), {
            "match": slug, "token": entry["token"], "cid": current["cid"], "first_r": r0,
            "baseline": {f: baseline[f] for f in FEE_FIELDS}, "trades": 0, "changed": False, "differences": [],
        })
        m["trades"] += 1
        changed = {f: {"first": baseline[f], "at_decision": current[f]} for f in FEE_FIELDS
                   if baseline[f] != current[f]}
        if changed:
            m["changed"] = True
            m["differences"].append({"id": key[0], "t_dec": td, "snapshot_r": r, "fields": changed})
    stats = {p: statistics([t for t in trades if t["part"] == p], ratio) for p in ("early", "late")}
    stats["pooled"] = statistics(trades, ratio)
    means = [stats[p]["usd_per_trade"] for p in ("early", "late")]
    t, n = stats["pooled"]["t"], stats["late"]["trades"]
    checks = [
        {"condition": "positive_in_both_parts", "value": means, "threshold": "each > 0 USD/trade",
         "result": "PASS" if all(x is not None and x > 0 for x in means) else "FAIL"},
        {"condition": "pooled_match_cluster_t", "value": t, "threshold": ">= 2",
         "result": "PASS" if t is not None and t >= 2 else "FAIL"},
        {"condition": "late_fills", "value": n, "threshold": ">= 30", "result": "PASS" if n >= 30 else "FAIL"},
    ]
    outcome = "да" if all(c["result"] == "PASS" for c in checks) else "нет"
    due = limit > timestamp(DEADLINE)
    research_outcome = outcome if due else "идёт"
    paper_verdict = research_outcome if att else None
    market_rows = [markets[k] for k in sorted(markets)]
    return {
        "lead": 4, "stage": "paper", "protocol_version": "1.3", "as_of": iso(limit) if math.isfinite(limit) else None,
        "computed_paper_outcome": research_outcome, "verdict": paper_verdict,
        "script_sha256": sha(Path(__file__).read_bytes()), "frozen_commit": FROZEN, "frozen_sha256": FROZEN_HASHES,
        "forward_rules_commit": V13, "forward_rules_sha256": V13_SHA,
        "fills_filename": fills.name, "input_sha256": hashes,
        "replay": {"mode": att.get("mode"), "started_at": att.get("started_at"), "finished_at": att.get("finished_at"),
                   "completeness": "attested_by_operator" if att else "unconfirmed",
                   "attestation_scope": "one completed offline replay over all available recordings" if att else None,
                   "recording_coverage_independently_verified": False, "match_snapshots_read": history.snapshots},
        "rule": {"variants_in_study": 8, "verdict_variants": 1, "d_seconds": 3, "f": 0.5, "exit": "A",
                 "notional_usd": 10, "source_names": SOURCES, "network_delay_seconds": 0.1,
                 "default_market_delay_seconds": 1, "hold_seconds": 300, "max_book_age_seconds": 120,
                 "split_at_kickoff_utc": SPLIT, "kickoff_before_utc": CUTOFF,
                 "pilot_included": True, "verdict_after_utc": DEADLINE},
        "stats": stats, "checks": checks, "entry_rows_in_scope": counts, "exit_rows_in_scope": exit_counts,
        "all_replay_entry_statuses_all_variants": dict(sorted(statuses.items())),
        "primary_entries_kickoff_outside_window": dict(sorted(outside.items())), "primary_entries_after_as_of": after_as_of,
        "fee_metadata_by_traded_market": market_rows,
        "markets_with_fee_difference": sum(m["changed"] for m in market_rows),
        "rule_change_policy": "informational on paper; a difference at a trade requires new rules before live",
        "restarts": 0, "checkpoints": [DEADLINE], "stops": ["weekend_rule_failed"] if paper_verdict == "нет" else [],
        "hash_registration": {"deadline_utc": DEADLINE, "status": "late", "registered_before_deadline": False},
        "live_promotion_allowed": False, "live_blocker": "verdict script SHA256 was not registered before deadline",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--fills", required=True, type=Path, help="single frozen offline replay fills.jsonl")
    parser.add_argument("--matches", required=True, type=Path, nargs="+", help="tape directory or all dated hourly match files")
    parser.add_argument("--replay-manifest", type=Path, help="attestation and hashes, see above")
    parser.add_argument("--as-of", help="ISO 8601 with timezone; default: replay finish, or all supplied rows")
    parser.add_argument("--output", type=Path, default=Path("verdict.json"))
    args = parser.parse_args(argv)
    try:
        paths = [args.fills, *match_files(args.matches), Path(__file__)]
        if args.replay_manifest:
            paths.append(args.replay_manifest)
        require(args.output.resolve() not in {p.resolve() for p in paths}, "Output would overwrite an input or the script")
        report = evaluate(args.fills, args.matches, args.replay_manifest, args.as_of)
        encoded = json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
        args.output.write_text(encoded, encoding="utf-8")
    except (ValueError, TypeError, KeyError, OSError, EOFError, subprocess.CalledProcessError) as exc:
        parser.exit(2, f"Футбол, вердикт не рассчитан: {exc}\n")
    official = report["verdict"] or "происхождение повтора не подтверждено"
    print(f"Зацепка 4, расчёт — {report['computed_paper_outcome']}. Бумажный вердикт — {official}. Ранних сделок {report['stats']['early']['trades']}, "
          f"поздних {report['stats']['late']['trades']}. Живая стадия закрыта: хэш опоздал. {args.output}")


if __name__ == "__main__":
    main()
