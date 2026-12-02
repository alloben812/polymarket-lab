"""Verify the six C13 paper queues' common quote pause through 2026-12-02 01:00 UTC."""

from collections import Counter
from contextlib import ExitStack, closing
from datetime import UTC, datetime
import json
import sqlite3

from latency.rewards.quoter import HOME
from latency.rewards.quoter_account import print_receipt
from latency.rewards.quoter_engine import MINUTE, initial_state, locked, step
from latency.rewards.quoter_store import unpack
from latency.rewards.quoter_variants import STRATEGIES, account_home, verify_decision

END = int(datetime(2026, 12, 2, 1, tzinfo=UTC).timestamp() // 60)


def utc(tick):
    return datetime.fromtimestamp(tick * 60, UTC).strftime("%Y-%m-%dT%H:%MZ")


def last_quotes(db):
    result = {}
    for tick, raw in db.execute(
        "SELECT minute,records FROM accounted WHERE minute<? ORDER BY minute DESC",
        (END,),
    ):
        for record in unpack(raw):
            if record["kind"] == "quote":
                result.setdefault(record["model"], tick)
        if result.keys() == {"P", "O"}:
            return result
    raise ValueError("Both queues need a prior quote to establish the pause")


def capital(markets, summary):
    basis = uncertain_extra = open_order_extra = 0.0
    uncertain = 0
    for market in markets.values():
        cost = sum(market["cost"])
        basis += cost
        if market["uncertain"]:
            uncertain += 1
            uncertain_extra += locked(market) - cost
        else:
            open_order_extra += locked(market) - cost
    frozen = basis + uncertain_extra + open_order_extra
    limit = summary["paper_capital_limit_usd"]
    if (
        abs(frozen - summary["locked_usd"]) > 1e-7
        or abs(limit - frozen - summary["free_usd"]) > 1e-7
    ):
        raise ValueError("Replayed reserves differ from the saved ledger")
    return {
        "known_inventory_cost_usd": round(basis, 8),
        "additional_uncertain_reserve_usd": round(uncertain_extra, 8),
        "additional_open_order_reserve_usd": round(open_order_extra, 8),
        "locked_usd": round(frozen, 8),
        "free_usd": round(limit - frozen, 8),
        "capital_limit_usd": round(limit, 8),
        "uncertain_markets": uncertain,
    }


def replay(db, name, campaign, start):
    state = initial_state(campaign["budget_per_model"])
    reasons = {model: Counter() for model in ("P", "O")}
    records = {model: Counter() for model in reasons}
    coverage = Counter()
    decision_states = Counter()
    expected = campaign["start_minute"]
    for tick, raw, audit, payload, observed, reason in db.execute(
        """SELECT minute,records,audit,payload,observed_ms,reason FROM accounted
           JOIN decisions USING(minute) WHERE minute<? ORDER BY minute""",
        (END,),
    ):
        if tick != expected:
            raise ValueError(f"{name}: missing accounted decision at {utc(expected)}")
        expected += 1
        receipt = unpack(audit)
        decision = None
        if tick >= start:
            decision = verify_decision(db, tick, payload, observed, reason, name)
            decision_states[reason] += 1
            coverage["decisions"] += 1
            coverage["tape_available_at_accounting"] += bool(
                receipt["public_prints_available"]
            )
            roster = decision["roster"]
            if len(set(roster)) != len(roster):
                raise ValueError(f"{name}: duplicate roster entry at {utc(tick)}")
            coverage["nonempty_roster_minutes"] += bool(roster)
            coverage["selected_market_minutes"] += len(roster)
            for row in decision["rows"]:
                if row["mid"] is not None:
                    if not 0 <= tick * MINUTE - row["book_ms"] <= 120_000:
                        raise ValueError(f"{name}: stale decision book at {utc(tick)}")
                    coverage["market_minutes_with_price"] += 1

        replayed = []
        refreshes = 0
        for event in receipt["inputs"]:
            inspect = decision is not None and event["kind"] == "refresh"
            admissions = {"P": {}, "O": {}} if inspect else None
            replayed.extend(step(state, event, admissions=admissions))
            if inspect:
                refreshes += 1
                if (
                    event["ts_ms"] != tick * MINUTE
                    or event["markets"] != decision["rows"]
                ):
                    raise ValueError(f"{name}: different refresh inputs at {utc(tick)}")
                for model, outcomes in admissions.items():
                    reasons[model].update(
                        outcomes.get(cid, "missing_priced_row") for cid in roster
                    )
        if replayed != unpack(raw) or (decision is not None and refreshes != 1):
            raise ValueError(f"{name}: ledger replay differs at {utc(tick)}")
        if decision is not None:
            for record in replayed:
                records[record["model"]][record["kind"]] += 1
    if expected != END:
        raise ValueError(f"{name}: incomplete ledger through {utc(END)}")
    return {
        "coverage": coverage,
        "decision_states": decision_states,
        "refresh_outcomes_per_selected_market_minute": reasons,
        "logged_events": records,
        "ending_capital": {
            model: capital(account["markets"], receipt["summary"][model])
            for model, account in state["accounts"].items()
        },
    }


def late_gap(db):
    """Match the three later-sealed receipts only against orders actually placed."""
    from latency.rewards.trades import market_tokens

    start = 29935607  # 2026-12-01 14:47 UTC
    markets, orders, minutes = {}, {}, []
    extra = Counter()
    for tick in range(start, start + 3):
        raw, audit, payload, observed, reason = db.execute(
            """SELECT records,audit,payload,observed_ms,reason
               FROM accounted JOIN decisions USING(minute) WHERE minute=?""",
            (tick,),
        ).fetchone()
        decision = verify_decision(db, tick, payload, observed, reason, "V")
        records, receipt = unpack(raw), unpack(audit)
        missing = set(receipt["unmatched_markets"])
        assert (
            not receipt["public_prints_available"]
            and receipt["print_sealed_ms"] is None
        )
        gaps = [r for r in records if r["kind"] == "gap"]
        quotes = {(r["model"], r["cid"]): r for r in records if r["kind"] == "quote"}
        if tick == start:
            orders = quotes
            assert set(orders) == {(r["model"], r["cid"]) for r in gaps}
            for row in decision["rows"]:
                markets[row["cid"]] = {k: row[k] for k in ("slug", "end_ms", "tokens")}
            for (model, cid), quote in orders.items():
                position = next(
                    m
                    for m in receipt["summary"][model]["open_inventory"]
                    if m["cid"] == cid
                )
                assert quote["ts_ms"] == tick * MINUTE and position["uncertain"]
                extra[model] += quote["reserved_usd"] - position["cost_usd"]
        else:
            assert not gaps and not quotes
        assert set(decision["roster"]) == markets.keys() <= missing
        assert all(
            row["tokens"] == markets[row["cid"]]["tokens"] for row in decision["rows"]
        )
        assert all(
            r["ts_ms"] == tick * MINUTE + 1
            and r["start_ms"] == tick * MINUTE
            and r["reason"] == "unverified_print_coverage"
            for r in gaps
        )
        late = print_receipt(HOME.parent, tick)
        assert (
            late
            and late["bracket_older_s"]
            < tick * 60
            < (tick + 1) * 60
            <= late["bracket_latest_s"]
        )
        assert late["sealed_at_ms"] > (tick + 1) * MINUTE
        token_map = market_tokens(HOME.parent, tick)
        by_token = {
            token: cid for cid, row in markets.items() for token in row["tokens"]
        }
        assert len(by_token) == 2 * len(markets)
        assert all(
            t not in token_map or token_map[t] == cid for t, cid in by_token.items()
        )
        mapped = {
            cid: all(token_map.get(t) == cid for t in row["tokens"])
            for cid, row in markets.items()
        }
        if quotes:
            assert all(mapped[cid] for _, cid in quotes)
        counts = {cid: 0 for cid in markets}
        matching = {"P": 0, "O": 0}
        observed_trades = []
        for sec, cid, token, side, price, size in late["rewarded_prints"]:
            if token in by_token:
                assert cid == by_token[token]
            if cid not in markets:
                continue
            counts[cid] += 1
            pair = markets[cid]["tokens"]
            assert len(set(pair)) == 2 and token in pair and side in ("SELL", "BUY")
            assert tick * 60 <= sec < (tick + 1) * 60 and size > 0 and 0 <= price <= 1
            token_side = pair.index(token)
            bid_side = token_side if side == "SELL" else 1 - token_side
            bid_price = round(price if side == "SELL" else 1 - price, 9)
            # Match each public row separately, including distinct trades within the same second.
            # The account excludes the publication second shared by consecutive minute orders.
            boundary = sec == tick * 60
            observed_trades.append(
                dict(
                    cid=cid,
                    second=sec,
                    token=token,
                    side=side,
                    price=price,
                    size=size,
                    hit_bid_outcome=("YES", "NO")[bid_side],
                    boundary_second=boundary,
                )
            )
            for model in matching:
                quote = orders.get((model, cid))
                if not quote or boundary or not quote["live"][bid_side]:
                    continue
                if quote["ts_ms"] < sec * 1000 <= quote["ts_ms"] + MINUTE:
                    limit = round(quote["prices"][bid_side], 9)
                    matching[model] += bid_price < limit or (
                        model == "O" and bid_price == limit
                    )
        assert counts == {cid: late["counts"].get(cid, 0) for cid in markets}
        assert not any(matching.values())
        minutes.append(
            dict(
                minute_utc=utc(tick),
                late_sealed_ms=late["sealed_at_ms"],
                selected_market_rows=counts,
                both_tokens_in_tape_dictionary=mapped,
                unresolved_other_rows=late["unresolved_other_rows"],
                selected_trades=observed_trades,
                live_bid_matches=matching,
                recorded_gap_count=len(gaps),
                recorded_fills=sum(r["kind"] == "fill" for r in records),
                unmatched_markets_at_accounting=len(missing),
            )
        )
    return dict(
        markets=markets,
        frozen_quote_reserves_usd={
            model: {
                cid: round(q["reserved_usd"], 8)
                for (m, cid), q in orders.items()
                if m == model
            }
            for model in extra
        },
        frozen_above_known_cost_usd={m: round(v, 8) for m, v in extra.items()},
        minutes=minutes,
    )


def report():
    with ExitStack() as stack:
        books = {}
        last = {}
        for name in ("A", *STRATEGIES):
            home = account_home(HOME, name)
            db = stack.enter_context(
                closing(
                    sqlite3.connect(
                        (home / "paper.sqlite").resolve().as_uri() + "?mode=ro",
                        uri=True,
                    )
                )
            )
            db.execute("BEGIN")
            books[name] = db, json.loads((home / "campaign.json").read_bytes())
            last[name] = last_quotes(db)
        start = max(tick for queues in last.values() for tick in queues.values()) + 1
        accounts = {
            name: replay(db, name, plan, start) for name, (db, plan) in books.items()
        }
        late = late_gap(books["V"][0])
    tape = Counter()
    for tick in range(start, END):
        sample = print_receipt(HOME.parent, tick)
        if (
            not sample
            or not sample["bracket_older_s"]
            < tick * 60
            < (tick + 1) * 60
            <= sample["bracket_latest_s"]
        ):
            raise ValueError(f"Missing or unbracketed received tape at {utc(tick)}")
        tape["sealed_minutes"] += 1
        tape["rewarded_print_rows"] += len(sample["rewarded_prints"])
        tape["minutes_sealed_after_cutoff"] += sample["sealed_at_ms"] > END * MINUTE
    full = start + (-start) % 60
    return {
        "last_quote_utc": {
            v: {m: utc(t) for m, t in queues.items()} for v, queues in last.items()
        },
        "start_utc": utc(start),
        "end_exclusive_utc": utc(END),
        "minutes": END - start,
        "full_utc_hours": [utc(t) for t in range(full, END, 60)],
        "public_trade_tape": tape,
        "late_gap_variant_v": late,
        "accounts": accounts,
    }


if __name__ == "__main__":
    print(json.dumps(report(), sort_keys=True, indent=2))
