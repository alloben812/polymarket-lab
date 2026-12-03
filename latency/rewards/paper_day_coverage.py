"""Check a closed paper day against the recorded universe, public tape and P/O ledgers."""

import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path

from .age_spread import read_only
from .capture import ROOT
from .quoter_account import campaign_day, print_receipt
from .quoter_probe import read_receipt
from .quoter_store import unpack
from .quoter_variants import account_home

SAMPLE_STATES = ("known", "unknown", "no_live_order")
MODELS = ("P", "O")


def sample_counts(roster, placements, samples):
    """Keys are (UTC minute, condition ID); a missing quote and an unknown sample differ."""
    result = {}
    for model in MODELS:
        if placements[model] - roster or samples[model].keys() - placements[model]:
            raise ValueError(
                f"{model} placement outside roster or sample without placement"
            )
        values = Counter(samples[model].values())
        result[model] = dict(
            placed=len(placements[model]),
            sampled=len(samples[model]),
            known_including_no_live_order=values["known"] + values["no_live_order"],
            **{state: values[state] for state in SAMPLE_STATES},
            placed_without_sample=len(placements[model] - samples[model].keys()),
            roster_without_placement=len(roster - placements[model]),
        )

    def state(model, key):
        if key in samples[model]:
            return samples[model][key]
        return "placed_without_sample" if key in placements[model] else "no_placement"

    joint = Counter((state("P", key), state("O", key)) for key in roster)
    p, o = (set(samples[m]) for m in MODELS)
    by_key = Counter()
    for key in p | o:
        states = {samples[m][key] for m in MODELS if key in samples[m]}
        if states == {"unknown"}:
            by_key["only_unknown"] += 1
        elif "unknown" in states:
            by_key["known_and_unknown"] += 1
        else:
            by_key["only_known"] += 1
    return dict(
        roster_cid_minutes=len(roster),
        models=result,
        placed_union=len(placements["P"] | placements["O"]),
        neither_placed=joint["no_placement", "no_placement"],
        sample_union=len(p | o),
        sample_intersection=len(p & o),
        sample_union_by_measurement={
            k: by_key[k] for k in ("only_known", "only_unknown", "known_and_unknown")
        },
        joint=[
            dict(P=p_state, O=o_state, cid_minutes=n)
            for (p_state, o_state), n in sorted(joint.items())
        ],
    )


def audit_day(root, variant, day=1):
    home = account_home(root / "quoter", variant)
    campaign_start = json.loads((home / "campaign.json").read_bytes())["start_minute"]
    start, end = campaign_day(campaign_start, day)
    universe, probes, probe_states, tape, breadth = (Counter() for _ in range(5))
    roster = set()
    recorded_book_minutes = set()
    placements = {m: set() for m in MODELS}
    samples = {m: {} for m in MODELS}
    books = {m: {} for m in MODELS}
    sample_evidence = {m: Counter() for m in MODELS}
    decisions = Counter()
    source_issues = Counter()
    strategy_probes = Counter()
    tape_unavailable_at_accounting = []
    tape_edges = {}
    with closing(read_only(home / "paper.sqlite")) as db:
        db.execute("BEGIN")
        rows = db.execute(
            "SELECT d.minute,d.reason,d.payload,a.records,a.audit FROM decisions d "
            "JOIN accounted a USING(minute) WHERE d.minute>=? AND d.minute<? ORDER BY d.minute",
            (start, end),
        ).fetchall()
        if [row[0] for row in rows] != list(range(start, end)):
            raise ValueError(
                f"Campaign day {day} [{start}, {end}) not accounted in full: {len(rows)}/1440"
            )

    for tick, reason, decision, logs, audit in rows:
        d, a = unpack(decision), unpack(audit)
        decisions[reason] += 1
        roster.update((tick, cid) for cid in d["roster"])
        for event in unpack(logs):
            if event["kind"] not in ("quote", "sample"):
                continue
            model, key = event["model"], (tick, event["cid"])
            if event["kind"] == "quote":
                if key in placements[model] or event["ts_ms"] != tick * 60000:
                    raise ValueError(f"Duplicate or mistimed placement {model} {key}")
                placements[model].add(key)
                continue
            status = event["status"]
            if (
                status not in SAMPLE_STATES
                or key in samples[model]
                or event["ts_ms"] != tick * 60000 + 30000
                or (status == "unknown") != (event["reward_usd"] is None)
                or (status == "no_live_order" and event["reward_usd"] != 0)
            ):
                raise ValueError(f"Inconsistent sample {model} {key}")
            samples[model][key] = status
            book_ms = event.get("book_ms")
            if "book_ms" not in event:
                book = "book_timestamp_not_recorded"
            elif book_ms is None:
                book = "no_book_timestamp"
            elif book_ms < tick * 60000:
                book = "book_before_placement"
            elif book_ms <= event["ts_ms"]:
                book = "book_from_placement_to_sample"
            else:
                raise ValueError(f"Book newer than sample at {model} {key}")
            books[model][key] = book
            sample_evidence[model][f"{status}/{book}"] += 1
            if status == "known":
                amount = "zero" if event["reward_usd"] == 0 else "positive"
                sample_evidence[model][f"observed_reward_{amount}"] += 1

        slot = root / "slots" / f"{tick}.json"
        try:
            source = json.loads(slot.read_bytes())
            if not isinstance(source, dict):
                raise ValueError(f"Invalid book receipt at {tick}")
        except FileNotFoundError:
            source = None
        if source is not None and source["minute"] != tick:
            raise ValueError(f"Wrong book receipt at {tick}")
        raw = (root / "minutes" / f"{tick}.jsonl.zst").is_file()
        if (source is not None and "both_books" in source) != raw:
            raise ValueError(f"Book file and coverage disagree at {tick}")
        if raw:
            recorded_book_minutes.add(tick)
            if not 0 <= source["both_books"] <= source["eligible"]:
                raise ValueError(f"Invalid book coverage counts at {tick}")
            universe.update(
                raw_minutes=1,
                listed_cid_minutes=source["eligible"],
                paired_cid_minutes=source["both_books"],
                zero_pair_minutes=source["both_books"] == 0,
                current_complete=source["universe_closed"],
                multi_complete=source["multi_closed"],
                both_lists_complete=source["universe_closed"]
                and source["multi_closed"],
            )
        elif source is None:
            source_issues["no_slot_receipt"] += 1
        else:
            if source.get("complete") or not source["reason"]:
                raise ValueError(f"Invalid missing-book receipt at {tick}")
            source_issues[source["reason"]] += 1
        probe = read_receipt(root / "quoter", tick)
        probe_states[probe["status"] if probe else "no_receipt"] += 1
        if probe:
            probes.update(
                requested=probe["requested_markets"], accepted=probe["valid_pairs"]
            )
        eligible = {
            row["cid"]
            for row in d["rows"]
            if row.get("eligible") and row.get("selected", True)
        }
        if "targeted_pairs_before_cutoff" in a:
            accepted = a["targeted_pairs_before_cutoff"]
            booked = (
                set(probe["markets"])
                if probe and probe["status"] in ("complete", "partial")
                else set()
            )
            if accepted != len({row["cid"] for row in d["rows"]} & booked):
                raise ValueError(
                    f"Account and sealed targeted books disagree at {tick}"
                )
            strategy_probes.update(
                minutes_with_probe_audit=1,
                eligible_cid_minutes=len(eligible),
                eligible_with_sealed_targeted_pair=len(eligible & booked),
            )
        else:
            strategy_probes.update(
                minutes_without_probe_audit=1,
                eligible_cid_minutes_without_probe_audit=len(eligible),
            )
        trade = print_receipt(root, tick)
        if trade is not None and not (
            trade["bracket_older_s"]
            < tick * 60
            < (tick + 1) * 60
            <= trade["bracket_latest_s"]
        ):
            raise ValueError(
                f"Public tape not confirmed by later and earlier prints at {tick}"
            )
        available = a["public_prints_available"]
        if type(available) is not bool:
            raise ValueError(f"Invalid public tape availability at {tick}")
        if available and trade is None:
            raise ValueError(f"Accounted public tape is missing at {tick}")
        sealed = trade["sealed_at_ms"] if trade is not None else None
        if trade is not None and (
            type(sealed) is not int or sealed < (tick + 1) * 60000
        ):
            raise ValueError(f"Invalid public tape seal time at {tick}")
        if a["print_sealed_ms"] != (sealed if available else None):
            raise ValueError(f"Accounted public tape time differs at {tick}")
        if tick in (start, end - 1):
            tape_edges["first" if tick == start else "last"] = (
                None
                if trade is None
                else {
                    name: trade[name]
                    for name in (
                        "minute",
                        "sealed_at_ms",
                        "bracket_older_s",
                        "bracket_latest_s",
                    )
                }
            )
        unmatched = len(a["unmatched_markets"])
        tape.update(
            complete_minutes=trade is not None,
            available_at_accounting=available,
            minutes_with_unmatched_watched_markets=bool(unmatched),
            unmatched_watched_cid_minutes=unmatched,
        )
        if not available:
            tape_unavailable_at_accounting.append(
                dict(
                    minute=tick,
                    watched_cids=unmatched,
                    eventually_sealed_ms=sealed,
                )
            )

    measured_breadth_minutes = 0
    confirmed_empty_lists = 0
    breadth_ticks = set()
    with closing(read_only(root / "quoter" / "paper.sqlite")) as base:
        base.execute("BEGIN")
        accounted_ticks = {
            tick
            for (tick,) in base.execute(
                "SELECT minute FROM accounted WHERE minute>=? AND minute<?",
                (start, end),
            )
        }
        for tick, complete, blob in base.execute(
            "SELECT minute,list_complete,totals FROM breadth WHERE minute>=? AND minute<?",
            (start, end),
        ):
            breadth_ticks.add(tick)
            b = unpack(blob)
            breadth["minutes"] += 1
            if b == {} and complete == 0:
                # The account writes this row even when it had no source snapshot.
                continue
            if tick not in recorded_book_minutes:
                raise ValueError(
                    f"Base account observed breadth without archived books at {tick}"
                )
            counts = [b.get(k) for k in ("listed", "scored", "unknown")]
            if (
                complete not in (0, 1)
                or any(type(n) is not int or n < 0 for n in counts)
                or counts[0] != counts[1] + counts[2]
            ):
                raise ValueError(f"Competition-score coverage inconsistent at {tick}")
            listed, scored, unknown = counts
            measured_breadth_minutes += 1
            confirmed_empty_lists += int(bool(complete) and listed == 0)
            breadth.update(listed=listed, score_known=scored, score_unknown=unknown)

    # A commits these rows atomically. B/V can close before A accounts the same minute.
    if breadth_ticks != accounted_ticks:
        tick = min(breadth_ticks ^ accounted_ticks)
        raise ValueError(f"Base account and breadth ledger disagree at {tick}")
    if variant == "A" and len(breadth_ticks) != end - start:
        raise ValueError("Base account day is no longer fully accounted")

    # Preserve the published format of days whose tape, slots and ledger rows
    # were all present. On incomplete days, counts below have explicit denominators.
    expected = end - start
    missing_tape = expected - tape["complete_minutes"]
    missing_breadth_rows = expected - breadth["minutes"]
    if (
        missing_tape
        or missing_breadth_rows
        or not measured_breadth_minutes
        or source_issues["no_slot_receipt"]
        or source_issues["disk_guard"]
    ):
        tape.update(
            missing_receipt_minutes=missing_tape,
            sealed_but_unavailable_at_accounting_minutes=tape["complete_minutes"]
            - tape["available_at_accounting"],
        )
        universe.setdefault("raw_minutes", 0)
        universe["missing_raw_minutes"] = expected - universe["raw_minutes"]
        breadth.setdefault("minutes", 0)
        breadth.update(
            minutes_with_counts=measured_breadth_minutes,
            minutes_with_empty_payload=breadth["minutes"] - measured_breadth_minutes,
            minutes_not_yet_accounted_by_base=missing_breadth_rows,
            confirmed_empty_listing_minutes=confirmed_empty_lists,
        )
    unique_book_evidence = Counter()
    for key in books["P"].keys() | books["O"].keys():
        observed = [m for m in MODELS if key in books[m]]
        book_states = sorted({books[m][key] for m in observed})
        reward_states = sorted({samples[m][key] for m in observed})
        unique_book_evidence["+".join(reward_states) + "/" + "+".join(book_states)] += 1
    return dict(
        strategy=variant,
        start_minute=start,
        end_exclusive_minute=end,
        accounted_minutes=len(rows),
        book_coverage=universe,
        no_raw_book_reason=source_issues,
        tape=tape,
        decisions=decisions,
        tape_edges=tape_edges,
        tape_unavailable_at_accounting=tape_unavailable_at_accounting,
        all_account_targeted_probes=probes,
        probe_minute_states=probe_states,
        strategy_targeted_probes=strategy_probes,
        observed_competition_across_listed_markets=breadth,
        paper=sample_counts(roster, placements, samples),
        sample_evidence=sample_evidence,
        unique_cid_minute_book_and_reward_states=unique_book_evidence,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strategy", choices=("A", "B", "V"), required=True)
    parser.add_argument(
        "--day", type=int, default=1, help="1-based day since this account started"
    )
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    if args.day < 1:
        parser.error("--day must be positive")
    print(
        json.dumps(
            audit_day(args.root, args.strategy, args.day), indent=2, sort_keys=True
        )
    )
