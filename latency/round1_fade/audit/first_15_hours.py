"""Read the frozen 15-hour prefix of RND1-02 from the small local JSON receipts."""

from collections import Counter
from hashlib import sha256
import json

from ..report import DATA, DELAYS, LIST_SHA, SOURCE, STAKES, measure

PREFIX_13 = "958450d88ad7be5c6aec2aaf9ec2ec8d56408b6a2c1aaa70afca4f6f7e0e4995"
PREFIX_15 = "8631321614fd850e00d0ba361de8d41b263925d6bfe980daedd3379b8f46faf8"


def receipts():
    hours = (SOURCE / "fresh_hours.txt").read_bytes()
    if sha256(hours).hexdigest() != LIST_SHA:
        raise ValueError("Frozen hour list changed")
    out = []
    hashes = sha256()
    for i, hour in enumerate(hours.decode().splitlines()[:15]):
        raw = (DATA / "round1_fade/hours" / f"{hour}.json").read_bytes()
        receipt = json.loads(raw)
        if (receipt["index"], receipt["hour"], receipt["status"]) != (i, hour, "ok"):
            raise ValueError(f"Unexpected receipt at position {i + 1}")
        digest = sha256(raw)
        hashes.update(digest.digest())
        if i + 1 in (13, 15):
            expected = PREFIX_13 if i + 1 == 13 else PREFIX_15
            if hashes.hexdigest() != expected:
                raise ValueError(f"Changed input in first {i + 1} receipts")
        if i >= 13:
            print(
                f"position {i + 1}: {hour} {digest.hexdigest()} "
                f"OOS rows={len(receipt['events'])} IS rows={len(receipt['in_sample_events'])}"
            )
        out.append(receipt)
    return out


def show(label, rows):
    fills = [r for r in rows if r["filled"]]
    matches = {r["match_id"] for r in fills}
    signals = {(r["market_id"], r["t0_ms"], r["side"]) for r in rows}
    bbo = sum(r["bbo_checked"] and r["bbo_match"] is True for r in rows)
    print(
        f"{label}: matches with fills={len(matches)} unique signals={len(signals)} "
        f"signal markets={len({r['market_id'] for r in rows})} scenario fills={len(fills)} BBO={bbo}/{len(rows)}"
    )
    print("delay stake fills matches wins losses hold_usd exit10_usd")
    for delay in DELAYS:
        for stake in STAKES:
            cell = [
                r for r in rows if r["delay_s"] == delay and r["stake_usd"] == stake
            ]
            metrics = measure(cell)
            executed = [r for r in cell if r["filled"]]
            outcomes = Counter(r["side"] == r["winner"] for r in executed)
            if (
                metrics["v_hold_unknown_fills"]
                or metrics["v_exit10_unknown_fills"]
                or any(r["winner"] is None for r in executed)
            ):
                raise ValueError("Unvalued fill in sealed prefix")
            print(
                delay,
                stake,
                metrics["fills"],
                len({r["match_id"] for r in executed}),
                outcomes[True],
                outcomes[False],
                f"{metrics['v_hold']:+.2f}",
                f"{metrics['v_exit10']:+.2f}",
            )
    return matches


def main():
    docs = receipts()
    prior = [r for h in docs[:13] for r in h["events"]]
    added = [r for h in docs[13:] for r in h["events"]]
    previous = show("1–13", prior)
    current = show("14–15", added)
    print("New matches:", ", ".join(sorted(current - previous)))
    show("1–15", prior + added)


if __name__ == "__main__":
    main()
