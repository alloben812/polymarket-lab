"""Report RND1-02 hours 16–17 using only the two sealed receipts and the frozen lists."""

from hashlib import sha256
import json

from ..report import DATA, DELAYS, LIST_SHA, SOURCE, STAKES, measure, previously_read


RECEIPTS = (
    "e45cc1306ba850a788ceb78af803b5426a6d94cbd45b2dabdedc8c74afcc30b3",
    "b23e304a37cbc16aae5990b32f9e37c12bfae2a3f1a9465c0ab6b3d719c5edec",
)


def evidence():
    frozen = (SOURCE / "fresh_hours.txt").read_bytes()
    if sha256(frozen).hexdigest() != LIST_SHA:
        raise ValueError("frozen order differs")
    order = frozen.decode().splitlines()
    prior = previously_read()
    print(
        "Known prior-read exceptions:",
        len(prior),
        "in first 17:",
        len(set(order[:17]) & prior),
    )
    groups = {"events": [], "in_sample_events": []}
    print(
        "position utc receipt_sha256 OOS_markets original_markets OOS_scenarios original_scenarios registered_fresh known_prior_reads"
    )
    for i, fingerprint in enumerate(RECEIPTS, 15):
        hour = order[i]
        raw = (DATA / "round1_fade/hours" / f"{hour}.json").read_bytes()
        p = json.loads(raw)
        if (
            (p["index"], p["hour"], p["status"]) != (i, hour, "ok")
            or sha256(raw).hexdigest() != fingerprint
            or not p["catalog_complete"]
        ):
            raise ValueError("receipt identity or completeness differs")
        print(
            i + 1,
            hour,
            fingerprint,
            len(p["markets"]),
            len(p["in_sample_markets"]),
            len(p["events"]),
            len(p["in_sample_events"]),
            p["fresh_registered"],
            p["prior_read_sources"],
        )
        print("Central and context partitions:", sorted(p["provenance"]["files"]))
        for group in groups:
            groups[group].extend(p[group])
    for group, rows in groups.items():
        keys = {(r["t0_ms"], r["market_id"], r["side"]) for r in rows}
        print(
            group,
            "signals",
            len(keys),
            "markets",
            len({r["market_id"] for r in rows}),
            "matches",
            sorted({r["match_id"] for r in rows}),
            "BBO",
            sum(r["bbo_checked"] and r["bbo_match"] is True for r in rows),
            "/",
            len(rows),
        )
        print("delay_s limit_usd fills matches wins losses hold_usd exit10_usd")
        for delay in DELAYS:
            for limit in STAKES:
                cell = [
                    r for r in rows if r["delay_s"] == delay and r["stake_usd"] == limit
                ]
                m = measure(cell)
                fills = [r for r in cell if r["filled"]]
                if (
                    m["v_hold_unknown_fills"]
                    or m["v_exit10_unknown_fills"]
                    or any(r["winner"] is None for r in fills)
                ):
                    raise ValueError("missing result for a reported fill")
                won = sum(r["winner"] == r["side"] for r in fills)
                print(
                    delay,
                    limit,
                    len(fills),
                    len({r["match_id"] for r in fills}),
                    won,
                    len(fills) - won,
                    f"{m['v_hold']:+.2f}",
                    f"{m['v_exit10']:+.2f}",
                )


if __name__ == "__main__":
    evidence()
