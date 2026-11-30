"""Synthetic frozen-replay fixtures; runs offline with python3 -I -B test_football.py."""
import gzip
import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("football", HERE / "football.py")
fb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fb)

EARLY = "2026-11-27T19:30:00Z"
LATE = "2026-11-29T00:00:00Z"
FINISH = "2026-11-30T04:10:00Z"


def ms(value):
    return int(datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp() * 1000)


def jsonl(rows):
    return b"".join((json.dumps(row) + "\n").encode() for row in rows)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def match(slug, start, *, exponent=1, taker_only=True, fee_type="sports", delay=1):
    return {"slug": slug, "start": start,
            "markets": [{"cid": "cid-" + slug, "role": "home", "tokens": ["no-" + slug, "yes-" + slug],
                         "outcomes": ["No", "Yes"], "delay": delay, "feeType": fee_type,
                         "fee": {"rate": 0.05, "exponent": exponent, "takerOnly": taker_only}}]}


def entry(tid, slug, td, status="filled", d=3, f=0.5):
    row = {"id": tid, "kind": "entry", "match": slug, "t_dec": td, "d": d, "f": f, "status": status,
           "token": "yes-" + slug, "role": "home", "first_src": "s365", "t_x_exch": td + int(1100 + d * 1000)}
    if status == "filled":
        row.update(cost=9.8, fee_in=0.2, shares=20)
    return row


def exit_a(entry_row, net, ok=True, why="", lag=301_000):
    return {"id": entry_row["id"], "kind": "exitA", "match": entry_row["match"],
            "d": entry_row["d"], "f": entry_row["f"], "t_x_exch": entry_row["t_x_exch"] + lag,
            "book_ok": ok, "why": why, "net": net}


class FootballTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=HERE)
        self.tape = Path(self.temp.name)
        self.fills = self.tape / "fills.jsonl"
        self.att = self.tape / "manifest.json"
        self.out = self.tape / "verdict.json"

    def tearDown(self):
        self.temp.cleanup()

    def snapshot(self, name, rows):
        path = self.tape / name
        path.parent.mkdir(parents=True, exist_ok=True)
        data = jsonl(rows)
        path.write_bytes(gzip.compress(data) if name.endswith(".gz") else data)
        return path

    def attest(self, files):
        body = {"source_commit": fb.FROZEN, "paper_sha256": fb.FROZEN_HASHES["studies/live_goals/paper.py"],
                "mode": "single-offline", "all_recorded_files": True, "completed": True,
                "started_at": "2026-11-30T04:00:01Z", "finished_at": FINISH, "fills_sha256": digest(self.fills),
                "matches_sha256": {str(p.relative_to(self.tape)): digest(p) for p in files}}
        self.att.write_text(json.dumps(body))
        return body

    def test_kickoff_snapshot_asof_window_pilot_variants_and_fee_flags(self):
        # Pilot has its only fill after the midnight split. A subsequent change to
        # its kickoff must not be used. A second match kicks off exactly at the split.
        td = ms(LATE) + 90_000
        a, b, c = (entry(i, s, td + i) for i, s in enumerate(("pilot", "sunday", "monday"), 1))
        friday = entry(5, "pilot", ms(EARLY) + 120_000)
        a1 = entry(1, "pilot", td + 1, d=1)
        a8 = entry(1, "pilot", td + 1, f=0.8)
        rows = [b, a1, friday, a, c, a8, exit_a(a8, 100), exit_a(a, 3),
                exit_a(friday, 1), exit_a(a1, 90), exit_a(c, 80), exit_a(b, 5)]
        self.fills.write_bytes(jsonl(rows))
        first = self.snapshot("2026-11-27/matches-19.jsonl", [
            {"r": ms(EARLY), "matches": {"pilot": match("pilot", EARLY), "sunday": match("sunday", LATE),
                                          "monday": match("monday", fb.CUTOFF)}}])
        later = self.snapshot("2026-11-29/matches-00.g123.jsonl.gz", [
            {"r": td, "matches": {"pilot": match("pilot", "2026-11-28T23:59:00Z", exponent=2, delay=2)}},
            {"r": td + 1, "matches": {"pilot": match("pilot", "2026-11-28T23:59:00Z", exponent=2,
                                                      taker_only=False, delay=2, fee_type="changed")}},
            {"r": td + 2, "matches": {"pilot": match("pilot", fb.CUTOFF)}},
            {"r": td + 100, "matches": {}}])
        # The first file's stale gzip sibling is ignored by the frozen Reader.
        self.snapshot("2026-11-27/matches-19.jsonl.gz", [{"r": td + 99, "matches": {}}])
        self.attest([first, later])
        r = fb.evaluate(self.fills, [self.tape], self.att, FINISH)
        self.assertEqual(r["stats"]["early"]["trades"], 2)
        self.assertEqual(r["stats"]["early"]["net_usd"], 4)
        self.assertEqual(r["stats"]["late"]["trades"], 1)
        self.assertEqual(r["stats"]["pooled"]["matches"], 2)
        # Match totals 4 over 2 trades and 5 over 1, deviations -2, +2.
        self.assertEqual(r["stats"]["pooled"]["usd_per_trade"], 3)
        self.assertAlmostEqual(r["stats"]["pooled"]["se_usd"], 4/3)
        self.assertAlmostEqual(r["stats"]["pooled"]["t"], 2.25)
        self.assertEqual(r["primary_entries_kickoff_outside_window"], {"filled": 1})
        self.assertEqual(r["rule"]["variants_in_study"], 8)
        self.assertEqual(r["all_replay_entry_statuses_all_variants"]["filled"], 6)
        self.assertEqual(r["markets_with_fee_difference"], 1)
        fee = r["fee_metadata_by_traded_market"][0]
        self.assertEqual(fee["match"], "pilot")
        self.assertEqual(fee["differences"][0]["id"], 1)
        self.assertEqual(set(fee["differences"][0]["fields"]), set(fb.FEE_FIELDS))
        self.assertEqual(r["verdict"], "нет")
        self.assertFalse(r["live_promotion_allowed"])

    def test_entry_and_exit_accounting_keeps_each_paid_entry(self):
        td = ms(EARLY) + 120_000
        base = self.snapshot("2026-11-27/matches-19.jsonl", [{"r": ms(EARLY), "matches": {"m": match("m", EARLY)}}])
        paid = [entry(i, "m", td + i) for i in range(1, 8)]
        skipped = [entry(20 + i, "m", td + i, s) for i, s in enumerate(fb.STATUSES[1:])]
        rows = paid + skipped + [exit_a(paid[0], 4), exit_a(paid[1], 8, False, "ws_gap"),
                                 exit_a(paid[2], 12, False, "no_book_msg_120s"),
                                 {"kind": "exitA", "id": paid[3]["id"], "d": 3, "f": 0.5, "status": "no_book"},
                                 exit_a(paid[5], 20, lag=330_000), exit_a(paid[6], 15, lag=298_000)]
        self.fills.write_bytes(jsonl(rows))
        r = fb.evaluate(self.fills, [base])
        self.assertEqual(r["stats"]["pooled"]["net_usd"], 4 - 60)
        self.assertEqual(r["stats"]["pooled"]["trades"], 7)
        self.assertEqual(r["stats"]["pooled"]["losses"], 6)
        self.assertIsNone(r["stats"]["pooled"]["t"])
        for status in fb.STATUSES[1:]:
            self.assertEqual(r["entry_rows_in_scope"][status], {"rows": 1, "net_usd": 0})
        self.assertEqual(r["exit_rows_in_scope"]["wrong_time"]["rows"], 2)
        self.assertEqual(r["exit_rows_in_scope"]["missing"]["net_usd"], -10)
        self.assertEqual(r["exit_rows_in_scope"]["ws_gap"]["recorded_net_usd_for_information"], 8)
        self.assertEqual(r["exit_rows_in_scope"]["no_book_msg_120s"]["recorded_net_usd_for_information"], 12)
        self.assertEqual(r["computed_paper_outcome"], "нет")
        self.assertIsNone(r["verdict"])
        self.assertEqual(r["replay"]["completeness"], "unconfirmed")
        self.assertEqual(r["input_sha256"]["fills"], digest(self.fills))

    def test_positive_pass_requires_30_late_and_cluster_t_but_never_promotes(self):
        matches = {"early": match("early", EARLY), "a": match("a", LATE), "b": match("b", LATE)}
        file = self.snapshot("2026-11-27/matches-19.jsonl", [{"r": ms(EARLY), "matches": matches}])
        rows = []
        for i in range(31):
            slug = "early" if i == 0 else ("a" if i % 2 else "b")
            td = ms(EARLY if i == 0 else LATE) + 60_000 + i * 200_000
            e = entry(i+1, slug, td)
            rows.extend((e, exit_a(e, 2 if slug == "a" else 1)))
        self.fills.write_bytes(jsonl(rows))
        self.attest([file])
        r = fb.evaluate(self.fills, [file], self.att)
        self.assertEqual([c["result"] for c in r["checks"]], ["PASS"] * 3)
        self.assertEqual(r["verdict"], "да")
        self.assertEqual(r["hash_registration"]["status"], "late")
        self.assertFalse(r["live_promotion_allowed"])
        self.fills.write_bytes(jsonl(rows[:-2]))
        self.attest([file])
        r = fb.evaluate(self.fills, [file], self.att)
        self.assertEqual(r["checks"][-1]["result"], "FAIL")
        self.assertEqual(r["verdict"], "нет")

    def test_exact_thresholds_and_fee_baseline_before_token_discovery(self):
        # Mean 2.0, SE 1.0 by match; t==2 must pass. A small downward change in
        # the early mean takes t below 2 with both split means still positive.
        initial = match("early", EARLY, exponent=3)
        initial["markets"][0].update(tokens=None, role="team?")
        self.snapshot("2026-11-27/matches-19.jsonl", [
            {"r": ms(EARLY), "matches": {"early": initial, "late": match("late", LATE)}},
            {"r": ms(EARLY) + 1, "matches": {"early": match("early", EARLY)}}])
        for early_net, expected_t_pass in ((1, True), (0.99, False), (0, False)):
            rows = []
            for i in range(60):
                slug, kickoff, net = ("early", EARLY, early_net) if i < 30 else ("late", LATE, 3)
                e = entry(i + 1, slug, ms(kickoff) + 2 + (i % 30) * 200_000)
                rows.extend([e, exit_a(e, net)])
            self.fills.write_bytes(jsonl(rows))
            report = fb.evaluate(self.fills, [self.tape])
            self.assertEqual(report["checks"][0]["result"], "PASS" if early_net > 0 else "FAIL")
            self.assertEqual(report["checks"][1]["result"], "PASS" if expected_t_pass else "FAIL")
            self.assertEqual(report["fee_metadata_by_traded_market"][0]["baseline"]["fee.exponent"], 3)
            if early_net == 1:
                self.assertEqual(report["stats"]["pooled"]["t"], 2)
                self.assertEqual(report["computed_paper_outcome"], "да")
                self.assertIsNone(report["verdict"])

    def test_invalid_attestations_and_future_only_snapshots_fail_closed(self):
        e = entry(1, "m", ms(EARLY))
        self.fills.write_bytes(jsonl([e, exit_a(e, 1)]))
        file = self.snapshot("2026-11-27/matches-19.jsonl", [{"r": ms(EARLY)+1, "matches": {"m": match("m", EARLY)}}])
        original = self.attest([file])
        for patch in ({"mode": "follow"}, {"completed": False}, {"all_recorded_files": False},
                      {"started_at": fb.DEADLINE}, {"paper_sha256": "a"*64}, {"matches_sha256": {}},
                      {"finished_at": "2026-12-01T00:00:00Z"}, {"fills_sha256": "0"*64}):
            with self.subTest(patch=patch):
                self.att.write_text(json.dumps({**original, **patch}))
                with self.assertRaises(ValueError):
                    fb.evaluate(self.fills, [file], self.att, FINISH)
        with self.assertRaisesRegex(ValueError, "No recorded as-of metadata"):
            fb.evaluate(self.fills, [file])

    def test_empty_fills_and_zero_variance_are_valid_json(self):
        file = self.snapshot("2026-11-27/matches-19.jsonl", [{"r": ms(EARLY), "matches": {"m": match("m", EARLY)}}])
        self.fills.write_bytes(b"")
        self.attest([file])
        r = fb.evaluate(self.fills, [file], self.att)
        self.assertEqual(r["verdict"], "нет")
        self.assertEqual(r["stats"]["pooled"]["trades"], 0)
        self.assertIsNone(r["stats"]["pooled"]["se_usd"])
        self.assertEqual(r["checks"][0]["result"], "FAIL")
        json.dumps(r, allow_nan=False)
        premature = fb.evaluate(self.fills, [file], as_of=fb.DEADLINE)
        self.assertEqual(premature["computed_paper_outcome"], "идёт")
        equal = [{"match": s, "net": 1, "shares": 4, "day": EARLY[:10]} for s in ("a", "b")]
        self.assertIsNone(fb.statistics(equal, fb.load_ratio())["t"])

    def test_cli_reproducibility_invalid_inputs_and_standard_raw_files(self):
        td = ms(EARLY) + 120_000
        e = entry(1, "m", td)
        self.fills.write_bytes(jsonl([e, exit_a(e, 3)]))
        self.snapshot("2026-11-27/matches-19.jsonl.gz", [{"r": ms(EARLY), "matches": {"m": match("m", EARLY)}}])
        cmd = [sys.executable, "-I", "-B", str(HERE / "football.py"), "--fills", str(self.fills),
               "--matches", str(self.tape), "--output", str(self.out)]
        for _ in range(2):
            p = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual(len(p.stdout.splitlines()), 1)
            if _ == 0:
                first = self.out.read_bytes()
            self.assertEqual(self.out.read_bytes(), first)
        self.assertEqual(json.loads(first)["input_sha256"]["fills"], digest(self.fills))
        self.fills.write_bytes(jsonl([e, e]))
        self.assertIn("Duplicate", subprocess.run(cmd, capture_output=True, text=True).stderr)
        self.assertEqual(self.out.read_bytes(), first)
        self.fills.write_bytes(jsonl([exit_a(e, 3)]))
        self.assertIn("orphan", subprocess.run(cmd, capture_output=True, text=True).stderr)
        self.fills.write_bytes(b"{")
        self.assertIn("Partial line", subprocess.run(cmd, capture_output=True, text=True).stderr)
        (self.tape / "matches.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "dated hourly"):
            fb.match_files([self.tape / "matches.json"])


if __name__ == "__main__":
    unittest.main()
