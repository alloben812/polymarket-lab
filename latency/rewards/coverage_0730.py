"""Verify ten sealed C-12/C-13 minutes and three recovery minutes, offline."""

from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime, UTC
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

import zstandard

from .capture import records
from .quoter_probe import account_decision, read_receipt, read_sample, receipt_path
from .quoter_store import unpack
from .quoter_variants import account_home

ROOT = Path(__file__).resolve().parents[1] / "data/rewards"
START = int(datetime(2026, 12, 1, 7, 30, tzinfo=UTC).timestamp()) // 60
END = START + 10


def utc(ms):
    return datetime.fromtimestamp(ms / 1000, UTC).isoformat(timespec="milliseconds")


def seal(path):
    return sha256(path.read_bytes()).hexdigest()


def public_minute(tick):
    slot_path = ROOT / "slots" / f"{tick}.json"
    slot = json.loads(slot_path.read_bytes())
    raw = ROOT / "minutes" / f"{tick}.jsonl.zst"
    with records(raw, skip_books=True) as stream:
        ends = [row for row in stream if row["type"] == "end"]
    if len(ends) != 1 or any(
        slot.get(k) != v for k, v in ends[0].items() if k != "type"
    ):
        raise ValueError(f"minute seal differs at {tick}")
    probe = read_receipt(ROOT / "quoter", tick)
    accepted = read_sample(ROOT / "quoter", tick)
    if len(accepted) != probe["valid_pairs"]:
        raise ValueError(f"probe timing or pair count differs at {tick}")
    return dict(
        minute_utc=utc(tick * 60000),
        current_complete=slot["universe_closed"],
        multi_complete=slot["multi_closed"],
        eligible=slot["eligible"],
        pairs=slot["both_books"],
        sweep_sealed_utc=utc(slot["finished_ms"]),
        books_complete=slot["books_complete"],
        sweep_errors=slot["errors"],
        probe_status=probe["status"],
        requested=probe["requested_markets"],
        received_utc=utc(probe["received_ms"]) if probe["received_ms"] is not None else None,
        accepted=len(accepted),
        minute_sha256=seal(raw),
        probe_sha256=seal(receipt_path(ROOT / "quoter", tick)),
    )


def counters(states):
    return {k: len(v) for k, v in sorted(states.items())}


def main():
    minutes = {t: public_minute(t) for t in range(START, END + 3)}
    for t in minutes:
        tape = ROOT / "trades" / f"{t}.json.zst"
        raw = tape.read_bytes()
        trades = json.loads(zstandard.ZstdDecompressor().decompress(raw))
        if (
            trades["minute"] != t
            or not trades["bracket_older_s"]
            < t * 60
            < (t + 1) * 60
            <= trades["bracket_latest_s"]
        ):
            raise ValueError("wrong independent trade tape")
        minutes[t].update(
            trades_sha256=sha256(raw).hexdigest(),
            trades_complete=trades["complete"],
            rewarded_prints=len(trades["rewarded_prints"]),
            unresolved_other_rows=trades["unresolved_other_rows"],
        )
    by_account = {}
    global_states = defaultdict(set)
    requests = defaultdict(set)
    for variant in "ABV":
        db = account_home(ROOT / "quoter", variant) / "paper.sqlite"
        with closing(
            sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)
        ) as conn:
            rows = conn.execute(
                "SELECT minute,records,audit FROM accounted WHERE minute>=? AND minute<? ORDER BY minute",
                (START, END + 3),
            ).fetchall()
        if [row[0] for row in rows] != list(minutes):
            raise ValueError(f"incomplete account {variant}")
        model_totals = {m: Counter() for m in "PO"}
        distinct = defaultdict(set)
        inputs = sha256()
        probe_totals = Counter()
        for t, ledger, audit in rows:
            requested = {r["cid"] for r in account_decision(db.parent, t)}
            requests[t].update(requested)
            accepted = set(read_sample(ROOT / "quoter", t)) & requested
            if t < END:
                inputs.update(sha256(ledger).digest() + sha256(audit).digest())
                probe_totals.update(requested=len(requested), accepted=len(accepted))
            counts = {m: Counter() for m in "PO"}
            for event in unpack(ledger):
                if event["kind"] != "sample":
                    continue
                if event["ts_ms"] != t * 60000 + 30000:
                    raise ValueError("sample at unexpected time")
                state = event["status"]
                model = event["model"]
                counts[model][state] += 1
                if t < END:
                    model_totals[model][state] += 1
                    key = (t, event["cid"])
                    distinct[state].add(key)
                    global_states[state].add(key)
            proof = unpack(audit)
            if proof["public_prints_available"] != minutes[t]["trades_complete"]:
                raise ValueError("account and independent tape coverage disagree")
            minutes[t].setdefault("account_samples", {})[variant] = dict(
                models=counts,
                requested=len(requested),
                accepted=len(accepted),
                targeted_pairs_in_decision=proof["targeted_pairs_before_cutoff"],
                unmatched_market_minutes=len(proof["unmatched_markets"]),
            )
        by_account[variant] = dict(
            model_samples=model_totals,
            distinct_market_minutes=counters(distinct),
            accounted_minutes=END - START,
            targeted_probes=probe_totals,
            ledger_audit_digest=inputs.hexdigest(),
        )
    if any(len(requests[t]) != v["requested"] for t, v in minutes.items()):
        raise ValueError("union of account targets differs from sealed probe")
    print(
        json.dumps(
            dict(
                window=[minutes[t] for t in range(START, END)],
                next_minutes=[minutes[t] for t in range(END, END + 3)],
                account_totals=by_account,
                distinct_market_minutes=counters(global_states),
            ),
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
