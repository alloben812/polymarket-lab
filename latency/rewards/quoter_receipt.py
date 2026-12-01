"""Read one live decision, P/O accounting and the shared public probe for all three strategies."""

import argparse
from contextlib import closing
from hashlib import sha256
import json
import sqlite3

from .quoter import HOME
from .quoter_probe import read_receipt
from .quoter_store import unpack
from .quoter_variants import START, STRATEGIES, account_home


def minute_receipt(home, tick):
    rosters, accounts = {}, {}
    for name in ("A", *STRATEGIES):
        path = account_home(home, name) / "paper.sqlite"
        if not path.exists():
            accounts[name] = {"state": "missing_ledger"}
            continue
        with closing(
            sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
        ) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            decision = db.execute(
                "SELECT reason,payload FROM decisions WHERE minute=?", (tick,)
            ).fetchone()
            result = db.execute(
                "SELECT records,audit FROM accounted WHERE minute=?", (tick,)
            ).fetchone()
        if not decision:
            accounts[name] = {"state": "no_decision"}
            continue
        reason, blob = decision
        d = unpack(blob)
        rows = {r["cid"]: r for r in d["rows"]}
        roster = rosters[name] = set(d["roster"])
        fields = dict(
            state="accounted" if result else "waiting_for_accounting",
            reason=reason,
            source_minute=d["source_minute"],
            source_finished_ms=d["source_finished_ms"],
            evaluated_ms=d["evaluated_ms"],
            intent_persisted_ms=d.get("intent_persisted_ms"),
            intent_sha256=d.get("intent_sha256"),
            decision_blob_sha256=sha256(blob).hexdigest(),
            roster_count=len(roster),
            proposed_collateral_usd=round(
                sum(r["collateral"] for r in rows.values() if r.get("eligible")), 8
            ),
            roster=[
                dict(
                    cid=c,
                    slug=rows.get(c, {}).get("slug"),
                    eligible=rows.get(c, {}).get("eligible"),
                    decision_mid=rows.get(c, {}).get("mid"),
                    **d.get("selection_inputs", {}).get(c, {}),
                )
                for c in d["roster"]
            ],
        )
        if result:
            logs, audit = map(unpack, result)
            fields.update(
                public_prints_available=audit["public_prints_available"],
                unmatched_markets=audit["unmatched_markets"],
                targeted_pairs=audit["targeted_pairs_before_cutoff"],
                audit_sha256=sha256(result[1]).hexdigest(),
                models={},
            )
            for model, state in audit["summary"].items():
                records = [r for r in logs if r["model"] == model]
                samples = [r for r in records if r["kind"] == "sample"]
                known = [
                    r["reward_usd"] for r in samples if r["reward_usd"] is not None
                ]
                fields["models"][model] = dict(
                    capital_limit_usd=state["paper_capital_limit_usd"],
                    locked_usd=state["locked_usd"],
                    free_usd=state["free_usd"],
                    placements=sum(r["kind"] == "quote" for r in records),
                    fills=sum(r["kind"] == "fill" for r in records),
                    samples=len(samples),
                    known_samples=len(known),
                    formula_reward_observed_usd=sum(known) if known else None,
                    complete_reward_observation=bool(samples)
                    and len(samples) == len(known),
                )
        accounts[name] = fields
    probe = read_receipt(home, tick)
    return dict(
        minute=tick,
        accounts=accounts,
        overlap={
            f"{i}/{j}": len(rosters[i] & rosters[j])
            for i, j in (("A", "B"), ("A", "V"), ("B", "V"))
            if i in rosters and j in rosters
        },
        union=len(set.union(*rosters.values())) if rosters else None,
        probe={k: v for k, v in probe.items() if k != "markets"} if probe else None,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--minute",
        type=int,
        default=START,
        help="UTC Unix minute; default is the registered B/V start.",
    )
    print(
        json.dumps(
            minute_receipt(HOME, cli.parse_args().minute), ensure_ascii=False, indent=2
        )
    )
