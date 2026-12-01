"""Check all sealed NYC book frames from first receipt to each prelabelled basket's close."""

from collections import Counter
from decimal import Decimal
from hashlib import sha256
import gzip
import json

from .annual_coverage import digest, stamp
from .annual_signals import universe
from .nyc_five_closures import AFTER, CLI, HOME, ns_iso
from .recorder import Depth, S, entries

MINUTE = 60 * S
LIMIT = Decimal("0.985")


def targets():
    cli = json.loads(CLI.read_bytes())
    data = json.loads(gzip.decompress(AFTER.read_bytes()))
    (event,) = [
        e
        for page in data["pages"].values()
        for e in page["events"]
        if e["slug"] == "precipitation-in-nyc-in-november"
    ]
    registered = {m["conditionId"]: m for m in event["markets"]}
    result = {}
    for m in cli["markets"]:
        if not m["cli_label"]["dead_known_on_mac"]:
            continue
        cid = m["condition_id"]
        closed = registered[cid]
        tokens = [m["yes_token"], m["no_token"]]
        if not (
            closed["closed"]
            and closed["umaResolutionStatus"] == "resolved"
            and json.loads(closed["outcomes"]) == ["Yes", "No"]
            and json.loads(closed["outcomePrices"]) == ["0", "1"]
            and json.loads(closed["clobTokenIds"]) == tokens
            and closed["groupItemTitle"] == m["group_item_title"]
        ):
            raise ValueError("unexpected closed contract or token identity")
        result[cid] = dict(
            title=m["group_item_title"],
            tokens=tokens,
            stop=ns_iso(closed["closedTime"]),
            label_ns=ns_iso(m["cli_label"]["first_local_receipt_utc"]),
        )
    if len(result) != 4 or Decimal(cli["eligible_price_limit"]) != LIMIT:
        raise ValueError("changed pre-registered scope")
    return result


class Observation:
    def __init__(self, target):
        self.target = target
        self.counts = Counter()
        self.minimum = {}
        self.valid = False
        self.changes = []
        self.eligible = Decimal(0)

    def coverage(self, at, valid):
        if self.valid != valid and at < self.target["stop"]:
            if self.changes and at < self.changes[-1][0]:
                raise ValueError("receipt time regressed")
            self.valid = valid
            self.changes.append((at, valid))

    def price(self, source, at, price, size=None):
        if price is None or size is not None and Decimal(size) <= 0:
            return
        p = Decimal(price)
        if source not in self.minimum or p < Decimal(self.minimum[source]["price"]):
            self.minimum[source] = dict(price=str(p), shares=size, first_seen=stamp(at))
        if p <= LIMIT:
            raise ValueError(
                f"visible eligible {source} offer at {stamp(at)}; requires five-second execution replay"
            )

    def book(self, at, depth):
        levels = depth.levels(mirror=True)
        self.coverage(at, levels is not None)
        if levels and levels["asks"]:
            self.eligible = max(
                self.eligible,
                sum(
                    (Decimal(q) for p, q in levels["asks"] if Decimal(p) <= LIMIT),
                    Decimal(0),
                ),
            )
            p, q = levels["asks"][0]
            self.price("derived_sized_no_ask", at, p, q)

    def summarize(self, start):
        stop = self.target["stop"]
        last = start
        valid = False
        gaps = []
        for at, state in [*self.changes, (stop, False)]:
            if not valid and last < at:
                gaps.append((last, at))
            last, valid = at, state
        grid = range((start // MINUTE + 1) * MINUTE, stop, MINUTE)
        missing = [t for t in grid if any(a <= t < b for a, b in gaps)]
        incomplete_windows = [
            t for t in grid if any(a <= t and t - 5 * S < b for a, b in gaps)
        ]
        touched = {
            m for a, b in gaps for m in range(a // MINUTE, (b - 1) // MINUTE + 1)
        }
        return dict(
            basket=self.target["title"],
            closed_utc=stamp(stop),
            observed_minima=self.minimum,
            counts=self.counts,
            unknown_ns=sum(b - a for a, b in gaps),
            unknown_intervals=len(gaps),
            longest_unknown_periods=[
                dict(start=stamp(a), end=stamp(b))
                for a, b in sorted(gaps, key=lambda span: span[0] - span[1])[:8]
            ],
            utc_grid_ticks=len(grid),
            unknown_ticks=[stamp(t) for t in missing],
            fully_observed_five_second_windows=len(grid) - len(incomplete_windows),
            incomplete_five_second_windows=[stamp(t) for t in incomplete_windows],
            minutes_touched_by_unknown=len(touched),
            observed_max_eligible_shares=str(self.eligible),
        )


def receipt():
    markets = targets()
    stats = {cid: Observation(m) for cid, m in markets.items()}
    limit = max(m["stop"] for m in markets.values())
    paths = [
        p
        for p in sorted((HOME / "segments").glob("*.jsonl.zst"))
        if int(p.name.split(".")[0]) < limit
    ]
    universes = {}
    first = None
    previous_session = None
    depths = {}
    last_confirmed = None
    signatures = sha256()
    sessions = []
    for path in paths:
        signatures.update((path.name + " " + digest(path) + "\n").encode())
        end = None
        for typ, t, _, payload in entries(path):
            if typ == "header":
                key = payload["market_sha256"]
                if key not in universes:
                    universes[key] = universe(HOME, payload)
                u = universes[key]
                yes = {}
                no = {}
                for cid, m in markets.items():
                    y, n = (u.tokens[token]["i"] for token in m["tokens"])
                    c = u.markets[u.market_index[y]]
                    if (
                        c["condition_id"] != cid
                        or c["tokens"][c["canonical"]] != m["tokens"][0]
                        or u.market_index[n] != u.market_index[y]
                    ):
                        raise ValueError("unexpected token binding")
                    yes[y] = cid
                    no[n] = cid
                carried = depths if payload["session"] == previous_session else {}
                depths = {i: Depth() for i in yes}
                if payload["session"] != previous_session:
                    if payload["checkpoints"]:
                        raise ValueError("checkpoint crossed a connection boundary")
                    previous_session = payload["session"]
                    sessions.append(previous_session)
                for i, venue, at, top, bids, asks in payload["checkpoints"]:
                    if i in yes:
                        cid = yes[i]
                        depths[i] = Depth([dict(bids), dict(asks)], venue, at, top)
                        if t < markets[cid]["stop"]:
                            stats[cid].counts["canonical_checkpoints"] += 1
                            stats[cid].book(t, depths[i])
                # An absent checkpoint on a continuous segment cannot imply continued valid depth.
                for i, cid in yes.items():
                    if depths[i].sides is None:
                        stats[cid].coverage(t, False)
                    if carried and (
                        carried[i].sides != depths[i].sides
                        or depths[i].sides is not None
                        and carried[i] != depths[i]
                    ):
                        raise ValueError(
                            "checkpoint differs from replayed depth at rotation"
                        )
            elif typ in ("frame", "heartbeat"):
                if first is None:
                    first = t
                if typ == "heartbeat":
                    continue
                touched = set()
                for row in payload:
                    k, i = row[:2]
                    if i in yes and k in ("s", "d"):
                        cid = yes[i]
                        if t >= markets[cid]["stop"]:
                            continue
                        stats[cid].counts[
                            "canonical_snapshots"
                            if k == "s"
                            else "canonical_delta_messages"
                        ] += 1
                        depths[i].apply(row, t)
                        touched.add(i)
                    elif i in no and k in ("m", "b"):
                        cid = no[i]
                        if t >= markets[cid]["stop"]:
                            continue
                        source = (
                            "direct_sized_no_ask"
                            if k == "m"
                            else "direct_no_bbo_without_size"
                        )
                        stats[cid].counts[source] += 1
                        if k == "m" and row[4]:
                            stats[cid].price(source, t, *row[4])
                        if k == "b" and row[4] is not None:
                            stats[cid].price(source, t, row[4])
                for i in touched:
                    stats[yes[i]].book(t, depths[i])
            elif typ == "end":
                end = t
                last_confirmed = payload["confirmed_ns"]
                if payload["reason"] != "rotate":
                    for obs in stats.values():
                        obs.coverage(last_confirmed + 1, False)
        if end is None:
            raise ValueError("unsealed segment")
    if (
        first is None
        or last_confirmed < limit
        or max(m["label_ns"] for m in markets.values()) >= first
    ):
        raise ValueError("incomplete window or labels not available before capture")
    return dict(
        start_utc=stamp(first),
        maximum_no_price=str(LIMIT),
        segments=len(paths),
        sessions=len(sessions),
        first_file=paths[0].name,
        last_file=paths[-1].name,
        sha256_ordered_filename_and_content_digests=signatures.hexdigest(),
        frozen_inputs_sha256={p.name: digest(p) for p in (CLI, AFTER)},
        markets={cid: stats[cid].summarize(first) for cid in markets},
    )


if __name__ == "__main__":
    print(json.dumps(receipt(), indent=2, ensure_ascii=False))
