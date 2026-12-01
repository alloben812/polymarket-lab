"""Check Seattle's seven official payouts, its two alternative paper paths and the rotation."""

from datetime import datetime
from decimal import Decimal
import gzip
from hashlib import sha256
import json

from .precipitation_registry import DATA as REGISTRY_DATA, bin_result, notes_at
from .protected_gap_1510 import (
    CATALOG,
    CLM,
    HOME,
    ROOT,
    audit_session,
    digest,
    entries,
    stamp,
    summarize,
    universe,
)
from .seatac_cli_window import budget
from .settlement_history import state, versions

GAMMA = CLM.with_name("seattle-gamma-1646.json.gz")
CLI = CLM.with_name("seatac-cli-0221-20261201.json")
CITY = "1283558"
CUT = 1796143800014215000


def money(side, cid, token, grid, levels, saved, market):
    labels = json.loads(market["outcomes"])
    if json.loads(market["clobTokenIds"])[labels.index(side)] != token:
        raise ValueError("paper outcome token differs from Gamma")
    calculated = budget({Decimal(p): Decimal(q) for p, q in levels})
    fields = ("shares", "legs", "spend_before_fee_usd", "fee_usd", "total_usd")
    if any(saved[k] != calculated[k] for k in fields):
        raise ValueError("paper basket differs from recorded levels or fees")
    cost = Decimal(calculated["total_usd"])
    payout = Decimal(calculated["shares"]) * int(bin_result(market) == side)
    return dict(
        condition_id=cid,
        token=token,
        side=side,
        bracket=market["groupItemTitle"],
        first_available_grid=stamp(grid),
        **{k: calculated[k] for k in fields},
        payout_usd=str(payout),
        net_usd=str(payout - cost),
    )


def receipt():
    source = json.loads(gzip.decompress(GAMMA.read_bytes()))
    roster = json.loads(gzip.decompress(CATALOG.read_bytes()))["markets"]
    city = {m["condition_id"]: m for m in roster if m["family"] == "precip_seattle"}
    recorded = [
        r
        for r in versions(ROOT, CITY, changes_only=False)
        if r["received_ms"] * 10**6 <= CUT
    ]
    listed = [
        r
        for r in versions(ROOT, CITY, listing=True, changes_only=False)
        if r["received_ms"] * 10**6 <= CUT
    ]
    (e,) = source["events"]
    terminal = next(
        r
        for r in recorded
        if any(bin_result(m) is not None for m in r["event"]["markets"])
    )
    prior = max(
        (r for r in recorded if r["received_ms"] < terminal["received_ms"]),
        key=lambda r: r["received_ms"],
    )
    if (
        not e["closed"]
        or source["request"] != "/events/" + CITY
        or str(e["id"]) != CITY
        or source["received_ms"] != terminal["received_ms"]
        or source["response_sha256"] != terminal["response_sha256"]
        or sha256(state(e, keep_order_acceptance=True)).hexdigest()
        != terminal["state_sha256"]
        or any(
            bin_result(m) is not None
            for r in [prior, *listed]
            for m in r["event"]["markets"]
        )
    ):
        raise ValueError("Gamma receipt, chronology or state mismatch")
    markets = {m["conditionId"]: m for m in e["markets"]}
    if markets.keys() != city.keys() or len(city) != 7:
        raise ValueError("Seattle contract set differs")
    payouts = []
    for cid, reg in city.items():
        m = markets[cid]
        if (
            json.loads(m["clobTokenIds"]) != reg["tokens"]
            or json.loads(m["outcomes"]) != reg["outcomes"]
            or str(m["id"]) != reg["market_id"]
            or m["description"] != reg["rules"]
            or m["groupItemTitle"] != reg["group_item_title"]
            or m["closed"] is not True
            or m["acceptingOrders"] is not False
            or m["umaResolutionStatus"] != "resolved"
        ):
            raise ValueError("terminal flags or fixed contract binding differ")
        payouts.append(
            dict(
                market_id=m["id"],
                condition_id=cid,
                bracket=m["groupItemTitle"],
                payout=bin_result(m),
                token_payouts=json.loads(m["outcomePrices"]),
                market_closed_utc=datetime.fromisoformat(m["closedTime"]).isoformat(),
            )
        )
    if sorted(p["payout"] for p in payouts) != ["No"] * 6 + ["Yes"]:
        raise ValueError("incomplete or conflicting ladder")

    cli, clm = [json.loads(p.read_bytes()) for p in (CLI, CLM)]
    m = cli["scope_market"]
    primary = cli["continuous_5s_by_mark"]["first_causal_grid"]
    no = money(
        "No",
        m["condition_id"],
        m["no_token"],
        cli["marks_ns"]["first_causal_grid"],
        primary["levels"],
        primary["single_50_usd_including_fee"],
        markets[m["condition_id"]],
    )
    airport = clm["sources"]["SEA"]
    yes = clm["direct_yes"]["SEA"]
    alternative = money(
        "Yes",
        airport["condition_id"],
        airport["yes_token"],
        yes["first_causal_grid"][0]["tick_ns"],
        yes["first_causal_stable_direct_yes_asks"],
        yes["independent_fresh_50_usd_yes_example"],
        markets[airport["condition_id"]],
    )
    if no["total_usd"] != "50.000000" or clm["prior_no"]["legs"] != no["legs"]:
        raise ValueError("unmatched prior cash commitment")

    before, after = [
        HOME / "segments" / (n + ".jsonl.zst")
        for n in ("01796143500025737000", "01796143680081411000")
    ]
    scope = {m["condition_id"]: m for m in roster if m["family"] == "spotify_wrapped"}
    live = audit_session([after.name.split(".")[0]], scope)
    subscribed = []
    for p in (before, after):
        k, _, _, h = next(entries(p))
        if k != "header":
            raise ValueError("missing header")
        subscribed.append(
            sum(1 for m in universe(HOME, h).markets if m["condition_id"] in city)
        )
    end = next(v for k, _, _, v in entries(before) if k == "end")
    if (
        end["reason"] != "catalog_changed"
        or subscribed != [7, 0]
        or live.confirmed != CUT
    ):
        raise ValueError("Seattle removal or recovery cutoff mismatch")
    official_notes = [
        n for n in notes_at(REGISTRY_DATA, stamp(CUT)) if n["event_id"] == CITY
    ]
    if official_notes:
        raise ValueError(
            "new exact-value evidence at the fixed cutoff requires reconciliation"
        )
    station = {}
    for key, s in clm["sources"].items():
        document = s["document"]
        if (
            digest(ROOT / "iem/products" / (document["text_sha256"] + ".txt"))
            != document["text_sha256"]
        ):
            raise ValueError("IEM text changed")
        station[key] = dict(
            station=document["station"],
            value_inches=document["precip_inches"],
            text_sha256=document["text_sha256"],
            first_received=stamp(s["first_received_ns"]),
            bracket=s["bracket"],
            official_token_outcome=bin_result(markets[s["condition_id"]]),
            finalized=document["official_finalization_confirmed"],
        )
    return dict(
        cutoff=stamp(CUT),
        inputs_sha256={
            p.name: digest(p) for p in (GAMMA, CATALOG, CLI, CLM, before, after)
        },
        gamma=dict(
            request=source["request"],
            last_direct_open=stamp(prior["received_ms"] * 10**6),
            prior_response_sha256=prior["response_sha256"],
            event_close=e["closedTime"],
            first_direct_terminal=stamp(source["received_ms"] * 10**6),
            response_sha256=terminal["response_sha256"],
            normalized_state_sha256=terminal["state_sha256"],
        ),
        seven_contracts=payouts,
        station_documents=station,
        contract_source_exhibits_at_cutoff=len(official_notes),
        exact_finalized_NOAA_value=None,
        modeled_single_wallet=dict(
            start_usd="50",
            earlier_NO=no,
            later_YES_shares="0",
            ending_cash_usd="0",
            net_usd=no["net_usd"],
        ),
        alternative_hold_same_starting_cash_until_CLM=alternative,
        dated_rotation=dict(
            prior_seattle_markets=subscribed[0],
            new_seattle_markets=subscribed[1],
            last_old_receipt=stamp(end["confirmed_ns"]),
            first_new_receipt=stamp(live.first_wire),
            gap_ns=live.first_wire - end["confirmed_ns"],
            spotify=summarize(live, scope),
        ),
    )


if __name__ == "__main__":
    print(json.dumps(receipt(), indent=2, ensure_ascii=False))
