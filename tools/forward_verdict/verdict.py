"""Offline journal verdict for leads 1–3, forward-tests versions 1.3 and 1.3.1."""

import argparse
from datetime import datetime
import gzip
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT)]
DAY = 86_400_000
V131 = "1.3.1"
V13_HASH = "025cc58cb6ac2d58edcac9f7b4c2db17477895cde3497a2321dc929e0f57382a"
STATS = "7cc7da999a2f0b667679ee6ab958cfa27e3c3357b3beaab089cd0a768f318ba9"
FAIR = "1644485f71669e6557ac02ac84c0c2295f3c34e2fcbb9c49f8d3c34c8961dd1e"
MODULES = {
    "paper.py": "4232faa25a8bbbf0469613301870b637603a018b38621b2227327d6c66ea3cf4",
    "micro.py": "d93c827d2be0ee2925c6246af3f1d97c7f93833c3b7a44121c5589755a66bc79",
}
BASE_FIELDS = {
    "feeSchedule.rate",
    "feeSchedule.exponent",
    "feeSchedule.takerOnly",
    "feeType",
    "secondsDelay",
}
TYPE_FIELDS = {
    1: {"slug_pattern", "duration_s"},
    2: {"mention_markets", "binary"},
    3: {"strike_tags", "duration_s", "resolutionSource"},
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def verify_code(lead):
    paths = {name: HERE / name for name in MODULES}
    expected = dict(MODULES)
    for name, h in (("stats", STATS), ("fair", FAIR)):
        if name == "stats" or lead == 1:
            filename = f"pmlab/{name}.py"
            paths[filename] = ROOT / filename
            expected[filename] = h
    actual = {name: digest(path.read_bytes()) for name, path in paths.items()}
    if actual != expected:
        raise ValueError("Executable dependencies differ from the frozen verdict")
    return {"verdict.py": digest(Path(__file__).read_bytes()), **actual}


def load_journals(paths):
    rows, hashes = [], {}
    seen = set()
    for i, path in enumerate(paths, 1):
        real = path.resolve(strict=True)
        if real in seen or "pilot" in real.parts or path.name.startswith("exp-fav-"):
            raise ValueError("Duplicate input or excluded pilot journal")
        seen.add(real)
        raw = real.read_bytes()
        key = f"{i}/{path.name}"
        hashes[key] = digest(raw)
        content = gzip.decompress(raw) if real.suffix == ".gz" else raw
        decoded = []
        for n, line in enumerate(content.splitlines(), 1):
            if not line.strip():
                continue
            try:
                r = json.loads(line)
                if not isinstance(r, dict) or not isinstance(r.get("type"), str):
                    raise ValueError("Missing record type")
            except (ValueError, TypeError) as exc:
                raise ValueError(f"Malformed journal {key} line {n}") from exc
            decoded.append(r)
        rows.extend(decoded)
    return rows, hashes


def ms(value):
    if isinstance(value, bool):
        raise ValueError("Expected UTC time")
    if isinstance(value, int) or (isinstance(value, str) and value.isdigit()):
        result = int(value)
    else:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            raise ValueError("Time requires an explicit UTC offset")
        result = round(dt.timestamp() * 1000)
    if result < 0:
        raise ValueError("Negative timestamp")
    return result


def time_of(row):
    for key in ("known_at_ms", "t_d", "resolved_ms", "ts_ms", "end_ms", "started_ms"):
        if row.get(key) is not None:
            return ms(row[key])
    raise ValueError("Missing record timestamp")


def header_evidence(rows, lead, code, as_of, synthetic):
    headers = [
        r
        for r in rows
        if r["type"] == "header"
        and r.get("lead", lead) == lead
        and ms(r["started_ms"]) <= as_of
    ]
    if not headers:
        raise ValueError("Missing journal header")
    headers.sort(key=lambda h: ms(h["started_ms"]))
    first = headers[0]
    if first["file_version"] not in {"1.3", V131}:
        raise ValueError("Unsupported initial protocol version")
    permitted_hashes = {code["verdict.py"]}
    if first["file_version"] == "1.3":
        permitted_hashes.add(V13_HASH)
    for h in headers:
        if bool(h.get("synthetic", False)) != synthetic:
            raise ValueError("Different simulation/production evidence")
        if not synthetic and h.get("producer") != "live":
            raise ValueError("This verdict requires the live recorder's journal")
        if (
            h["verdict_sha256"] not in permitted_hashes
            or h["verdict_sha256"] != first["verdict_sha256"]
            or h["stats_sha256"] != STATS
        ):
            raise ValueError("Journal code hashes do not match the registered verdict")
        if lead == 1 and h.get("fair_sha256") != FAIR:
            raise ValueError("Journal model hash does not match the frozen model")
    if any(first.get(k) is None for k in ("approved_ms", "registered_ms")):
        return first, None
    base = max(ms(first["approved_ms"]), ms(first["registered_ms"]))
    if any(
        ms(h[key]) != ms(first[key])
        for h in headers
        for key in ("approved_ms", "registered_ms")
    ):
        raise ValueError("Conflicting preregistration dates")
    day0 = max(
        (base // DAY + 1) * DAY, ((ms(first["started_ms"]) + DAY - 1) // DAY) * DAY
    )
    return first, day0


def fields(lead, snapshot):
    import re

    fee = snapshot["feeSchedule"]
    from decimal import Decimal

    out = {"feeSchedule." + k: fee[k] for k in ("rate", "exponent", "takerOnly")}
    for k in ("feeSchedule.rate", "feeSchedule.exponent"):
        v = Decimal(str(out[k]))
        if not v.is_finite() or v < 0:
            raise ValueError("Invalid fee metadata")
        out[k] = str(v.normalize())
    out["secondsDelay"] = snapshot.get("secondsDelay")
    out["feeType"] = snapshot["feeType"]
    if lead == 1:
        slug = re.fullmatch(r"btc-updown-5m-(\d+)", snapshot["slug"])
        out["slug_pattern"] = bool(slug and int(slug[1]) % 300 == 0)
        out["duration_s"] = snapshot["duration_s"]
        ok = (
            out["slug_pattern"]
            and out["duration_s"] == 300
            and Decimal(out["feeSchedule.rate"]) == Decimal(".05")
        )
        return "btc-5m", out, ok
    if lead == 2:
        out["mention_markets"] = "mention-markets" in snapshot["tags"]
        out["binary"] = {str(o).lower() for o in snapshot["outcomes"]} == {"yes", "no"}
        return (
            "mentions",
            out,
            (
                out["binary"]
                and out["mention_markets"]
                and Decimal(out["feeSchedule.rate"]) == Decimal(".01")
                and out["secondsDelay"] is None
            ),
        )
    tags = set(snapshot["tags"])
    family = (
        "daily-updown"
        if snapshot.get("daily_updown_series")
        else "multi-strikes"
        if "multi-strikes" in tags
        else "hit-price"
        if "hit-price" in tags
        else "unknown"
    )
    out["strike_tags"] = family
    out["duration_s"] = snapshot["duration_s"]
    out["resolutionSource"] = snapshot["resolutionSource"]
    ok = (
        family != "unknown"
        and out["secondsDelay"] is None
        and out["duration_s"] == 86400
        and Decimal(out["feeSchedule.rate"]) == Decimal(".01")
    )
    return family, out, ok


def epochs(lead, rows, day0, as_of, stage="paper", initial_version="1.3"):
    baseline, last_snapshot = {}, {}
    versions = {0: initial_version}
    sources, prior_sources, market_pairs = {}, {}, {}
    per_asset_sources = initial_version == V131
    accepted_source = None
    transitions, restarts, missing = [], [], set()
    current, epoch_start, pending = 0, day0, False
    before_restart = {}
    approved_changes = set()
    typ = BASE_FIELDS | TYPE_FIELDS[lead]
    ordered = sorted(
        (
            r
            for r in rows
            if r["type"] in {"market_rules", "rule_change", "restart", "decision"}
            and r.get("lead") == lead
            and day0 <= time_of(r) <= as_of
        ),
        key=time_of,
    )
    for r in ordered:
        stamp = time_of(r)
        if r["type"] == "decision":
            if r.get("stage") not in (
                {stage} if stage == "paper" else {"live", "twin"}
            ):
                continue
            if r["epoch"] != current or r["file_version"] != versions[current]:
                raise ValueError("Decision in an unregistered epoch")
            if pending:
                missing.add("decision_during_rule_pause")
            if r["market"] not in last_snapshot:
                missing.add("missing_prior_market_snapshot")
            continue
        if r["type"] == "restart":
            if (
                not pending
                or current != 0
                or r["epoch"] != 1
                or not r.get("reason")
                or r["file_version"] in {"1.3", initial_version}
            ):
                raise ValueError("Invalid protocol restart")
            if r.get("threshold_changes") != {}:
                raise ValueError(
                    "The new thresholds need an updated verdict implementation"
                )
            current, epoch_start, pending = 1, stamp, False
            versions[1] = r["file_version"]
            before_restart = dict(baseline)
            prior_sources, sources = sources, {}
            per_asset_sources = per_asset_sources or r["file_version"] == V131
            market_pairs.clear()
            approved_changes = set(transitions[-1]["fields"])
            baseline.clear()
            last_snapshot.clear()
            restarts.append(stamp)
            continue
        changes = []
        if r["type"] == "market_rules":
            key, obs, eligible = fields(lead, r)
            if lead == 3:
                source = obs["resolutionSource"]
                if per_asset_sources:
                    del obs["resolutionSource"]
                asset = r.get("asset")
                if (
                    isinstance(asset, str)
                    and asset.strip()
                    and isinstance(source, str)
                    and source.strip()
                ):
                    pair = (key, asset)
                    market_pairs[r["market"]] = pair
                    if pair not in sources:
                        # The restart authorizes only the exact source transition
                        # that paused this pair. Every other pair keeps its baseline.
                        expected = prior_sources.get(pair)
                        if accepted_source is not None and pair == accepted_source[0]:
                            expected = accepted_source[1]
                        if (
                            per_asset_sources
                            and current
                            and expected is not None
                            and expected != source
                        ):
                            changes.append("resolutionSource")
                        sources[pair] = source
                    elif per_asset_sources and sources[pair] != source:
                        changes.append("resolutionSource")
                elif per_asset_sources:
                    missing.add("missing_asset_or_resolution_source")
            if key not in baseline:
                if stamp // DAY != epoch_start // DAY:
                    missing.add("missing_initial_class_snapshot")
                if current:
                    original = before_restart.get(key)
                    if original is None or any(
                        original[k] != v and k not in approved_changes
                        for k, v in obs.items()
                    ):
                        missing.add("unregistered_restart_fields")
                    # The restart records the permitted metadata change. Unsupported market families still fail.
                    if (
                        key == "unknown"
                        or (
                            lead == 1
                            and not (obs["slug_pattern"] and obs["duration_s"] == 300)
                        )
                        or (
                            lead == 2 and not (obs["binary"] and obs["mention_markets"])
                        )
                        or (lead == 3 and obs["duration_s"] != 86400)
                    ):
                        missing.add("unsupported_market_class")
                elif not eligible:
                    missing.add("unsupported_market_class")
                baseline[key] = obs
            else:
                changes.extend(k for k, v in obs.items() if baseline[key][k] != v)
            if r["market"] in last_snapshot and last_snapshot[r["market"]] != key:
                changes.append("market_class")
            last_snapshot[r["market"]] = key
        elif r["field"] in typ and r["old"] != r["new"]:
            changes = [r["field"]]
        if changes and not pending:
            if lead == 3 and "resolutionSource" in changes:
                pair = market_pairs.get(r["market"])
                if pair is not None:
                    accepted_source = (
                        pair,
                        r.get("new")
                        if r["type"] == "rule_change"
                        else r["resolutionSource"],
                    )
            transitions.append(
                {
                    "time_ms": stamp,
                    "market": r["market"],
                    "fields": changes,
                    "epoch": current,
                }
            )
            pending = True
    return transitions, restarts, pending, sorted(missing)


def apply_rules(report, lead, forward, day0, as_of, stage, initial_version="1.3"):
    terminal = (
        report.get("verdict_at_ms")
        if report["verdict"] in ("да", "нет", "слишком редко")
        else None
    )
    through = min(terminal, as_of) if terminal is not None else as_of
    changes, restarts, pending, missing = epochs(
        lead, forward, day0, through, stage, initial_version
    )
    gaps = [r for r in forward if r["type"] == "gap" and time_of(r) <= through]
    if gaps:
        unsupported = []
        for row in forward:
            if (
                row["type"] != "decision"
                or row.get("stage") not in ({"paper"} if stage == "paper" else {"twin"})
                or row["status"] != "filled"
                or row["t_d"] > through
            ):
                continue
            td = row["t_d"]
            execution = td + float(row["delta_s"]) * 1000
            for gap in gaps:
                if gap.get("market") not in (None, row["market"]):
                    continue
                if gap.get("stream", "market") not in ("market", "book", "orderbook"):
                    continue
                left, right = ms(gap["start_ms"]), ms(gap["end_ms"])
                if right < left:
                    raise ValueError("Reversed data gap")
                if any(left <= t < right for t in (td, execution)):
                    unsupported.append(row["id"])
                    break
        if unsupported:
            missing.append("paper execution within known book gap")
            report["unconfirmed_fill_ids"] = sorted(unsupported)

    if len(changes) >= 2:
        report["verdict"] = "нет"
        report["verdict_at_ms"] = changes[1]["time_ms"]
        report.setdefault("stops", []).append(
            {"time_ms": changes[1]["time_ms"], "kind": "second_rule_change"}
        )
    elif pending and (
        report["verdict"] != "нет" or "decision_during_rule_pause" in missing
    ):
        report["verdict"] = "пауза"
        report["verdict_at_ms"] = changes[0]["time_ms"]
    elif missing and report["verdict"] == "да":
        report["verdict"] = "пауза"
        report["reason"] = "Неполные исходные данные о правилах рынка."
    return report, changes, restarts, missing


def execution_fees(rows, lead):
    """Bind the public fee schedule in force before each decision; never trust a self-reported rate."""
    from decimal import Decimal

    rates = {}
    metadata = {}
    result = []
    for row in sorted(rows, key=time_of):
        if row["type"] == "restart" and row.get("lead") == lead:
            rates.clear()
            metadata.clear()
        elif row["type"] == "market_rules" and row.get("lead") == lead:
            rates[row["market"]] = Decimal(str(row["feeSchedule"]["rate"]))
            metadata[row["market"]] = row
        elif row["type"] in {"decision", "diagnostic_fill"} and row.get("lead") == lead:
            rate = rates.get(row["market"])
            if rate is not None:
                if "fee_rate" in row and Decimal(str(row["fee_rate"])) != rate:
                    raise ValueError(
                        "Decision fee rate contradicts the preceding market snapshot"
                    )
                row = {**row, "fee_rate": str(rate)}
                ref = metadata[row["market"]]
                if (
                    lead == 2
                    and "event_id" in ref
                    and str(ref["event_id"]) != row["cluster"]
                ):
                    raise ValueError("Cluster differs from recorded Gamma event")
                if lead == 3 and "end_ms" in ref:
                    from zoneinfo import ZoneInfo
                    from datetime import timezone

                    end = ms(ref["end_ms"])
                    date = (
                        datetime.fromtimestamp(end / 1000, timezone.utc)
                        .astimezone(ZoneInfo("America/New_York"))
                        .date()
                        .isoformat()
                    )
                    cluster = row["cluster"].rsplit(" ", 1)
                    if (
                        len(cluster) != 2
                        or cluster[1] != date
                        or ("asset" in ref and cluster[0] != ref["asset"])
                    ):
                        raise ValueError(
                            "Cluster differs from recorded asset or ET end date"
                        )
                    row = {**row, "end_ms": end}
        result.append(row)
    return result


def generate(lead, stage, paths, as_of=None, synthetic=False):
    code = verify_code(lead)
    import paper
    import micro

    rows, hashes = load_journals(paths)
    stamps = [time_of(r) for r in rows if r.get("lead", lead) == lead]
    if not stamps:
        raise ValueError("Empty journal for selected lead")
    watermark = max(stamps)
    if as_of is None:
        as_of = watermark
    if as_of > watermark:
        raise ValueError("Observation time is later than the last journal timestamp")
    first, day0 = header_evidence(rows, lead, code, as_of, synthetic)
    version = first["file_version"]
    if day0 is None:
        return {
            "lead": lead,
            "stage": stage,
            "file_version": version,
            "day0_ms": None,
            "as_of_ms": as_of,
            "verdict": "идёт",
            "reason": "approval_or_registration_not_recorded",
            "synthetic": synthetic,
            "code_sha256": code,
            "input_sha256": hashes,
            "checkpoints": [],
            "stops": [],
        }

    relevant = [r for r in rows if r.get("lead", lead) == lead and time_of(r) <= as_of]
    forward = execution_fees([r for r in relevant if time_of(r) >= day0], lead)
    if as_of < day0:
        report = {
            "verdict": "идёт",
            "reason": "day0_not_reached",
            "checkpoints": [],
            "stops": [],
        }
        changes, restarts, insufficient = [], [], []
    else:

        def guarded_paper(t, continued=False, decisions_through=None):
            sample = forward
            if decisions_through is not None:
                sample = [
                    r
                    for r in forward
                    if r["type"] == "outcome" or time_of(r) <= decisions_through
                ]
            base = paper.evaluate(lead, sample, t, day0, continued=continued)
            return apply_rules(base, lead, sample, day0, t, "paper", version)

        if stage == "paper":
            report, changes, restarts, insufficient = guarded_paper(as_of)
        else:
            starts = {
                ms(r["micro_started_ms"])
                for r in relevant
                if r["type"] == "header" and "micro_started_ms" in r
            }
            if len(starts) != 1:
                raise ValueError("Exactly one micro-stage opening time is required")
            start = starts.pop()
            if start < day0 or start > as_of:
                raise ValueError("Micro-stage start outside recording")
            initial = guarded_paper(start)[0]
            # Freeze PAPER DECISIONS at the last eligible micro fill; settlements may arrive later.
            provisional = {"verdict": "идёт", "stats": {}}
            preliminary = micro.evaluate(
                lead, forward, start, as_of, initial, provisional, paper.book_violations
            )
            cutoff = preliminary["sample_cutoff_ms"]
            if preliminary["stops"]:
                cutoff = min(cutoff, preliminary["stops"][0]["time_ms"])
            continued = guarded_paper(as_of, True, cutoff)[0]
            base = micro.evaluate(
                lead, forward, start, as_of, initial, continued, paper.book_violations
            )
            if base["stops"] and base["stops"][0]["time_ms"] < as_of:
                # No subsequent deals can change already-triggered stops or their totals.
                base = micro.evaluate(
                    lead,
                    forward,
                    start,
                    base["stops"][0]["time_ms"],
                    initial,
                    continued,
                    paper.book_violations,
                )
            report, changes, restarts, insufficient = apply_rules(
                base, lead, forward, day0, as_of, "live", version
            )
            report["initial_paper_verdict"] = initial["verdict"]
            report["continued_paper_verdict"] = continued["verdict"]
    return {
        **report,
        "lead": lead,
        "stage": stage,
        "file_version": version,
        "as_of_ms": as_of,
        "day0_ms": day0,
        "synthetic": synthetic,
        "code_sha256": code,
        "input_sha256": hashes,
        "restarts": len(restarts),
        "restart_times_ms": restarts,
        "rule_change_count": len(changes),
        "rule_changes": changes,
        "insufficient_rule_evidence": insufficient,
        "gaps": sum(r["type"] == "gap" for r in forward),
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--lead", type=int, choices=[1, 2, 3], required=True)
    ap.add_argument("--stage", choices=["paper", "live"], default="paper")
    ap.add_argument("--as-of", type=ms)
    ap.add_argument("--synthetic", action="store_true")
    ap.add_argument("--output", type=Path, default=Path("verdict.json"))
    ap.add_argument("journals", nargs="+", type=Path)
    args = ap.parse_args()
    if args.output.resolve() in {p.resolve() for p in args.journals}:
        ap.error("Output overwrites journal")
    try:
        result = generate(
            args.lead, args.stage, args.journals, args.as_of, args.synthetic
        )
        content = (
            json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        )
    except (ValueError, KeyError, TypeError, OSError) as exc:
        ap.exit(2, f"Invalid journal or preregistration: {exc}\n")
    args.output.write_text(content)
    print(f"{args.lead} {args.stage} {result['verdict']}")


if __name__ == "__main__":
    main()
