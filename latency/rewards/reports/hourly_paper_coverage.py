"""Compare a closed reward hour, its online rosters, public receipts and paper ledgers."""

from collections import Counter, defaultdict
from contextlib import ExitStack, closing
import argparse
import json
from datetime import datetime, UTC
from latency.rewards.age_spread import read_only
from latency.rewards.quoter_account import print_receipt
from latency.rewards.hourly_pool_share import read_seal, method_key
from latency.rewards.quoter_receipt import HOME, account_home, unpack
from latency.rewards.quoter_variants import verify_decision


def check(start):
    coverage, tape_stats, balances = (
        defaultdict(Counter),
        defaultdict(Counter),
        defaultdict(set),
    )
    partial, rosters, event_log = [], defaultdict(list), Counter()
    empty_baskets = defaultdict(dict)
    folder = HOME.parent / "hourly_pool_share"
    method = method_key(
        json.loads((folder / "cohort.json").read_bytes())["source_sha256"]
    )
    late = set()
    for off in range(60):
        seal = read_seal(
            folder / "minutes" / method / f"{start + off}.json", start + off, method
        )
        if seal is None:
            raise ValueError(
                f"unavailable hourly census receipt at minute {start + off}"
            )
        observed = seal["bins"]["observed"]
        if not observed["metrics"]["empty"][0] or not seal["listing"]:
            print(
                "fixed cohort, minute, usable by end, reasons",
                off,
                observed["metrics"]["empty"][0],
                sorted(observed["counts"].items()),
            )
        if seal["bins"]["by_30s"]["metrics"]["empty"][0] == 0:
            late.add(off + 1)
        slot = json.loads((HOME.parent / "slots" / f"{start + off}.json").read_bytes())
        if (
            not (slot["universe_closed"] and slot["multi_closed"])
            or not slot["both_books"]
        ):
            partial.append(
                (
                    off,
                    slot["universe_closed"],
                    slot["multi_closed"],
                    slot["both_books"],
                    [e["stage"] for e in slot["errors"]],
                )
            )
    with ExitStack() as ctx:
        dbs = {
            n: ctx.enter_context(
                closing(read_only(account_home(HOME, n) / "paper.sqlite"))
            )
            for n in "ABV"
        }
        for name, db in dbs.items():
            db.execute("BEGIN")
            for t, raw in db.execute(
                "SELECT minute,payload FROM decisions WHERE minute % 60=0 AND minute<=?",
                (start + 60,),
            ):
                empty_baskets[t][name] = not unpack(raw)["roster"]
            recovery = db.execute(
                "SELECT minute,payload,observed_ms,reason FROM decisions WHERE minute=?",
                (start + 62,),
            ).fetchone()
            if recovery is not None:
                t, raw, observed_ms, reason = recovery
                decision = verify_decision(db, t, raw, observed_ms, reason, name)
                source = decision["source_minute"]
                slot_path = HOME.parent / "slots" / f"{source}.json"
                if source is not None and slot_path.exists():
                    slot = json.loads(slot_path.read_bytes())
                    print(
                        "hour plus two, account, source, list complete, source pairs, roster",
                        name,
                        source,
                        decision["list_complete"],
                        slot["both_books"],
                        len(decision["roster"]),
                    )
        for off in range(61):
            t = start + off
            label = "hour" if off < 60 else "next hour first minute"
            tape = print_receipt(HOME.parent, t)
            assert (
                tape
                and tape["complete"]
                and tape["bracket_older_s"]
                < t * 60
                < (t + 1) * 60
                <= tape["bracket_latest_s"]
            )
            selected, priced, eligible, sources, ages = set(), set(), set(), set(), []
            for n, db in dbs.items():
                p, obs, why, ev, a = db.execute(
                    """SELECT payload,observed_ms,reason,records,audit
                    FROM decisions JOIN accounted USING(minute) WHERE minute=?""",
                    (t,),
                ).fetchone()
                d = verify_decision(db, t, p, obs, why, n)
                if off == 60:
                    print(
                        "boundary, account, observed ms, source, complete, finished ms",
                        n,
                        obs,
                        d["source_minute"],
                        d["list_complete"],
                        d["source_finished_ms"],
                    )
                ac = unpack(a)
                assert why == "sealed" and ac["public_prints_available"]
                rows = [r for r in d["rows"] if r["mid"] is not None]
                chosen = set(d["roster"])
                if off in (0, 60):
                    rosters[n].append(chosen)
                selected.update(chosen)
                priced.update(r["cid"] for r in rows)
                eligible.update(r["cid"] for r in rows if r["eligible"])
                sources.add(d["source_minute"] - start)
                ages.extend(t * 60000 - r["book_ms"] for r in rows)
                coverage[label, n].update(
                    selected=len(chosen),
                    priced=len(rows),
                    eligible=sum(r["eligible"] for r in rows),
                    prints=sum(tape["counts"].get(c, 0) for c in chosen),
                )
                event_log.update(r["kind"] for r in unpack(ev))
                for m, state in ac["summary"].items():
                    balances[n, m].add(
                        tuple(round(state[k], 2) for k in ("locked_usd", "free_usd"))
                    )
            s = tape_stats[label]
            s.update(
                minutes=1,
                selected=len(selected),
                priced=len(priced),
                eligible=len(eligible),
                prints=sum(tape["counts"].get(c, 0) for c in selected),
                detailed=sum(p[1] in selected for p in tape["rewarded_prints"]),
                eligible_prints=sum(tape["counts"].get(c, 0) for c in eligible),
            )
            if "paper_pair_prints" in tape:
                s["supplementary_minutes"] += 1
                s["supplementary_prints"] += tape["paper_pair_prints"]
                if tape["paper_pair_prints"]:
                    print(
                        "additional minute, markets, prints",
                        off,
                        tape["paper_pair_markets"],
                        tape["paper_pair_prints"],
                    )
            if off in late or len(selected) != len(priced):
                print(
                    "decision, source, priced/selected, late previous sample, youngest/oldest ms",
                    off,
                    sorted(sources),
                    len(priced),
                    len(selected),
                    off in late,
                    (min(ages), max(ages)) if ages else None,
                )
    print("incomplete lists or zero pairs", partial)
    common = {t: v for t, v in empty_baskets.items() if len(v) == len(dbs)}
    print(
        "common hourly selections, all empty timestamps",
        len(common),
        sorted(t for t, v in common.items() if all(v.values())),
    )
    print("per account", [(k, dict(v)) for k, v in sorted(coverage.items())])
    print(
        "deduplicated markets and minutes",
        [(k, dict(v)) for k, v in sorted(tape_stats.items())],
    )
    print(
        "new baskets, retained, admitted",
        [(n, len(b), len(a & b), len(b - a)) for n, (a, b) in sorted(rosters.items())],
    )
    print(
        "ledger events",
        dict(event_log),
        "locked/free",
        [(k, sorted(v)) for k, v in sorted(balances.items())],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "hour", help="start of a full UTC hour, for example 2026-12-02T19:00Z"
    )
    start = datetime.strptime(parser.parse_args().hour, "%Y-%m-%dT%H:00Z").replace(
        tzinfo=UTC
    )
    check(int(start.timestamp()) // 60)
