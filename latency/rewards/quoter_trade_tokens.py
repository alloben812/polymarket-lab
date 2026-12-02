"""Read pre-minute paper-market identities for the C-13 public trade continuation."""

from collections import defaultdict
from contextlib import closing
import json
import sqlite3
import zlib

from .capture import ASSET, ID
from .quoter_store import get, unpack
from .quoter_variants import STRATEGIES, account_home, verify_decision


def decision_rows(db, strategy, first, last):
    query = """SELECT minute,payload,observed_ms,reason FROM decisions
               WHERE minute BETWEEN ? AND ? AND reason='sealed' ORDER BY minute DESC"""
    for minute, raw, observed, reason in db.execute(query, (first, last)):
        d = verify_decision(db, minute, raw, observed, reason, strategy)
        if not (
            d["ranked_minute"] <= minute and d["ranked_minute"] // 60 == minute // 60
        ):
            raise ValueError("cross-hour roster")
        if not (0 < d["source_finished_ms"] <= d["evaluated_ms"] < minute * 60_000):
            raise ValueError("late paper decision inputs")
        yield d


def known_pairs(db, strategy, tick):
    # One read transaction keeps the checkpoint and the latest ledger minute in sync.
    db.execute("BEGIN")
    latest = db.execute("SELECT max(minute) FROM accounted").fetchone()[0]
    prior = db.execute(
        "SELECT audit FROM accounted WHERE minute<? ORDER BY minute DESC LIMIT 1",
        (tick,),
    ).fetchone()
    held = (
        {
            p["cid"]
            for a in unpack(prior[0])["summary"].values()
            for p in a.get("open_inventory", [])
        }
        if prior
        else set()
    )
    claims = defaultdict(set)
    if held and latest < tick:
        interest = get(db, "settlement_interest", {})
        for cid in held.intersection(interest):
            claims[cid].add(tuple(interest[cid]["tokens"]))

    def add_rows(decision, wanted):
        for row in decision["rows"]:
            cid = row["cid"]
            if cid not in wanted:
                continue
            if row.get("reason") == "source_conflict":
                claims[cid].add(())
                continue
            # A missing quote or a row received too late offers no new identity
            # evidence. Neither contradicts an earlier verified token pair.
            if row.get("book_ms") and 0 < row["book_ms"] <= decision["evaluated_ms"]:
                pair = row.get("tokens")
                if (
                    isinstance(pair, list)
                    and len(pair) == 2
                    and all(isinstance(t, str) for t in pair)
                ):
                    claims[cid].add(tuple(pair))

    start = tick - tick % 60
    for decision in decision_rows(db, strategy, start, tick):
        add_rows(decision, held | set(decision["roster"]))
    # During late gap-filling the current checkpoint may already contain future pairs.
    # Recover missing held identities only from earlier pre-boundary decisions.
    recover = held if latest is not None and latest >= tick else held - claims.keys()
    if recover:
        for decision in decision_rows(db, strategy, 0, start - 1):
            # A second, incompatible pair for a held CID invalidates both claims.
            add_rows(decision, recover)
    return claims


def paper_tokens(root, tick, listed):
    claims = defaultdict(set)
    unavailable = []
    for strategy in ("A", *STRATEGIES):
        path = account_home(root / "quoter", strategy) / "paper.sqlite"
        if not path.exists():
            unavailable.append(strategy)
            continue
        try:
            with closing(
                sqlite3.connect(
                    path.resolve().as_uri() + "?mode=ro", uri=True, timeout=0.2
                )
            ) as db:
                pairs = known_pairs(db, strategy, tick)
        except sqlite3.OperationalError as exc:
            code = getattr(exc, "sqlite_errorcode", 0)
            if code & 255 in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                # No seal for this minute; the ordinary capture loop retries it.
                raise ValueError(
                    f"paper account {strategy} temporarily locked"
                ) from exc
            unavailable.append(strategy)
            continue
        except (sqlite3.Error, ValueError, KeyError, TypeError, zlib.error):
            unavailable.append(strategy)
            continue
        for cid, candidates in pairs.items():
            claims[cid].update(candidates)
    owners = defaultdict(set)
    for cid, pairs in claims.items():
        for pair in pairs:
            for token in pair:
                owners[token].add(cid)
    listed_cids = set(listed.values())
    slot = root / "slots" / f"{tick}.json"
    if slot.exists():
        listed_cids.update(
            json.loads(slot.read_bytes()).get("routing_conflict_cids", [])
        )
    result = {}
    for cid, pairs in claims.items():
        if cid in listed_cids or len(pairs) != 1 or not ID.fullmatch(cid):
            continue
        (pair,) = pairs
        if (
            len(pair) == 2
            and len(set(pair)) == 2
            and all(
                isinstance(t, str)
                and ASSET.fullmatch(t)
                and t not in listed
                and owners[t] == {cid}
                for t in pair
            )
        ):
            result.update((token, cid) for token in pair)
    return result, unavailable
