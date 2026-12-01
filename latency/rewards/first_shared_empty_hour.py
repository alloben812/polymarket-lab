"""Verify all three 09:00 hourly rosters and the first six settled accounting minutes offline."""

from collections import Counter
from contextlib import closing
from datetime import UTC, datetime
from hashlib import sha256

from .capture import ROOT, records
from .coverage_0730 import seal, utc
from .quoter import MINUTE
from .quoter_selection import read_snapshot
from .quoter_store import unpack
from .quoter_variants import account_home, qualifies
from .roster_hour_receipt import read_only, trades, verify_decision
import json


START = int(datetime(2026, 12, 1, 9, tzinfo=UTC).timestamp()) // 60
STOP = START + 6
DAY = START - 9 * 60


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def public(t):
    raw = ROOT / "minutes" / f"{t}.jsonl.zst"
    slot = ROOT / "slots" / f"{t}.json"
    saved = json.loads(slot.read_bytes())
    with records(raw, skip_books=True) as series:
        ends = [r for r in series if r["type"] == "end"]
    check(len(ends) == 1 and all(saved[k] == v for k, v in ends[0].items() if k != "type"), "raw and slot differ")
    result = {k: saved[k] for k in ("eligible", "both_books", "universe_closed", "multi_closed", "errors", "requests")}
    result.update(minute_utc=utc(t * MINUTE), finished_utc=utc(saved["finished_ms"]), raw_sha256=seal(raw), slot_sha256=seal(slot))
    if t == START - 2:
        source = read_snapshot(raw, t, START * MINUTE, families=True)
        check(source["list_complete"], "earlier listing not complete")
        eligible = [r for r in source["markets"].values() if r["eligible"]]
        result["eligible_rows_before_portfolio_selection"] = {
            "A": len(eligible), **{n: sum(qualifies(r, n) for r in eligible) for n in "BV"}}
    if t == START - 1:
        with records(raw) as stream:
            start, page, end = stream
        check(start["type"] == "start" and page["type"] == "current" and end["type"] == "end", "unexpected source contents")
        result.update(first_current_page_configs=len(page["configs"]), first_current_received_utc=utc(page["received_ms"]))
        check(not result["universe_closed"] and not result["multi_closed"] and result["both_books"] == 0
              and any(e["stage"] == "current" and e["reason"] == "TimeoutError" for e in result["errors"]),
              "unexpected primary failure")
    return result


def account(name):
    dbfile = account_home(ROOT / "quoter", name) / "paper.sqlite"
    with closing(read_only(dbfile)) as db:
        db.execute("BEGIN")
        hourly = {}
        for t, at, reason, blob in db.execute(
                "SELECT minute,observed_ms,reason,payload FROM decisions "
                "WHERE minute>=? AND minute<=? AND minute%60=0 ORDER BY minute", (DAY, START)):
            d = verify_decision(db, t, blob, at, reason, name)
            check(reason == "sealed" and d["ranked_minute"] == t, "hour not fixed")
            hourly[t] = len(d["roster"])
        check(list(hourly) == list(range(DAY, START + 1, 60)), "incomplete common history")
        rows = db.execute(
            "SELECT d.minute,d.observed_ms,d.reason,d.payload,a.records,a.audit FROM decisions d "
            "JOIN accounted a USING(minute) WHERE d.minute>=? AND d.minute<? ORDER BY minute", (START, STOP)
        ).fetchall()
        check([r[0] for r in rows] == list(range(START, STOP)), "unaccounted interval")
        digest = sha256()
        kinds = Counter()
        first = full = None
        for t, at, reason, blob, ledger, aud in rows:
            d = verify_decision(db, t, blob, at, reason, name)
            a = unpack(aud)
            check(reason == "sealed" and not d["roster"] and not d["rows"] and d["ranked_minute"] == START
                  and a["public_prints_available"] and not a["unmatched_markets"], "missing or changed accounting")
            check(d["source_finished_ms"] <= d["evaluated_ms"] <= at < t * MINUTE, "input time")
            if t == START:
                check(d["source_minute"] == t-1 and not d["list_complete"], "unexpected selection source")
                first = utc(at)
            if d["list_complete"] and full is None:
                full = dict(decision_utc=utc(t * MINUTE), source_utc=utc(d["source_minute"] * MINUTE))
            kinds.update(r["kind"] for r in unpack(ledger))
            digest.update(b"".join(sha256(b).digest() for b in (blob, ledger, aud)))
        inventory = {m: dict(markets=len(s["open_inventory"]), cost_usd=round(s["inventory_cost_usd"], 8))
                     for m, s in a["summary"].items()}
        check(full and all(kinds[k] == 0 for k in ("quote", "fill", "sample")), "unexpected activity")
    return hourly, dict(selected_utc=first, first_complete_input_with_hourly_roster_still_empty=full,
                        accounted_minutes=len(rows), quotes=kinds["quote"], fills=kinds["fill"], samples=kinds["sample"],
                        other_events={k: v for k,v in kinds.items() if k not in ("quote", "fill", "sample")},
                        existing_inventory_at_end=inventory, ordered_decision_ledger_audit_sha256=digest.hexdigest())


def receipt():
    histories = {}
    accounts = {}
    for name in "ABV":
        histories[name], accounts[name] = account(name)
    counts = {utc(t * MINUTE): [histories[n][t] for n in "ABV"] for t in range(DAY, START+1, 60)}
    check([k for k, sizes in counts.items() if sizes == [0, 0, 0]] == [utc(START * MINUTE)], "earlier shared empty roster")
    return dict(accounted_start_utc=utc(START * MINUTE), accounted_stop_exclusive_utc=utc(STOP * MINUTE),
                hourly_roster_counts_A_B_V_since_common_start=counts,
                earlier_unused_source=public(START-2), actual_source=public(START-1),
                first_complete_following_source=public(START), public_tape=trades(ROOT, START, STOP), accounts=accounts)


if __name__ == "__main__":
    print(json.dumps(receipt(), ensure_ascii=False, indent=2, allow_nan=False))
