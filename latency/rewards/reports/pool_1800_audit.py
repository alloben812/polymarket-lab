"""Reproduce the saved pool, listings, pre-minute decisions and paper ledgers for 18 UTC."""

from collections import Counter, defaultdict
from contextlib import ExitStack, closing
from itertools import groupby
import fcntl
import io
import json

import zstandard

from latency.rewards.age_spread import read_only
from latency.rewards.quoter_account import print_receipt
from latency.rewards.quoter_probe import read_sample
from latency.rewards.quoter_store import unpack
from latency.rewards.protocol_report import multi_rate
from latency.rewards.quoter_variants import account_home, verify_decision
from latency.rewards.reports.brenda_1600 import HOME, ROOT, prices
from latency.rewards.reports.verify_pool_hour import verify

START = 29937240
FOLLOW = {
    "Lisnard": "0x01275189fd3299c35e88752bc2fbac3877000000000000000000000000000000",
    "Gukesh": "0xb8b5ba728577c752f2147f8a15a1710b39c70bafe5fa9536159725c7f09779c4",
}


def runs(series):
    """Inclusive endpoints of contiguous identical states in a minute-indexed series."""
    return [
        [group[0][0], group[-1][0], state]
        for state, rows in groupby(series, key=lambda row: row[1])
        if (group := list(rows))
    ]


def scan(t):
    """Read two reward lists and identify both token books, including one-sided books."""
    state = {cid: [set(), set(), set()] for cid in FOLLOW.values()}
    needles = [cid.encode() for cid in state]
    slot = json.loads((ROOT / "slots" / f"{t}.json").read_bytes())
    assert slot["universe_closed"] and slot["multi_closed"]
    with (
        zstandard.open(ROOT / "minutes" / f"{t}.jsonl.zst", "rb") as raw,
        io.BufferedReader(raw) as lines,
    ):
        for line in lines:
            if not any(cid in line for cid in needles):
                continue
            row = json.loads(line)
            if row["type"] == "current":
                for m in row["configs"]:
                    if m["condition_id"] in state:
                        state[m["condition_id"]][0].add(m["total_daily_rate"])
            elif row["type"] == "multi":
                for m in row["markets"]:
                    if m["condition_id"] in state:
                        state[m["condition_id"]][1].add(multi_rate(m, t))
            elif row["type"] == "books":
                for b in row["books"]:
                    if b["market"] in state:
                        state[b["market"]][2].add(b["asset_id"])
    return {
        name: [sorted(a), sorted(b), len(books)]
        for name, cid in FOLLOW.items()
        for a, b, books in [state[cid]]
    }


def audit():
    counters, tape_totals, balances = (
        defaultdict(Counter),
        defaultdict(Counter),
        defaultdict(set),
    )
    states, probes, target, baskets, late_decisions = (
        defaultdict(list),
        defaultdict(list),
        defaultdict(list),
        {},
        {},
    )
    with (ROOT.parent / "archive-transfer.lock").open("rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        pool = verify(START)
        for off in range(60):
            for name, state in scan(START + off).items():
                states[name].append([off, state])
    late = {int(clock[-3:-1]) + 1 for clock in pool["no_pairs_by_30s"]}
    sql = """SELECT payload,observed_ms,reason,records,audit
             FROM decisions JOIN accounted USING(minute) WHERE minute=?"""
    with ExitStack() as ctx:
        dbs = {
            n: ctx.enter_context(
                closing(read_only(account_home(HOME, n) / "paper.sqlite"))
            )
            for n in "ABV"
        }
        for db in dbs.values():
            db.execute("BEGIN")
        for off in range(61):
            t = START + off
            period = "hour" if off < 60 else "19:00"
            tape = print_receipt(ROOT, t)
            assert (
                tape
                and tape["complete"]
                and tape["bracket_older_s"]
                < t * 60
                < (t + 1) * 60
                <= tape["bracket_latest_s"]
            )
            selected, priced, eligible, ages, sources = set(), set(), set(), [], set()
            for name, db in dbs.items():
                raw, ts, why, logs, proof = db.execute(sql, (t,)).fetchone()
                d = verify_decision(db, t, raw, ts, why, name)
                a = unpack(proof)
                assert why == "sealed" and a["public_prints_available"]
                roster = set(d["roster"])
                rows = {r["cid"]: r for r in d["rows"]}
                valid = {c for c, r in rows.items() if r["mid"] is not None}
                selected.update(roster)
                priced.update(valid)
                eligible.update(c for c in valid if rows[c]["eligible"])
                ages.extend(t * 60000 - rows[c]["book_ms"] for c in valid)
                sources.add(d["source_minute"] - START)
                counts = counters[f"{period}/{name}"]
                counts.update(
                    selected=len(roster),
                    priced=len(valid),
                    eligible=sum(rows[c]["eligible"] for c in valid),
                    prints=sum(tape["counts"].get(c, 0) for c in roster),
                )
                counts.update(r["kind"] for r in unpack(logs))
                for model, st in a["summary"].items():
                    balances[name + model].add(
                        (round(st["locked_usd"], 2), round(st["free_usd"], 2))
                    )
                if off in (0, 60):
                    assert d["ranked_minute"] == t
                    baskets.setdefault(name, []).append(roster)
                if name == "V" and off < 60:
                    for label, cid in FOLLOW.items():
                        r = rows.get(cid) or {}
                        assert cid in roster
                        exposed = any(
                            i["cid"] == cid
                            for st in a["summary"].values()
                            for i in st["open_inventory"]
                        )
                        target[label].append(
                            [
                                off,
                                d["source_minute"] - START,
                                r.get("mid"),
                                r.get("reason"),
                                r.get("collateral"),
                                exposed,
                                tape["counts"].get(cid, 0),
                                sum(p[1] == cid for p in tape["rewarded_prints"]),
                            ]
                        )
            count = sum(tape["counts"].get(c, 0) for c in selected)
            detail = sum(p[1] in selected for p in tape["rewarded_prints"])
            tape_totals[period].update(
                minutes=1,
                selected=len(selected),
                priced=len(priced),
                prints=count,
                detail=detail,
                eligible_prints=sum(tape["counts"].get(c, 0) for c in eligible),
            )
            if off in late:
                late_decisions[off] = [
                    sorted(sources),
                    len(priced),
                    len(selected),
                    min(ages),
                    max(ages),
                    count,
                    detail,
                ]

    for off in range(60):
        t = START + off
        sample = read_sample(HOME, t)
        for label, cid in FOLLOW.items():
            if cid in sample:
                p = sample[cid]
                probes[label].append(
                    [off, p["book_ms"], prices(p["yes_book"]), prices(p["no_book"])]
                )

    return dict(
        pool=pool,
        accounts=counters,
        market_minutes=tape_totals,
        late_decisions=late_decisions,
        locked_free={k: sorted(v) for k, v in balances.items()},
        target=target,
        probes=probes,
        listing={k: runs(v) for k, v in states.items()},
        selection={
            k: dict(
                old=len(a),
                new=len(b),
                retained=len(a & b),
                target_remaining=sorted(n for n, cid in FOLLOW.items() if cid in b),
            )
            for k, (a, b) in baskets.items()
        },
    )


if __name__ == "__main__":
    print(json.dumps(audit(), sort_keys=True, separators=(",", ":"), allow_nan=False))
