"""End-to-end compatibility with the frozen football replay, using a synthetic tape."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tools.forward_verdict import football, verdict


def write_rows(path, rows):
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


class FrozenProducerIntegration(unittest.TestCase):
    def test_goal_from_frozen_replay_enters_primary_cohort_once(self):
        kickoff = "2026-11-27T20:00:00Z"
        t0 = int(football.timestamp(kickoff))
        with tempfile.TemporaryDirectory() as td:
            tape = Path(td)
            day = tape / "2026-11-27"
            day.mkdir()
            markets = [{"role": role, "cid": "condition-" + role, "tokens": [role, role + "-no"],
                        "outcomes": ["Yes", "No"], "delay": 1, "feeType": "sports",
                        "fee": {"rate": .05, "exponent": 1, "takerOnly": True}}
                       for role in ("home", "draw", "away")]
            match_file = day / "matches-20.jsonl"
            write_rows(match_file, [{"r": t0, "matches": {"fixture": {
                "gameId": "123", "start": kickoff, "t0": t0 // 1000, "markets": markets,
            }}}])
            quotes = []
            for sec, mids in [(1, {"home": .4, "draw": .3, "away": .3}),
                              (65, {"draw": .3, "away": .3, "home": .4}),
                              (66, {"home": .51}), (365, {"home": .55})]:
                at = t0 + sec * 1000
                for token, mid in mids.items():
                    quotes.append({"r": at, "k": 1, "d": {
                        "event_type": "book", "asset_id": token, "timestamp": at,
                        "asks": [{"price": round(mid + .01, 2), "size": 100}],
                        "bids": [{"price": round(mid - .01, 2), "size": 100}]}})
            write_rows(day / "ws_market-20.jsonl", quotes)
            write_rows(day / "pm_sports-20.jsonl", [
                {"r": t0 + sec * 1000, "d": {"gameId": "123", "score": score}}
                for sec, score in ((2, "0-0"), (67, "1-0"), (380, "1-0"))])

            producer = tape / "frozen_paper.py"
            source = subprocess.check_output(
                ["git", "show", football.FROZEN + ":studies/live_goals/paper.py"], cwd=football.ROOT)
            self.assertEqual(hashlib.sha256(source).hexdigest(),
                             football.FROZEN_HASHES["studies/live_goals/paper.py"])
            producer.write_bytes(source)
            subprocess.run([sys.executable, str(producer)], cwd=tape, check=True,
                           env={**os.environ, "LIVE_GOALS_DATA": str(tape)}, timeout=20)
            fills = tape / "paper" / "fills.jsonl"
            rows = [json.loads(line) for line in fills.read_text().splitlines()]
            primary = [r for r in rows if r["d"] == 3 and r["f"] == .5]
            self.assertEqual([r["kind"] for r in primary], ["entry", "exitA"])
            self.assertEqual(primary[0]["status"], "filled")
            self.assertTrue(primary[1]["book_ok"])

            result = football.evaluate(fills, [tape], as_of="2026-11-30T04:01:00Z")
            self.assertEqual((result["stats"]["early"]["trades"], result["stats"]["late"]["trades"]), (1, 0))
            self.assertEqual(result["stats"]["early"]["net_usd"], primary[1]["net"])
            self.assertFalse(result["live_promotion_allowed"])


def test_micro_waits_for_its_paper_cohort_without_extending_it(tmp_path):
    """Outcome receipt can follow the last live settlement. Only pre-cutoff decisions belong."""
    from tools.forward_verdict.test_journal import hdr, meta, paired
    from tools.forward_verdict.test_paper import START, outcome, ticket

    day = verdict.DAY
    opening = START + 29 * day
    header = {**hdr(), "started_ms": START, "approved_ms": START - 2 * day,
              "registered_ms": START - day, "micro_started_ms": opening}
    rows = [header]

    def paper(index, td, *, late_receipt=None, won=True):
        entry = ticket(1, index, td=td)
        entry.update(file_version="1.3", epoch=0)
        result = outcome(entry, won=won)
        if late_receipt is not None:
            result["known_at_ms"] = late_receipt
        rows.extend([meta(td - 1000, entry["market"]), entry, result])

    for i in range(150):
        paper(i, START + 4000 + i * 27 * day // 149)

    for i in range(60):
        td = opening + (300 * i + 4) * 1000
        live, twin, resolved = paired(i, td)
        live.update(file_version="1.3", epoch=0)
        twin.update(file_version="1.3", epoch=0)
        resolved["resolved_ms"] = td + 3000
        rows.extend([meta(td - 1000, live["market"]), live, twin, resolved])

    live_settled = opening + (300 * 59 + 8) * 1000
    final_receipt = live_settled + day
    paper(1000, opening + 20_000, late_receipt=final_receipt)
    for i in range(3):
        paper(1100 + i, live_settled + (i + 1) * 300_000, won=False)
    rows.extend({"type": "heartbeat", "lead": 1, "ts_ms": stamp}
                for stamp in (opening, live_settled, final_receipt))
    journal = tmp_path / "micro.jsonl"
    write_rows(journal, rows)

    pending = verdict.generate(1, "live", [journal], as_of=live_settled, synthetic=True)
    assert pending["verdict"] == "идёт"
    complete = verdict.generate(1, "live", [journal], as_of=final_receipt, synthetic=True)
    assert complete["initial_paper_verdict"] == complete["continued_paper_verdict"] == "да"
    assert complete["verdict"] == "да"
    assert complete["verdict_at_ms"] == final_receipt


def test_market_fee_cannot_be_zeroed_by_decision(tmp_path):
    from tools.forward_verdict.test_journal import hdr, meta
    from tools.forward_verdict.test_paper import START, outcome, ticket

    header = {**hdr(), "started_ms": START, "approved_ms": START - 2 * verdict.DAY,
              "registered_ms": START - verdict.DAY}
    rows = [header]
    for index in range(150):
        td = START + 4000 + index * 27 * verdict.DAY // 149
        decision = ticket(1, index, td=td, price=".979")
        decision.update(file_version="1.3", epoch=0, fee_rate="0", fee_usd="0", cost_usd="9.79")
        rows.extend([meta(td - 1000, decision["market"], rate=".05"), decision, outcome(decision)])
    last = START + 28 * verdict.DAY
    rows.append({"type": "heartbeat", "lead": 1, "ts_ms": last})
    path = tmp_path / "mismatched-fees.jsonl"
    write_rows(path, rows)
    try:
        result = verdict.generate(1, "paper", [path], as_of=last, synthetic=True)
    except ValueError as exc:
        assert "fee" in str(exc).lower() or "ставк" in str(exc).lower()
    else:
        # Gross return = .210, but the registered .05 fee lowers it to .19972.
        assert result["verdict"] != "да"
