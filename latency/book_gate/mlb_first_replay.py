"""Reproduce the first MLB replay from the sealed family-tag selection and receipts."""

from contextlib import closing
from hashlib import sha256
import json

from .lol_first_replay import read_sealed_rows, summarize_rows
from .lol_tagged_eight import marked_bounds
from .mlb_october_tagged import readonly
from .part_b import OUT
from .part_b_metrics import LIVE_DELAYS
from .part_b_net import DATA, transfer_lock

HOUR = "2026-10-04T21"
RANK_SHA = "651b6cd846f3364afb0214cf25a755af3ed22aa94dd0d2b9fd9906d0a8fc28ce"
SEAL = (1542, "80e1d7485464fa7307d65092314e331693b705c8941ca47b7ec5474a8ff1bb7c")


def report():
    with transfer_lock(DATA), closing(readonly(OUT / "coverage.sqlite")) as db:
        selection = json.loads((OUT / "selection.json").read_bytes())["families"]["mlb"]
        leader = selection["top"][0]
        packed = json.dumps(selection, sort_keys=True, separators=(",", ":")).encode()
        if sha256(packed).hexdigest() != RANK_SHA or leader["hour"] != HOUR:
            raise ValueError("The first family-tag MLB hour changed")
        rows = read_sealed_rows(db, "mlb", HOUR, SEAL)

    result = summarize_rows(rows, SEAL[1], sensitivity=True)
    measured = [row for row in rows if not row.get("missing")]
    signals = [signal for row in measured for signal in row["triggers"]]
    result["tagged_ranking_sha256"] = RANK_SHA
    result["confirmed_jumps"] = [
        {
            "market_slug": row["slug"],
            "time_ms": jump["t"],
            "standing_by_delay_ms": jump["primary"]["standing"],
            "upper_at_250ms_plus_venue_delay": jump["primary"]["upper"]["250"],
        }
        for row in measured
        for jump in row["repricings"]
        if jump["primary"]["status"] == "confirmed"
    ]
    result["family"] = "mlb"
    result["tagged_leader"] = leader
    result["two_trade_fills"] = {
        str(delay): {
            str(budget): marked_bounds(signals, delay, budget) for budget in (20, 50)
        }
        for delay in LIVE_DELAYS
    }
    return result


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True, allow_nan=False))
