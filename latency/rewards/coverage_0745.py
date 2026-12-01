"""Verify the five stamped decisions and reward samples around the missing 07:45 sweep."""

from collections import Counter, defaultdict
from contextlib import closing
from datetime import UTC, datetime
from hashlib import sha256
import json
import sqlite3

from .capture import records
from .coverage_0730 import ROOT, seal, utc
from .quoter_account import print_receipt
from .quoter_probe import read_receipt, read_sample, receipt_path
from .quoter_selection import score_resting
from .quoter_store import unpack
from .quoter_variants import account_home

START = int(datetime(2026, 12, 1, 7, 45, tzinfo=UTC).timestamp()) // 60
WINDOW = range(START, START + 5)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def account_rows():
    rows = {}
    for name in "ABV":
        path = account_home(ROOT / "quoter", name) / "paper.sqlite"
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            data = db.execute(
                "SELECT d.minute,d.observed_ms,d.reason,d.payload,a.records,a.audit "
                "FROM decisions d JOIN accounted a USING(minute) "
                "WHERE d.minute BETWEEN ? AND ? ORDER BY d.minute", (WINDOW.start, WINDOW.stop - 1)
            ).fetchall()
        require([r[0] for r in data] == list(WINDOW), "incomplete decision or accounting")
        for tick, at, reason, payload, ledger, audit in data:
            require(reason == "sealed", "decision failed to seal")
            rows[tick, name] = (
                at, unpack(payload), unpack(ledger), unpack(audit),
                [sha256(x).hexdigest() for x in (payload, ledger, audit)],
            )
    return rows


def read_sources(cids):
    pairs = defaultdict(dict)
    slots, digests = {}, {}
    for t in range(START - 2, WINDOW.stop):
        raw = ROOT / "minutes" / f"{t}.jsonl.zst"
        slot = ROOT / "slots" / f"{t}.json"
        slots[t] = json.loads(slot.read_bytes())
        digests[utc(t * 60000)] = dict(minute=seal(raw), slot=seal(slot))
        with records(raw) as lines:
            for packet in lines:
                if packet["type"] == "end":
                    require(all(slots[t][k] == v for k, v in packet.items() if k != "type"),
                            "slot and raw minute disagree")
                if packet["type"] != "books":
                    continue
                for book in packet["books"]:
                    cid = book["market"]
                    if cid in cids:
                        pair = pairs[t, cid]
                        require(book["asset_id"] not in pair, "duplicate book for watched token")
                        pair[book["asset_id"]] = packet["received_ms"], book
        if t in WINDOW:
            digests[utc(t * 60000)].update(
                probe=seal(receipt_path(ROOT / "quoter", t)),
                trades=seal(ROOT / "trades" / f"{t}.json.zst"),
            )
    return slots, pairs, digests


def observed_pair(t, row, cutoff, pairs, targeted):
    cid = row["cid"]
    choices = []
    for minute in (t - 1, t):
        pair = pairs.get((minute, cid), {})
        if all(token in pair for token in row["tokens"]):
            (yes_at, yes), (no_at, no) = (pair[token] for token in row["tokens"])
            last = max(yes_at, no_at)
            if 0 <= cutoff - last <= 90000:
                choices.append((last, "sweep", yes_at, no_at, yes, no))
    if cid in targeted:
        p = targeted[cid]
        require(p["book_ms"] <= cutoff, "late targeted book")
        choices.append((p["book_ms"], "probe", p["book_ms"], p["book_ms"], p["yes_book"], p["no_book"]))
    return max(choices, key=lambda x: x[0])


def receipt():
    ledgers = account_rows()
    watched = {r["cid"] for _, decision, _, _, _ in ledgers.values() for r in decision["rows"]}
    slots, pairs, digests = read_sources(watched)
    minutes, fallback = [], {}
    for t in WINDOW:
        boundary = t * 60000
        cutoff = boundary + 30000
        probe = read_receipt(ROOT / "quoter", t)
        targeted = read_sample(ROOT / "quoter", t)
        trades = print_receipt(ROOT, t)
        require(trades["bracket_older_s"] < t * 60 < (t + 1) * 60 <= trades["bracket_latest_s"],
                "incomplete public tape brackets")
        item = dict(utc=utc(boundary), probe_sent=probe["sent_ms"], probe_received=probe["received_ms"],
                    probe_state=probe["status"], requested=probe["requested_markets"], accepted=len(targeted),
                    public_trade_rows=len(trades["rewarded_prints"]), accounts={})
        if t == START + 2:
            item["decision_source"] = {k: slots[START][k] for k in
                                       ("universe_closed", "multi_closed", "errors", "eligible", "both_books", "finished_ms")}
            require(slots[START]["both_books"] == 0, "07:45 has market books")
        for name in "ABV":
            at, decision, ledger, audit, hashes = ledgers[t, name]
            source = decision["source_minute"]
            require(source == t - 2 and slots[source]["finished_ms"] == decision["source_finished_ms"]
                    and slots[source]["finished_ms"] <= decision["evaluated_ms"] <= at < boundary
                    and slots[t - 1]["finished_ms"] > at, "decision data timing differs")
            require(audit["public_prints_available"] and not audit["unmatched_markets"], "missing trade observations")
            candidates = {r["cid"]: r for r in decision["rows"]}
            quotes = {(r["cid"], r["model"]): r for r in ledger if r["kind"] == "quote"}
            inputs = {e["cid"]: e for e in audit["inputs"] if e["kind"] == "sample"}
            samples = [r for r in ledger if r["kind"] == "sample"]
            require(len(samples) == len(quotes) and not any(r["kind"] == "fill" for r in ledger),
                    "sample count or filled sides changed in this bounded period")
            counts, ages = Counter(), []
            for s in samples:
                cid, model = s["cid"], s["model"]
                e, row, q = inputs[cid], candidates[cid], quotes[cid, model]
                last, origin, yes_at, no_at, yes, no = observed_pair(t, row, cutoff, pairs, targeted)
                require(q["ts_ms"] == boundary and s["ts_ms"] == e["ts_ms"] == cutoff
                        and s["book_ms"] == e["book_ms"] == last and e["yes_book"] == yes
                        and [yes["asset_id"], no["asset_id"]] == row["tokens"]
                        and s["rate"] == row["rate"] and e["minimum"] == row["size"]
                        and e["band_cents"] == row["band_cents"], "sample differs from source")
                ages.append(cutoff - last)
                if last < boundary:
                    require(s["status"] == "unknown" and all(s[k] is None for k in
                            ("own", "competitor", "share", "reward_usd")), "stale book used as cash")
                    state = "unknown_prior_to_quote"
                else:
                    score = score_resting(yes, row["size"], row["band_cents"], *q["prices"],
                                          *q["live"], quoted_size=q["size"])
                    reward = row["rate"] * score["share"] / 1440
                    require(s["status"] == "known" and s["reward_usd"] == reward > 0
                            and all(s[k] == score[k] for k in ("own", "competitor", "share")),
                            "sample did not reproduce from observed prices and depth")
                    state = f"positive_{origin}"
                counts[f"{model}_{state}"] += 1
                if t == START + 3:
                    require(origin == "sweep" and min(yes_at, no_at) >= boundary, "unexpected 07:48 source")
                    rec = fallback.setdefault(cid, dict(slug=row["slug"], yes_received_utc=utc(yes_at),
                                              no_received_utc=utc(no_at), yes_book_hash=yes["hash"],
                                              no_book_hash=no["hash"], age_at_sample_ms=cutoff-last,
                                              scores={}))
                    rec["scores"][name + "/" + model] = s["reward_usd"]
            if t == START + 2:
                require(not candidates and not decision["list_complete"], "unexpected 07:47 inputs")
            if name == "V" and t in (START + 1, START + 3):
                require(len(candidates) == 5 and all(r["active"] is None and r["reason"] ==
                        "market_inactive_or_unknown" for r in candidates.values()), "unexpected V filter")
            item["accounts"][name] = dict(decision_observed_utc=utc(at), source_utc=utc(source * 60000),
                source_finished_utc=utc(slots[source]["finished_ms"]), roster=len(decision["roster"]),
                priced=len(candidates), eligible=sum(r["eligible"] for r in candidates.values()),
                quotes=len(quotes), samples=dict(sorted(counts.items())),
                book_age_ms_min_max=[min(ages), max(ages)] if ages else None,
                decision_ledger_audit_sha256=hashes)
        minutes.append(item)
    return dict(minutes=minutes, distinct_fallback_books_0748=fallback, file_sha256=digests)


if __name__ == "__main__":
    print(json.dumps(receipt(), ensure_ascii=False, indent=2, allow_nan=False))
