"""Check the December 2 14:40 UTC postgame feed interruption and new censored orders."""

from collections import Counter
from contextlib import closing
from decimal import Decimal as D
from hashlib import sha256
import json
import sqlite3

from .capture import gap_audit, read_segment
from .first_fill import ROOT, read_evidence, utc
from .gaps_1151 import wire_windows
from .gaps_1245 import confirmed_shares

GAP = 1796222413858051000
STOP = 1796222940000000000  # 14:49 UTC, exclusive.
FIRST = "01796222400111317000.jsonl.zst"
RECOVERY = "01796222521319912000.jsonl.zst"


def books(paths, metadata, *, stop=STOP):
    # The initial subscription is split into disjoint packets of at most 128 tokens.
    # The first short packet closes the initial batch on each of these connections.
    initial, subscribed, seeded, first_books = set(), set(), set(), {}
    initial_done, first_full = False, None
    for path in paths:
        for row in read_segment(path):
            stamp = row["recv_ns"]
            if stamp >= stop:
                continue
            kind = row["kind"]
            if kind == "subscription":
                tokens = set(row["assets"])
                if row["operation"] == "subscribe":
                    subscribed.update(tokens)
                    if not initial_done:
                        assert initial.isdisjoint(tokens) and 0 < len(tokens) <= 128
                        initial.update(tokens)
                        initial_done = len(tokens) < 128
                else:
                    assert row["operation"] == "unsubscribe" and initial_done
                    subscribed.difference_update(tokens)
                    seeded.difference_update(tokens)
            elif kind == "book":
                tok = row["asset_id"]
                if tok in initial:
                    first_books.setdefault(tok, (row["condition_id"], stamp))
                seeded.add(tok)
            if (
                initial_done
                and first_full is None
                and subscribed
                and subscribed <= seeded
            ):
                first_full = dict(when=utc(stamp), tokens=len(subscribed), event=kind)
    assert initial_done
    pairs = Counter(cid for cid, _ in first_books.values())
    assert all(n == 2 for n in pairs.values())
    missing = sorted(initial - first_books.keys())
    return dict(
        initial_tokens=len(initial),
        initial_books=len(first_books),
        initial_market_pairs=len(pairs),
        last_initial_book=utc(max(t for _, t in first_books.values())),
        missing_initial_tokens=missing,
        missing_market_updates={
            metadata[t]["slug"]: metadata[t]["closed"] for t in missing if t in metadata
        },
        first_fully_seeded_current_subscriptions=first_full,
        current_tokens=len(subscribed),
        current_seeded_tokens=len(subscribed & seeded),
    )


def receipt():
    paths = [
        p
        for p in sorted((ROOT / "segments").glob("*.jsonl.zst"))
        if p.name >= FIRST and int(p.name.split(".")[0]) < STOP
    ]
    windows, _ = wire_windows(paths, expected_windows=3)
    interval = windows[0]
    assert (
        interval["last_wire"]["received"] == utc(GAP)
        and interval["first_data"]["segment"] == RECOVERY
    )
    audit = gap_audit(paths)
    assert audit["suspect_count"] == 0 and audit["global_gaps"] == len(windows)
    reason = interval["controls"][0]["reason"]
    file_index = {p.name: i for i, p in enumerate(paths)}
    starts = [file_index[w["first_data"]["segment"]] for w in windows] + [len(paths)]
    metadata = {}
    for path in paths:
        for row in read_segment(path):
            if row["kind"] == "market" and row["recv_ns"] < STOP:
                for token in row["tokens"]:
                    metadata[token] = row
    recovery_books = [books(paths[a:b], metadata) for a, b in zip(starts, starts[1:])]
    with closing(
        sqlite3.connect((ROOT / "paper.sqlite").as_uri() + "?mode=ro", uri=True)
    ) as db:
        db.execute("BEGIN")
        assert db.execute("SELECT max(through) FROM segments").fetchone()[0] >= STOP
        effects = list(
            db.execute(
                """
            SELECT cid,cell,kind,body FROM audit WHERE at_ns=? AND segment=?
            AND kind IN ('censored','order_end') ORDER BY cid,cell
        """,
                (GAP, FIRST),
            )
        )
        assert len(effects) == len({(cid, cell) for cid, cell, _, _ in effects})
        pairs = {cid for cid, _, kind, _ in effects if kind == "censored"}
        previous = {
            cid
            for (cid,) in db.execute(
                "SELECT DISTINCT cid FROM audit WHERE kind='censored' AND at_ns<?",
                (GAP,),
            )
        }
        ledger_markets = db.execute(
            "SELECT count(DISTINCT cid) FROM audit WHERE kind='gap' AND at_ns=? AND segment=?",
            (GAP, FIRST),
        ).fetchone()[0]
        per_gap = []
        for w in windows:
            (control,) = w["controls"]
            marks = db.execute(
                "SELECT at_ns,kind,count(*),count(DISTINCT cid) FROM audit WHERE segment=? AND kind IN ('gap','censored','order_end') GROUP BY at_ns,kind ORDER BY at_ns,kind",
                (control["segment"],),
            ).fetchall()
            relevant = {
                kind: (n, m)
                for ns, kind, n, m in marks
                if utc(ns) == w["last_wire"]["received"]
            }
            assert relevant["gap"][0] == relevant["gap"][1]
            if len(per_gap) > 0:
                assert set(relevant) == {"gap"}
            per_gap.append(relevant)
        refs = [
            (sg, int(i))
            for sg, i in db.execute(
                """
            SELECT DISTINCT p.segment,p.body->>'$.row' FROM audit p JOIN audit g
            ON g.cid=p.cid AND g.cell=p.cell AND g.at_ns=? AND g.segment=?
            AND g.kind IN ('censored','order_end')
            WHERE p.kind='eligible_print' AND p.at_ns<g.at_ns
        """,
                (GAP, FIRST),
            )
        ]
        roster_ref = ("01796142000040509000.jsonl.zst", 52900)
        payout_ref = ("01796222721795502000.jsonl.zst", 1)
        official_ref = (payout_ref[0], 0)
        wire, hashes = read_evidence(
            ROOT, refs + [roster_ref, official_ref, payout_ref]
        )
        recorded_market = wire[roster_ref]
        assert recorded_market["slug"] == "itf-lacasa1-drobys1-2026-12-02"
        outcome, official = wire[payout_ref], wire[official_ref]
        assert (
            outcome["kind"] == "settlement"
            and official["kind"] == "market"
            and official["closed"]
        )
        assert all(
            outcome[key] == official[key]
            for key in (
                "condition_id",
                "winner_token",
                "closed_ms",
                "source_received_ms",
                "recv_ns",
            )
        )

        cells, partial, fully_bought = {}, {}, 0
        for cid, cell, kind, raw in effects:
            b = json.loads(raw)
            ((placed,),) = db.execute(
                "SELECT body FROM audit WHERE cid=? AND cell=? AND kind='placed' AND at_ns<?",
                (cid, cell, GAP),
            ).fetchall()
            p = json.loads(placed)
            size, price = D(p["shares"]), D(p["price"])
            known = confirmed_shares(db, cid, cell, GAP, p, wire)
            if kind == "order_end":
                assert (
                    b["reason"] == "fully_filled_before_gap"
                    and D(b["filled"]) == known == size
                )
                fully_bought += 1
                continue
            assert b["reason"] == reason and D(b["known_filled"]) == known < size
            row = cells.setdefault(cell, Counter())
            row.update(
                orders=1,
                partial=int(known > 0),
                known_cost=known * price,
                extra_cost=(size - known) * price,
            )
            if known:
                assert cid == recorded_market["condition_id"]
                assert (
                    recorded_market["outcomes"][
                        recorded_market["tokens"].index(p["side"])
                    ]
                    == "Mariia Drobysheva"
                )
                partial.setdefault(cid, {})[cell] = dict(
                    known_shares=known,
                    extra_shares=size - known,
                    winner_floor=known * (1 - price),
                    winner_ceiling=size * (1 - price),
                    loser_floor=-size * price,
                    loser_ceiling=-known * price,
                )
        paid = [
            (cid, cell, at, body)
            for cid, cell, at, body in db.execute(
                """
            SELECT s.cid,s.cell,s.at_ns,s.body FROM audit s JOIN audit g ON
            g.cid=s.cid AND g.cell=s.cell AND g.kind='censored' AND g.at_ns=?
            WHERE s.kind='settled' AND s.at_ns>=? AND s.at_ns<? ORDER BY s.cid,s.cell
        """,
                (GAP, GAP, STOP),
            )
        ]
        for cid, cell, at, raw in paid:
            b = json.loads(raw)
            ((side,),) = db.execute(
                "SELECT body->>'$.side' FROM audit WHERE cid=? AND cell=? AND kind='placed'",
                (cid, cell),
            ).fetchall()
            assert (
                cid == outcome["condition_id"]
                and at == outcome["recv_ns"]
                and side == b["winner"] == outcome["winner_token"]
            )
            assert b["uncertain"] and D(b["known_shares"]) == D(b["known_pnl"]) == 0
        assert paid
        cid = recorded_market["condition_id"]
        skips = dict(
            db.execute(
                "SELECT cell,body->>'$.reason' FROM audit WHERE cid=? AND kind='not_placed' AND at_ns<?",
                (cid, GAP),
            )
        )
        assert skips == {k: "capital" for k in cells if k.startswith("1000|")}
        assert not db.execute(
            "SELECT 1 FROM audit WHERE cid=? AND kind IN ('market_closed','settled') AND at_ns<? LIMIT 1",
            (cid, STOP),
        ).fetchone()
    hashes.update({p.name: sha256(p.read_bytes()).hexdigest() for p in paths})
    return dict(
        gaps=windows,
        per_gap=per_gap,
        cutoff=utc(STOP),
        wire_audit=audit,
        books=recovery_books,
        marked_markets=ledger_markets,
        affected_markets=len(pairs),
        prior_markets=len(previous),
        overlap=len(previous & pairs),
        total_markets=len(previous | pairs),
        new_censored=len(effects) - fully_bought,
        fully_bought=fully_bought,
        cells=cells,
        partial_positions=partial,
        settlements_before_cutoff=paid,
        confirmed_print_rows=sorted(refs),
        source_hashes=hashes,
    )


if __name__ == "__main__":
    print(json.dumps(receipt(), sort_keys=True, indent=2, default=str))
