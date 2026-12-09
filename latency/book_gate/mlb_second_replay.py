"""Recover both registered MLB measurements from a sealed family-tagged hour."""

import argparse
from contextlib import closing
import json

from .lol_first_replay import read_sealed_rows, summarize_rows
from .lol_tagged_eight import marked_bounds
from .mlb_first_replay import RANK_SHA
from .mlb_october_tagged import readonly
from .part_b import OUT, dig
from .part_b_metrics import LIVE_DELAYS
from .part_b_net import DATA, transfer_lock


SEALED = {
    2: ("2026-10-16T00", 589, "871a0e75df271c933db6adf5400f69e9f3b9f1702359e91dc8eb4a2c78d22874"),
    3: ("2026-10-03T19", 1751, "120d8e180c53ce9904b87795f898d77fca1080f4f16b241d5a1adae96c4deb70"),
    4: ("2026-10-07T23", 883, "1bc4763c05d44bee9e1a58223c4637e6f3e88877741c77d663d64a76d67a5367"),
}


def report(rank=2):
    hour, count, score_sha = SEALED[rank]
    with transfer_lock(DATA), closing(readonly(OUT / "coverage.sqlite")) as db:
        family = json.loads((OUT / "selection.json").read_bytes())["families"]["mlb"]
        ranked_hour = family["top"][rank - 1]
        packed = json.dumps(family, sort_keys=True, separators=(",", ":"))
        if dig(packed) != RANK_SHA or ranked_hour["hour"] != hour:
            raise ValueError(f"The MLB family-tag selection changed at rank {rank}")
        rows = read_sealed_rows(db, "mlb", hour, (count, score_sha))

    result = summarize_rows(rows, score_sha, sensitivity=True)
    signals = [s for r in rows if not r.get("missing") for s in r["triggers"]]
    result.update(
        family="mlb",
        tagged_rank=rank,
        tagged_selection=ranked_hour,
        tagged_ranking_sha256=RANK_SHA,
        two_trade_fills={
            str(delay): {str(budget): marked_bounds(signals, delay, budget) for budget in (20, 50)}
            for delay in LIVE_DELAYS
        },
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rank", type=int, choices=sorted(SEALED), default=2)
    print(json.dumps(report(parser.parse_args().rank), indent=2, sort_keys=True, allow_nan=False))
