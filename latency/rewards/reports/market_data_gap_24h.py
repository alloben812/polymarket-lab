"""Audit a closed 24-hour C13 public-tape or book gap, with an explicit ledger cutoff.

From the Mac checkout, after each physical window has ended:
    latency/.venv/bin/python -m latency.rewards.reports.market_data_gap_24h tape --ledger-end 2026-12-04T03:05Z
    latency/.venv/bin/python -m latency.rewards.reports.market_data_gap_24h books --ledger-end 2026-12-04T03:08Z

For subsequent windows use --day with the day number. The prefix is checked against the
previous accepted receipt, while the account queries cover only the requested day.

The ledger end is exclusive. It can be advanced to the window end once all accounts
have the last row. Reads original receipt files and read-only SQLite databases.
"""

import argparse
from collections import Counter
from contextlib import closing
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import time

from latency.book_gate.part_b_net import transfer_lock
from latency.rewards.age_spread import read_only
from latency.rewards.quoter_account import print_receipt
from latency.rewards.quoter_receipt import HOME, account_home, unpack
from latency.rewards.window_coverage import minute
from latency.run import DATA

START = {
    "tape": minute("2026-12-03T03:24Z"),
    "books": minute("2026-12-03T03:28Z"),
}
FIRST_DAY_SHA256 = {
    "tape": "bd7431d10cf3be4071202d21214f5f8d5ffb12c41901fb321c3e9ab70d18cbac",
    "books": "ec1d3763500ecfa01030aebe0757b0f95b789975dc0ae06894f811b23e7f08f8",
}
SECOND_DAY_SHA256 = {
    "tape": "f97b4854cf43c692787f6c699adeee5835d51f11c713c52871499f75348aa95c",
    "books": "6a31591447d53b9e08107f45370170b3a4d01f33d1e8d0b3bb9e2df2602bad27",
}
THIRD_DAY_SHA256 = {
    "tape": "694180c99151b32a743e088cef4c05d1fdfff1641fd116ab1bce26b45ac16039",
    "books": "a9e253a46238c36c777e09170c57cb8555fd249736b81313e86e71ebb8600e1c",
}
FOURTH_DAY_SHA256 = {
    "tape": "0aa69f0e8ffc0738a2dbbea3ebb757223545275051182a062e43dfe395d36dad",
    "books": "171ce6506d58bc83d3f97dba6ce803af37d485eb1dde9e64db91d46828277932",
}
FIFTH_DAY_SHA256 = {
    "tape": "70c0ef20c7ca8857f107198eaf260ceee2439de822102dab633a92931a83dad0",
    "books": "974ba81ef994b442a250205d2e024d18695c50b06789751eb865b9eba0a98b7a",
}
SIXTH_DAY_SHA256 = {
    "tape": "805cd28d75d2f44fc6ea45e9ebca49f1dac35633e46e5149cad2a5d38b1cab7f",
    "books": "e4191e9c87f22ff0552c3d81a57282771942a818377e7d52a3f0d02346c5ddcc",
}
PREVIOUS_RECEIPTS = {
    1: ("First", "20261204-gap-{kind}-24h.json", FIRST_DAY_SHA256),
    2: ("Second", "20261205-gap-{kind}-second-24h.json", SECOND_DAY_SHA256),
    3: ("Third", "20261206-gap-{kind}-third-24h.json", THIRD_DAY_SHA256),
    4: ("Fourth", "20261207-gap-{kind}-fourth-24h.json", FOURTH_DAY_SHA256),
    5: ("Fifth", "20261208-gap-{kind}-fifth-24h.json", FIFTH_DAY_SHA256),
    6: ("Sixth", "20261209-gap-{kind}-sixth-24h.json", SIXTH_DAY_SHA256),
}
DAY = 1440
BALANCES = ("free_usd", "locked_usd", "inventory_cost_usd")


def utc(tick):
    return datetime.fromtimestamp(tick * 60, UTC).strftime("%Y-%m-%dT%H:%MZ")


def file_digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_slot(root, tick):
    path = root / "slots" / f"{tick}.json"
    if not path.exists():
        return None
    record = json.loads(path.read_bytes())
    if record["minute"] != tick:
        raise ValueError(f"Wrong book receipt minute in {path}")
    return record


def confirmed_tape(root, tick):
    receipt = print_receipt(root, tick)
    if receipt is not None and not (
        receipt["sealed_at_ms"] >= (tick + 1) * 60000
        and receipt["bracket_older_s"] < tick * 60
        and receipt["bracket_latest_s"] >= (tick + 1) * 60
    ):
        raise ValueError(f"Tape not bracketed and sealed at {utc(tick)}")
    return receipt


def physical_evidence(root, kind, start, end):
    books = root / "minutes"
    prior = start - 1
    if kind == "tape":
        previous = confirmed_tape(root, prior)
        if previous is None:
            raise ValueError(
                "Expected a complete tape receipt immediately before the window"
            )
        path = root / "trades" / f"{prior}.json.zst"
        predecessor = {"sealed_at_ms": previous["sealed_at_ms"]}
    else:
        previous = read_slot(root, prior)
        if not previous or not previous.get("both_books"):
            raise ValueError("Expected paired books immediately before the window")
        path = books / f"{prior}.jsonl.zst"
        predecessor = {
            k: previous[k]
            for k in ("both_books", "eligible", "complete", "finished_ms")
        }
    predecessor.update(minute=utc(prior), sha256=file_digest(path))

    return {"predecessor": predecessor, **physical_minutes(root, start, end)}


def physical_minutes(root, start, end):
    books = root / "minutes"
    tape_count = book_count = paired = 0
    absent_book_reasons = Counter()
    recent_books = []
    for tick in range(start, end):
        if confirmed_tape(root, tick) is not None:
            tape_count += 1
        slot = read_slot(root, tick)
        present = (books / f"{tick}.jsonl.zst").is_file()
        if present != (slot is not None and "both_books" in slot):
            raise ValueError(f"Raw book file and receipt disagree at {utc(tick)}")
        if present:
            book_count += 1
            paired += int(slot["both_books"] > 0)
            if tick < START["books"]:
                recent_books.append(utc(tick))
        else:
            absent_book_reasons[slot["reason"] if slot else "no_receipt"] += 1
    return {
        "complete_tape_minutes": tape_count,
        "missing_tape_minutes": end - start - tape_count,
        "raw_book_minutes": book_count,
        "minutes_with_book_pairs": paired,
        "missing_book_minutes": end - start - book_count,
        "missing_book_reasons": dict(absent_book_reasons),
        "book_minutes_before_book_gap": recent_books,
    }


def next_day_evidence(root, kind, start, end):
    first = START[kind]
    prefix_minutes = start - first
    prefix_days, remainder = divmod(prefix_minutes, DAY)
    if end != start + DAY or remainder or prefix_days not in PREVIOUS_RECEIPTS:
        raise ValueError("Window boundaries do not follow the registered gap")
    previous_day, name, digests = PREVIOUS_RECEIPTS[prefix_days]
    path = Path(__file__).with_name(name.format(kind=kind))
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != digests[kind]:
        raise ValueError(f"{previous_day}-day {kind} receipt changed")
    frozen = json.loads(raw)["physical"]
    prefix = physical_evidence(root, kind, first, start)
    missing_key = "missing_tape_minutes" if kind == "tape" else "missing_book_minutes"
    if prefix["predecessor"] != frozen["predecessor"]:
        raise ValueError(f"The last observed {kind} receipt before the gap changed")
    accepted_missing = frozen[missing_key] + frozen.get("verified_prefix", {}).get("missing_source_minutes", 0)
    if prefix[missing_key] != prefix_minutes or accepted_missing != prefix_minutes:
        raise ValueError(f"The first {kind} window no longer supports the {prefix_minutes}-minute gap")
    current = physical_minutes(root, start, end)
    return {
        **current,
        "predecessor": prefix["predecessor"],
        "verified_prefix": {
            "start_utc": utc(first),
            "end_exclusive_utc": utc(start),
            "missing_source_minutes": prefix[missing_key],
            "accepted_receipt_sha256": digest,
        },
        "source_missing_through_window": current[missing_key] == DAY,
    }


def balances(audit, model):
    summary = audit["summary"][model]
    return {name: summary[name] for name in BALANCES}


def account_evidence(strategy, start, end, ledger_end):
    reasons = Counter()
    has_roster = has_prices = priced_market_minutes = roster_market_minutes = 0
    public_tape = settlements = 0
    book_samples = {"P": Counter(), "O": Counter()}
    events = {"P": Counter(), "O": Counter()}
    changed = {"P": Counter(), "O": Counter()}
    marks = {"P": [], "O": []}
    with closing(read_only(account_home(HOME, strategy) / "paper.sqlite")) as db:
        db.execute("BEGIN")
        decisions = db.execute(
            "SELECT minute,reason,payload FROM decisions WHERE minute>=? AND minute<? ORDER BY minute",
            (start, end),
        )
        n = 0
        for tick, reason, data in decisions:
            if tick != start + n:
                raise ValueError(f"Missing {strategy} decision before {utc(tick)}")
            n += 1
            row = unpack(data)
            reasons[reason] += 1
            has_roster += bool(row["roster"])
            has_prices += bool(row["rows"])
            priced_market_minutes += len(row["rows"])
            roster_market_minutes += len(row["roster"])
        if n != end - start:
            raise ValueError(f"Missing {strategy} decisions: {n} of {end - start}")

        previous = db.execute(
            "SELECT audit FROM accounted WHERE minute=?", (start - 1,)
        ).fetchone()
        if previous is None:
            raise ValueError(f"Missing opening ledger for {strategy}")
        opening = unpack(previous[0])
        before = {m: balances(opening, m) for m in events}
        after = before.copy()
        account_rows = db.execute(
            "SELECT minute,audit,records FROM accounted WHERE minute>=? AND minute<? ORDER BY minute",
            (start, ledger_end),
        )
        accounted = 0
        for tick, raw_audit, raw_records in account_rows:
            if tick != start + accounted:
                raise ValueError(f"Missing {strategy} accounting before {utc(tick)}")
            accounted += 1
            audit = unpack(raw_audit)
            public_tape += audit["public_prints_available"]
            settlements += sum(row["kind"] == "settle" for row in audit["inputs"])
            for m in events:
                current = balances(audit, m)
                changed[m].update(k for k in BALANCES if current[k] != after[m][k])
                after[m] = current
            for event in unpack(raw_records):
                m, kind = event["model"], event["kind"]
                events[m][kind] += 1
                if kind == "sample":
                    book_samples[m][event["status"]] += 1
                if kind == "markout":
                    marks[m].append(
                        {
                            "horizon_min": event["horizon_min"],
                            "pnl_usd": event["pnl_usd"],
                        }
                    )
        if accounted != ledger_end - start:
            raise ValueError(
                f"{strategy} ledger has not reached requested end {utc(ledger_end)}"
            )

    return {
        "decisions": n,
        "reasons": dict(reasons),
        "minutes_with_roster": has_roster,
        "minutes_with_rows": has_prices,
        "roster_market_minutes": roster_market_minutes,
        "priced_market_minutes": priced_market_minutes,
        "accounted_minutes": accounted,
        "pending_minutes_at_cutoff": end - ledger_end,
        "minutes_with_tape_at_accounting": public_tape,
        "official_settlement_inputs": settlements,
        "models": {
            m: {
                "events": dict(events[m]),
                "recorded_fills": events[m]["fill"],
                "sample_states": dict(book_samples[m]),
                "markouts": marks[m],
                "opening": before[m],
                "closing_at_cutoff": after[m],
                "balance_changes_in_minutes": {k: changed[m][k] for k in BALANCES},
            }
            for m in events
        },
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", choices=tuple(START))
    cli.add_argument("--day", type=int, choices=range(1, max(PREVIOUS_RECEIPTS) + 2), default=1)
    cli.add_argument(
        "--ledger-end",
        type=minute,
        required=True,
        help="Exclusive observed ledger end in UTC",
    )
    args = cli.parse_args()
    start = START[args.source] + (args.day - 1) * DAY
    end = start + DAY
    if time.time() < end * 60:
        cli.error(f"The {args.source} window has not ended at {utc(end)}")
    if not start < args.ledger_end <= end:
        cli.error("--ledger-end must be inside the window or equal its exclusive end")
    with transfer_lock(DATA):
        check = physical_evidence if args.day == 1 else next_day_evidence
        evidence = check(HOME.parent, args.source, start, end)
    accounts = {
        s: account_evidence(s, start, end, args.ledger_end) for s in ("A", "B", "V")
    }
    print(
        json.dumps(
            {
                "source": args.source,
                "start_utc": utc(start),
                "end_exclusive_utc": utc(end),
                "elapsed_minutes": end - start,
                "ledger_end_exclusive_utc": utc(args.ledger_end),
                "last_accounted_in_check_utc": utc(args.ledger_end - 1),
                "physical": evidence,
                "accounts": accounts,
            },
            sort_keys=True,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
