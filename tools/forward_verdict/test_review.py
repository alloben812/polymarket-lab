"""End-to-end compatibility with the frozen football replay, using a synthetic tape."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tools.forward_verdict import football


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
