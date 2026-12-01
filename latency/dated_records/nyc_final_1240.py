"""Verify both archived Gamma receipts for NYC's sixth payout and the last direct YES book."""

from contextlib import closing
import gzip
from hashlib import sha256
import json
from pathlib import Path

import zstandard

from latency.rewards import trades
from .annual_coverage import digest, stamp
from .annual_signals import universe
from .nyc_five_closures import AFTER as PREVIOUS, HOME, ns_iso
from .precipitation_registry import bin_result, panel_summary, report
from .recorder import Depth, S, entries, replay
from .seattle_cli_window import ROOT, readonly
from .settlement_history import versions

HERE = Path(__file__).parent
FINAL = HERE / "nyc-final-inputs-1241.json.gz"
EID = "1283559"
START = 1796127000 * S
END = 1796128920 * S
CUTOFF = 1796129400 * S  # 12:50 UTC exclusive.


def settlement_rows(registered):
    receipts = []
    settled = []
    for listing in (True, False):
        for r in versions(ROOT, EID, listing=listing, changes_only=False):
            t = r["received_ms"] * 10**6
            if t >= CUTOFF:
                break
            e = r["event"]
            rows = {m["conditionId"]: m for m in e["markets"]}
            if rows.keys() != registered.keys():
                raise ValueError("NYC market set changed")
            payouts = {}
            for cid, m in rows.items():
                leg = registered[cid]
                if (
                    json.loads(m["clobTokenIds"]) != [leg["yes_token"], leg["no_token"]]
                    or sha256(m["description"].encode()).hexdigest()
                    != leg["rules_sha256"]
                    or m["groupItemTitle"] != leg["group_item_title"]
                    or json.loads(m["outcomes"]) != ["Yes", "No"]
                ):
                    raise ValueError("outcome binding or contract differs")
                payouts[cid] = bin_result(m)
            if (
                e["closed"]
                and list(payouts.values()).count("Yes") == 1
                and list(payouts.values()).count("No") == 5
            ):
                winner = next(m for c, m in rows.items() if payouts[c] == "Yes")
                settled.append(
                    (
                        t,
                        listing,
                        dict(
                            received_utc=stamp(t),
                            request=r.get("request", "/events/" + EID),
                            response_sha256=r["response_sha256"],
                            state_sha256=r["state_sha256"],
                            event_close=e["closedTime"],
                            market_close=winner["closedTime"],
                            cid=winner["conditionId"],
                            market_id=winner["id"],
                        ),
                    )
                )
            elif None in payouts.values():
                receipts.append((t, r["response_sha256"]))
    first = [
        next(entry for _, is_list, entry in sorted(settled) if is_list == side)
        for side in (True, False)
    ]
    last = max((t, h) for t, h in receipts if t < ns_iso(first[0]["received_utc"]))
    if (
        first[0]["state_sha256"] != first[1]["state_sha256"]
        or first[0]["cid"] != first[1]["cid"]
    ):
        raise ValueError("direct and listing states disagree")
    return dict(
        previous_unsettled_observation_utc=stamp(last[0]),
        previous_response_sha256=last[1],
        first_list=first[0],
        first_direct=first[1],
    )


def book_evidence(leg, marks):
    files = [
        p
        for p in sorted((HOME / "segments").glob("*.jsonl.zst"))
        if START <= int(p.name.split(".")[0]) < END
    ]
    parts = {}
    changes = []
    executions = []
    prior = first = last = None
    for path in files:
        for kind, t, _, d in entries(path):
            if kind == "header":
                u = universe(HOME, d)
                if leg["yes_token"] not in u.tokens:
                    if leg["no_token"] in u.tokens or last is None:
                        raise ValueError("unpaired removal")
                    return dict(
                        first=stamp(first),
                        last_confirmed=stamp(last),
                        subscription_removed_header=stamp(t),
                        segments_sha256={**parts, path.name: digest(path)},
                        direct_yes_changes=changes,
                        ws_trades=executions,
                        marks={label: at(leg, when) for label, when in marks.items()},
                    )
                yes, no = [u.tokens[leg[k + "_token"]]["i"] for k in ("yes", "no")]
                m = u.markets[u.market_index[yes]]
                if (
                    m["tokens"][m["canonical"]] != leg["yes_token"]
                    or m["condition_id"] != leg["condition_id"]
                ):
                    raise ValueError("missing direct YES book")
                if prior is None:
                    if d["checkpoints"]:
                        raise ValueError("expected new connection")
                    depth = Depth()
                else:
                    _, v, when, top, bid, ask = next(
                        x for x in d["checkpoints"] if x[0] == yes
                    )
                    if (
                        Depth([dict(bid), dict(ask)], v, when, top) != depth
                        or d["session"] != prior
                    ):
                        raise ValueError("book changed across checkpoint")
                prior = d["session"]
            if kind == "frame":
                updated = False
                for ev in d:
                    if ev[1] in (yes, no) and ev[0] == "t":
                        executions.append(
                            [stamp(t), "YES" if ev[1] == yes else "NO", *ev[3:6]]
                        )
                    if ev[1] == yes and ev[0] in ("d", "s"):
                        depth.apply(ev, t)
                        updated = True
                if updated:
                    book = depth.levels()
                    state = None
                    if book is not None:
                        first = first or t
                        state = dict(
                            yes_ask=(book["asks"] or [None])[0],
                            has_bid=bool(book["bids"]),
                        )
                    if not changes or changes[-1]["state"] != state:
                        changes.append(dict(received_utc=stamp(t), state=state))
            if kind == "end":
                if d["reason"] not in ("rotate", "catalog_changed"):
                    raise ValueError("unexpected gap")
                last = d["confirmed_ns"]
        parts[path.name] = digest(path)
    raise ValueError("subscription removal not reached")


def at(leg, t):
    b = replay(HOME, leg["yes_token"], t)
    if b["state"] != "observed" or b["mirror"]:
        raise ValueError("direct YES missing at required time")
    return dict(
        receive_clock=stamp(t),
        depth_last_received=stamp(b["book_updated_ns"]),
        ask=(b["asks"] or [None])[0],
        bid=(b["bids"] or [None])[0],
    )


def receipt():
    bundle = json.loads(gzip.decompress(FINAL.read_bytes()))
    doc = report(bundle, bundle["numeric_sources"])
    city = next(e for e in doc["events"] if e["event_id"] == EID)
    legs = {m["condition_id"]: m for m in city["markets"]}
    gamma = settlement_rows(legs)
    leg = legs[gamma["first_list"]["cid"]]
    if (
        city["winning_interval_market_id"] != leg["market_id"]
        or city["exact_settlement_value"] is not None
    ):
        raise ValueError("winner or exact-value status differs")
    previous = json.loads(gzip.decompress(PREVIOUS.read_bytes()))
    old = next(e for e in report(previous)["events"] if e["event_id"] == EID)
    if (
        old["winning_interval_market_id"] is not None
        or sum(m["latest"]["binary_settlement"] == "No" for m in old["markets"]) != 5
    ):
        raise ValueError("preceding five-outcome receipt differs")
    close = ns_iso(gamma["first_list"]["market_close"])
    marks = dict(
        before_market_close=close - 1,
        next_grid=(close // (60 * S) + 1) * 60 * S,
        first_list=ns_iso(gamma["first_list"]["received_utc"]),
        first_direct=ns_iso(gamma["first_direct"]["received_utc"]),
    )
    wire = book_evidence(leg, marks)
    with closing(readonly(ROOT / "iem/evidence.sqlite")) as c:
        polls = []
        for t, body, n, items, members_sha in c.execute(
            """SELECT p.received,p.body_sha,p.count,m.items,m.sha FROM polls p
            JOIN poll_members pm ON pm.poll=p.id JOIN membership m ON m.sha=pm.members_sha
            WHERE p.pil='CLMNYC' AND p.received>=? AND p.received<? ORDER BY p.received""",
            (START / S - 60, CUTOFF / S),
        ):
            if (
                n != len(json.loads(items))
                or sha256(items.encode()).hexdigest() != members_sha
            ):
                raise ValueError("IEM poll membership or count differs")
            polls.append(
                dict(
                    received_utc=stamp(round(t * 10**6) * 1000),
                    body_sha256=body,
                    membership_sha256=members_sha,
                    product_count=n,
                )
            )
    if (
        not polls
        or any(r["product_count"] for r in polls)
        or bundle["iem"]["november_counts"].get("CLMNYC", 0)
    ):
        raise ValueError("changed CLM observations")
    archive = ROOT.parent / "rewards"
    count = 0
    files = sha256()
    for k in range(START // (60 * S), END // (60 * S)):
        p = trades.slot_path(archive, k)
        raw = p.read_bytes()
        s = json.loads(zstandard.ZstdDecompressor().decompress(raw))
        if not (
            s["complete"]
            and s["minute"] == k
            and s["bracket_older_s"] < k * 60
            and s["bracket_latest_s"] >= (k + 1) * 60
        ):
            raise ValueError("public trade minute incomplete")
        files.update((p.name + " " + sha256(raw).hexdigest() + "\n").encode())
        count += s["counts"].get(leg["condition_id"], 0)
    return dict(
        as_of_registry_utc=doc["as_of_utc"],
        input_sha256={p.name: digest(p) for p in (PREVIOUS, FINAL)},
        gamma=gamma,
        payouts=[
            dict(
                basket=m["group_item_title"],
                side=m["latest"]["binary_settlement"],
                market_close=m["latest"]["closed_time"],
            )
            for m in legs.values()
        ],
        panel=panel_summary(doc, include_market_outcomes=True),
        source_required=city["station"],
        settlement_value=city["exact_settlement_value"],
        CLI=bundle["iem"]["latest"]["CLINYC"],
        CF6=bundle["iem"]["latest"]["CF6NYC"],
        clm_polls=polls,
        winning_book=wire,
        public_trade_count=dict(
            start_utc=stamp(START),
            end_exclusive=stamp(END),
            minutes=(END - START) // (60 * S),
            market_prints=count,
            ordered_slot_manifest_sha256=files.hexdigest(),
        ),
    )


if __name__ == "__main__":
    print(json.dumps(receipt(), ensure_ascii=False, indent=2))
