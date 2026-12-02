"""Apply the last three Spotify settlements to the previously fixed +5s books."""

from collections import Counter
from decimal import Decimal
import gzip
import json

from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA
from .catalog import market
from .recorder import ROOT
from .settlement_history import versions
from .spotify_settlement_1725 import gamma_catalog
from .spotify_side_entries_1725 import HERE, WINDOW, WINDOW_SHA, fixed, replay_books

OBSERVATIONS = {
    "531468": (1796254577230, "3b41747e65930c9ea450bb5b538e14ebe7bd597b081421131baad155e6d66413"),
    "704669": (1796254585260, "9ce6f6289e3b8426cb3e2200a5f96232564a971922b5cd9289df8990013b6e37"),
    "704672": (1796254595811, "35c599b9f154d091da9330950dd0234db87c59a3a1781249ceb97130ff04e34d"),
}
LEGS = HERE / "annual-window-0105-legs-20261201.json.gz"
LEGS_SHA = "7607592a271469d796d8ae80bd423186f4e9af45b5b97ac45757a090bd14b7b4"
PRIOR = HERE / "spotify_side_entries_1725.json"
PRIOR_SHA = "86abf93da0b1d1438275d7b94ed112568bdfeaee690c08fbc84be3ff12ea809e"


def receipt():
    _, catalog, events, _, _ = gamma_catalog()
    titles = {event["event_id"]: event["title"] for event in events}
    sides = {cid: row for cid, row in catalog.items() if row["role"] == "side"}
    pending = {cid for cid, row in sides.items() if row["closed_winner"] is None}
    assert len(pending) == 3
    winners, sources = {}, {}
    for eid, (when, state_sha) in OBSERVATIONS.items():
        (version,) = (v for v in versions(ROOT, eid, changes_only=False) if v["received_ms"] == when)
        event = version["event"]
        assert version["state_sha256"] == state_sha and str(event["id"]) == eid
        sources[eid] = {k: version[k] for k in ("received_ms", "response_sha256", "state_sha256")}
        for raw in event["markets"]:
            leg = market(event, raw, "spotify_wrapped", when)
            cid = leg["condition_id"]
            assert all(leg[key] == sides[cid][key] for key in ("market_id", "event_id", "tokens", "outcomes", "role"))
            if cid not in pending:
                assert leg["closed_winner"] == sides[cid]["closed_winner"]
                continue
            assert leg["closed"] and leg["closed_winner"] == "Yes" and raw["umaResolutionStatus"] == "resolved"
            assert leg["outcomes"] == ["Yes", "No"] and json.loads(raw["outcomePrices"]) == ["1", "0"]
            sides[cid] = leg
            winners[cid] = dict(
                event_id=eid, market_id=leg["market_id"], event=titles[eid],
                winner=leg["group_item_title"], closed_time=leg["closed_time"],
                tokens=dict(zip(leg["outcomes"], leg["tokens"], strict=True)),
            )
    assert pending == set(winners)
    legs = json.loads(gzip.decompress(fixed(LEGS, LEGS_SHA)))
    assert len(legs) == len(sides) == 526 and {r["cid"] for r in legs} == set(sides)
    counts = {}
    for leg in legs:
        row = sides[leg["cid"]]
        assert leg["tokens"] == row["tokens"] and leg["outcomes"] == row["outcomes"]
        assert leg["side_trade_messages"] == 0 and row["closed_winner"] in ("Yes", "No")
        if leg["cid"] in winners:
            winners[leg["cid"]]["fixed_plus_5"] = leg["at_five"]
        counts.setdefault(leg["at_five"]["state"], Counter())[row["closed_winner"]] += 1

    window = json.loads(fixed(WINDOW, WINDOW_SHA))["windows"][0]
    new = replay_books(window, winners)
    prior = json.loads(fixed(PRIOR, PRIOR_SHA))
    assert all(prior[k] == new[k] for k in ("anchor", "plus_5_ns", "plus_35_ns", "segment", "budget_usd", "limit"))
    assert not prior["rows"].keys() & winners.keys()
    for row in winners.values():
        assert all(row["plus_5"][k] == v for k, v in row["fixed_plus_5"].items())
        assert not row["venue_window_messages"]
    all_yes = prior["rows"] | winners
    assert set(all_yes) == {c for c, row in sides.items() if row["closed_winner"] == "Yes"}
    assert all(not any(row["trade_messages"].values()) for row in all_yes.values())
    eligible = {
        cid: Decimal(row["plus_5"]["displayed_budget_shares"]) - 50
        for cid, row in all_yes.items() if row["plus_5"]["state"] == "at_least_50"
    }
    assert len(eligible) == counts["at_least_50"]["Yes"] and counts["at_least_50"]["No"] > 0
    return dict(
        new, final_gamma=sources, prior_eight_sha256=PRIOR_SHA, fixed_legs_sha256=LEGS_SHA,
        outcomes_by_plus_5=counts, all_side_yes=len(all_yes),
        all_side_yes_eligible_plus_35=sum(r["plus_35"]["state"] == "at_least_50" for r in all_yes.values()),
        single_full_50_quote_scenario_before_fee=dict(
            minimum_usd="-50", maximum_usd=str(max(eligible.values())),
            maximum_cid=max(eligible, key=eligible.get),
        ),
    )


if __name__ == "__main__":
    with transfer_lock(DATA):
        print(json.dumps(receipt(), indent=2, sort_keys=True, ensure_ascii=False))
