"""Recover the two registered MLB measurements for the second family-tagged hour."""

from contextlib import closing
import json

from .lol_first_replay import read_sealed_rows, summarize_rows
from .lol_tagged_eight import marked_bounds
from .mlb_first_replay import RANK_SHA
from .mlb_october_tagged import readonly
from .part_b import OUT, dig
from .part_b_metrics import LIVE_DELAYS
from .part_b_net import DATA, transfer_lock


HOUR = "2026-10-16T00"
SEAL = (589, "871a0e75df271c933db6adf5400f69e9f3b9f1702359e91dc8eb4a2c78d22874")


def report():
    with transfer_lock(DATA), closing(readonly(OUT / "coverage.sqlite")) as db:
        family = json.loads((OUT / "selection.json").read_bytes())["families"]["mlb"]
        ranked_hour = family["top"][1]
        packed = json.dumps(family, sort_keys=True, separators=(",", ":"))
        if dig(packed) != RANK_SHA or ranked_hour["hour"] != HOUR:
            raise ValueError("The second hour of the MLB family-tag selection changed")
        rows = read_sealed_rows(db, "mlb", HOUR, SEAL)

    result = summarize_rows(rows, SEAL[1], sensitivity=True)
    signals = [s for r in rows if not r.get("missing") for s in r["triggers"]]
    result.update(
        family="mlb",
        tagged_rank=2,
        tagged_selection=ranked_hour,
        tagged_ranking_sha256=RANK_SHA,
        two_trade_fills={
            str(delay): {str(budget): marked_bounds(signals, delay, budget) for budget in (20, 50)}
            for delay in LIVE_DELAYS
        },
    )
    return result


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True, allow_nan=False))
