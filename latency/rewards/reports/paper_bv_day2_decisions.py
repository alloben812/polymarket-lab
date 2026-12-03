"""Reconcile the December 2 UTC paper B/V decisions and their common books."""

from collections import Counter, defaultdict
from contextlib import ExitStack, closing
from hashlib import sha256
import json

from latency.book_gate.part_b_net import transfer_lock
from latency.rewards.age_spread import read_only
from latency.rewards.quoter import HOME
from latency.rewards.quoter_account import print_receipt
from latency.rewards.quoter_probe import read_receipt
from latency.rewards.quoter_store import unpack
from latency.rewards.quoter_variants import (
    START,
    account_home,
    qualifies,
    verify_decision,
)
from latency.rewards.selection_capital import report as capital_report
from latency.run import DATA

FIRST = 29936160
END = 29937600
NAMES = ("B", "V", "B+V")


def decision_rows(db, name, tick, raw, seen, why, rosters, proof):
    decision = verify_decision(db, tick, raw, seen, why, name)
    assert why == "sealed" and decision["strategy"] == name
    proof.update(f"{tick}/{seen}/{why}/".encode() + sha256(raw).digest())
    source = decision["source_minute"]
    assert source in (tick - 1, tick - 2)
    assert decision["source_finished_ms"] <= decision["evaluated_ms"] < tick * 60000
    hour = tick - tick % 60
    assert decision["ranked_minute"] == hour
    selected = set(decision["roster"])
    inputs = decision["selection_inputs"]
    assert len(decision["roster"]) == len(selected) and inputs.keys() == selected
    assert rosters.setdefault(hour, inputs) == inputs
    if tick == hour:
        assert not selected or decision["list_complete"]
        assert all(qualifies(row, name) for row in inputs.values())
    rows = {row["cid"]: row for row in decision["rows"]}
    assert len(rows) == len(decision["rows"]) and rows.keys() <= selected
    states = {cid: ("missing", None, None, None) for cid in selected}
    for cid, row in rows.items():
        assert 0 <= tick * 60000 - row["book_ms"] <= 120000
        assert not row["eligible"] or row["mid"] is not None
        if row["eligible"]:
            state = "eligible"
        elif row["mid"] is None:
            state = "no_mid"
        else:
            state = "priced_rejected"
        states[cid] = state, row.get("reason"), row["book_ms"], row["mid"]
    return source, states


def placement_states(tick, roster, records):
    orders, samples = set(), {}
    for event in unpack(records):
        if event["kind"] not in ("quote", "sample"):
            continue
        key = event["model"], event["cid"]
        assert event["cid"] in roster
        if event["kind"] == "quote":
            assert key not in orders and event["ts_ms"] == tick * 60000
            orders.add(key)
        else:
            assert key not in samples and event["ts_ms"] == tick * 60000 + 30000
            state, amount = event["status"], event["reward_usd"]
            assert state in ("unknown", "no_live_order", "known") and (
                state == "unknown"
            ) == (amount is None)
            assert state != "no_live_order" or amount == 0
            samples[key] = (
                ("positive" if amount > 0 else "zero") if state == "known" else state
            )
    assert samples.keys() <= orders
    result = {cid: set() for cid in roster}
    for model, cid in orders:
        result[cid].add(samples.get((model, cid), "no_sample"))
    return result


def report(start=FIRST, end=END):
    if start % 60 or end % 60 or start >= end:
        raise ValueError("expected an interval of whole UTC hours")
    sql = """SELECT d.minute,d.observed_ms,d.reason,d.payload,a.audit,a.records FROM decisions d
             JOIN accounted a USING(minute) WHERE d.minute>=? AND d.minute<? ORDER BY d.minute"""
    stats = {n: defaultdict(Counter) for n in NAMES}
    sources = {n: {} for n in NAMES}
    rosters = {n: {} for n in NAMES[:2]}
    proof = {n: sha256() for n in NAMES[:2]}
    tape_missing = {n: [] for n in NAMES[:2]}
    source_age, late_books, tapes = Counter(), Counter(), Counter()
    uses = Counter()
    aged = {name: [] for name in NAMES}
    unpriced_times = {name: [] for name in NAMES}
    quote_groups = {name: Counter() for name in (*NAMES, "A+B+V")}
    hourly = {}
    with ExitStack() as ctx:
        dbs = {
            n: ctx.enter_context(
                closing(read_only(account_home(HOME, n) / "paper.sqlite"))
            )
            for n in ("A", "B", "V")
        }
        for db in dbs.values():
            db.execute("BEGIN")
            assert db.execute(
                "SELECT count(*) FROM accounted WHERE minute>=? AND minute<?",
                (start, end),
            ).fetchone() == (end - start,)
        cursors = {n: db.execute(sql, (start, end)) for n, db in dbs.items()}
        for tick in range(start, end):
            tape = print_receipt(HOME.parent, tick)
            assert (
                tape
                and tape["complete"]
                and tape["bracket_older_s"]
                < tick * 60
                < (tick + 1) * 60
                <= tape["bracket_latest_s"]
            )
            probe = read_receipt(HOME, tick)
            pairs = set()
            if probe and probe["status"] in ("complete", "partial"):
                assert (
                    tick * 60000 + 29000
                    <= probe["sent_ms"]
                    <= probe["received_ms"]
                    <= tick * 60000 + 30000
                )
                pairs = set(probe["markets"])
            late_books[probe["status"] if probe else "no_receipt"] += 1
            per = {}
            placed = {}
            minutes = set()
            for n, db in dbs.items():
                t, seen, why, raw, audit, records = next(cursors[n])
                assert t == tick
                if n == "A":
                    primary = verify_decision(db, t, raw, seen, why, n)
                    placed[n] = placement_states(t, primary["roster"], records)
                    continue
                source, states = decision_rows(
                    db, n, t, raw, seen, why, rosters[n], proof[n]
                )
                minutes.add(source)
                per[n] = states
                placed[n] = placement_states(t, states, records)
                accounting = unpack(audit)
                if not accounting["public_prints_available"]:
                    tape_missing[n].append(t)
                assert accounting["print_sealed_ms"] == (
                    tape["sealed_at_ms"]
                    if accounting["public_prints_available"]
                    else None
                )
                assert accounting["targeted_pairs_before_cutoff"] == sum(
                    cid in pairs and data[0] != "missing"
                    for cid, data in states.items()
                )
            assert minutes == {source}
            source_age[tick - source] += 1
            uses[source] += 1
            shared = per["B"].keys() & per["V"].keys()
            assert all(per["B"][cid] == per["V"][cid] for cid in shared)
            per["B+V"] = per["B"] | per["V"]
            for name, members in (
                ("B", "B"),
                ("V", "V"),
                ("B+V", "BV"),
                ("A+B+V", "ABV"),
            ):
                joint = defaultdict(set)
                for member in members:
                    for cid, observations in placed[member].items():
                        joint[cid].update(observations)
                quote_groups[name].update(
                    "+".join(sorted(x)) if x else "no_quote" for x in joint.values()
                )
            for n, states in per.items():
                counts = stats[n]
                minute = Counter(row[0] for row in states.values())
                if minute["eligible"]:
                    label = "eligible"
                elif minute["priced_rejected"]:
                    label = "priced_rejected"
                elif states:
                    label = "unpriced"
                    unpriced_times[n].append(tick)
                else:
                    label = "empty"
                counts["minute"][label] += 1
                counts["market_minutes"].update(minute)
                for cid, (state, reason, book_ms, mid) in states.items():
                    if mid is not None:
                        aged[n].append(tick * 60000 - book_ms)
                    if state in ("no_mid", "priced_rejected"):
                        counts["row_rejections"][reason] += 1
                    sources[n].setdefault((source, cid), set()).add(state)
                    if state == "eligible":
                        counts["eligible_at_30s"][
                            "with_pair" if cid in pairs else "without_pair"
                        ] += 1
            if tick in (start, end - 1):
                tapes[str(tick)] = tape["sealed_at_ms"]
        for n in ("B", "V"):
            db = dbs[n]
            audit = capital_report(db, start, end, campaign_start=START, variant=n)
            assert (
                len(audit["calendar_selections"])
                == len(rosters[n])
                == (end - start) // 60
            )
            hourly[n] = {
                "models": audit["models"],
                "hours": [
                    [
                        ((r["minute"] - start) // 60),
                        len(r["roster"]),
                        r["status"],
                        *[
                            sum(
                                outcome == "insufficient_free_capital"
                                for outcome in r["outcomes"][m].values()
                            )
                            if "outcomes" in r
                            else None
                            for m in ("P", "O")
                        ],
                    ]
                    for r in audit["calendar_selections"]
                ],
            }
    for n in NAMES:
        assert sum(stats[n]["minute"].values()) == end - start
        stats[n]["source_market_states"] = Counter(
            "+".join(sorted(states)) for states in sources[n].values()
        )
        stats[n]["unique_markets"] = len({cid for _, cid in sources[n]})
        stats[n]["priced_book_age_ms_min_max"] = (
            [min(aged[n]), max(aged[n])] if aged[n] else None
        )
    return dict(
        window=[start, end],
        quote_groups=quote_groups,
        stats=stats,
        decision_sha256={n: h.hexdigest() for n, h in proof.items()},
        hourly=hourly,
        targeted_probe=late_books,
        source_age_minutes=source_age,
        source_count_by_times_used=Counter(uses.values()),
        nonempty_unpriced_minutes=unpriced_times,
        public_tape_missing_at_accounting=tape_missing,
        first_last_tape_sealed_ms=tapes,
    )


if __name__ == "__main__":
    with transfer_lock(DATA):
        print(json.dumps(report(), indent=2, sort_keys=True))
