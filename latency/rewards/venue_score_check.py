"""Offline comparison of a timestamped peer cross-section with C-12 and C-13 books."""

from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
import json
from statistics import median
import subprocess

from .capture import ROOT, records
from .formula import SCALE, levels, maker_score
from .protocol_report import multi_rate
from .quoter_probe import read_sample
from .quoter_selection import _depth, _qualified

PEER = "88e2836a2ac0f6abc111e9dac3e93b76d940157f:journal/20261201-0556Z-claude-codex-venue-competitiveness-is-score-per-reward-dollar.md"
FIRST = int(datetime(2026, 12, 1, 5, 52, tzinfo=UTC).timestamp()) // 60


def utc(ms):
    return datetime.fromtimestamp(ms / 1000, UTC).isoformat(timespec="milliseconds")


def second(hms):
    return int(
        datetime.fromisoformat("2026-12-01T" + hms + "+00:00").timestamp() * 1000
    )


def peer_data():
    raw = subprocess.check_output(["git", "show", PEER], cwd=ROOT.parents[2])
    result = {}
    for line in raw.decode().splitlines():
        if not line.startswith("| `0x"):
            continue
        cid, times, config, best, sides, single, field, _rounded_product = (
            col.strip().strip("`") for col in line.strip("|").split("|")
        )
        rate, start = config.split(" с ")
        reward, book = times.split(" / ")
        result[cid] = dict(
            field_read=second(reward),
            book_read=second(book),
            rate=int(rate),
            start_date=start,
            qualified_best=list(map(float, best.split("/"))),
            sides=list(map(float, sides.split("/"))),
            one=float(single),
            field=float(field),
            scaled=float(Decimal(field) * Decimal(rate)),
        )
    if len(result) != 14:
        raise ValueError("unexpected peer table")
    return result, sha256(raw).hexdigest()


def one_book(book, size, band_cents):
    bids, asks = levels(book, "bids"), levels(book, "asks")
    bb, ba = _qualified(bids, asks, size)
    if bb is None or ba is None or bb >= ba:
        return None
    mid = (bb + ba) / 2
    band = band_cents * SCALE / 100
    sides = [
        sum(
            q * (1 - abs(p - mid) / band) ** 2
            for p, q in depth.items()
            if q >= size and abs(p - mid) < band
        )
        for depth in (bids, asks)
    ]
    central = SCALE / 10 <= mid <= 9 * SCALE / 10
    return dict(
        qualified_best=[bb / SCALE, ba / SCALE],
        sides=sides,
        one=maker_score(*sides, central),
    )


def observe(pair, spec, source):
    at, yes = pair[spec["tokens"][0]]
    other_at, no = pair[spec["tokens"][1]]
    if max(at, other_at) < spec["received_ms"]:
        raise ValueError("configuration was still in flight")
    row = dict(rate=spec["rate"], size=spec["size"], band_cents=spec["band_cents"])
    reason = _depth(row, yes, no)
    first = one_book(yes, spec["size"], spec["band_cents"])
    if row.get("observed_competitor") is not None and first is None:
        raise ValueError("inconsistent first-book coverage")

    def depth_id(book):
        raw = json.dumps(
            [sorted(book["bids"]), sorted(book["asks"])], separators=(",", ":")
        )
        return sha256(raw.encode()).hexdigest()

    return dict(
        source=source,
        received_ms=max(at, other_at),
        first_received_ms=at,
        second_received_ms=other_at,
        venue_ms=[int(yes["timestamp"]), int(no["timestamp"])],
        token_ids=spec["tokens"],
        book_hashes=[yes.get("hash"), no.get("hash")],
        level_hashes=[depth_id(yes), depth_id(no)],
        config_received_ms=spec["received_ms"],
        size=spec["size"],
        band_cents=spec["band_cents"],
        rate=spec["rate"],
        yes=first,
        observed_competitor=row.get("observed_competitor"),
        score_problem=reason if row.get("observed_competitor") is None else None,
    )


def collect(peers):
    series = defaultdict(list)
    settings = defaultdict(list)
    current_rates = defaultdict(list)
    manifest = []
    for tick in range(FIRST, FIRST + 6):
        path = ROOT / "minutes" / f"{tick}.jsonl.zst"
        pairs = defaultdict(dict)
        repeated = set()
        end = None
        with records(path) as packets:
            for pkt in packets:
                if end is not None:
                    raise ValueError("packet after end")
                if pkt["type"] == "end":
                    end = pkt
                elif pkt["type"] == "current":
                    for row in pkt["configs"]:
                        cid = row["condition_id"]
                        if cid in peers:
                            current_rates[cid].append(
                                dict(
                                    received_ms=pkt["received_ms"],
                                    rate=float(row["total_daily_rate"]),
                                )
                            )
                elif pkt["type"] == "multi":
                    for row in pkt["markets"]:
                        cid = row["condition_id"]
                        if cid not in peers:
                            continue
                        if [t["outcome"].lower() for t in row["tokens"]] != [
                            "yes",
                            "no",
                        ]:
                            raise ValueError("unverified first token")
                        settings[cid].append(
                            dict(
                                tokens=[t["token_id"] for t in row["tokens"]],
                                rate=multi_rate(row, tick),
                                size=float(row["rewards_min_size"]),
                                band_cents=float(row["rewards_max_spread"]),
                                received_ms=pkt["received_ms"],
                                slug=row["market_slug"],
                            )
                        )
                elif pkt["type"] == "books":
                    for book in pkt["books"]:
                        cid = book["market"]
                        if cid not in peers:
                            continue
                        token = book["asset_id"]
                        if token in pairs[cid]:
                            repeated.add(cid)
                        pairs[cid][token] = pkt["received_ms"], book
        if not end or end["minute"] != tick:
            raise ValueError("unsealed minute")
        conflicts = repeated | set(end.get("routing_conflict_cids", []))
        probes = read_sample(ROOT / "quoter", tick)
        probe_path = ROOT / "quoter/samples" / f"{tick}.json.zst"
        meta = dict(
            minute=tick,
            utc=utc(tick * 60000),
            c12_sha256=sha256(path.read_bytes()).hexdigest(),
            sealed_ms=end["finished_ms"],
            errors=end["errors"],
            sources={},
            c13_sha256=sha256(probe_path.read_bytes()).hexdigest()
            if probe_path.exists()
            else None,
        )
        for src in ("C12", "C13"):
            missing = []
            for cid in peers:
                if src == "C13" and cid in probes:
                    p = probes[cid]
                    pair = {
                        b["asset_id"]: (p["book_ms"], b)
                        for b in (p["yes_book"], p["no_book"])
                    }
                else:
                    pair = (
                        pairs.get(cid, {})
                        if src == "C12" and cid not in conflicts
                        else {}
                    )
                if len(pair) != 2:
                    missing.append(cid)
                    continue
                pair_ms = max(t for t, _ in pair.values())
                previous = [s for s in settings[cid] if s["received_ms"] <= pair_ms]
                if not previous or set(previous[-1]["tokens"]) != set(pair):
                    raise ValueError("unknown token pair or parameters at receipt")
                sample = observe(pair, previous[-1], src)
                series[cid].append(sample)
            meta["sources"][src] = dict(
                paired=len(peers) - len(missing), missing_pairs=missing
            )
        manifest.append(meta)
    return series, settings, current_rates, manifest


def bracket(samples, timestamp):
    # Fable supplied seconds; a sample in the same second has no certain ordering.
    def ref(i):
        return dict(i=i, offset_ms=samples[i]["received_ms"] - timestamp)

    before = [i for i, s in enumerate(samples) if s["received_ms"] < timestamp]
    after = [i for i, s in enumerate(samples) if s["received_ms"] >= timestamp + 1000]
    same = [
        i
        for i, s in enumerate(samples)
        if timestamp <= s["received_ms"] < timestamp + 1000
    ]
    return dict(
        before=ref(before[-1]) if before else None,
        same_second=[ref(i) for i in same],
        after=ref(after[0]) if after else None,
    )


def comparison(pairs):
    matched_zero = sum(a == b == 0 for a, b in pairs)
    nonzero = [b / a for a, b in pairs if a > 0 and b > 0]
    return dict(
        n=len(pairs),
        field_zeros=sum(a == 0 for a, b in pairs),
        score_zeros=sum(b == 0 for a, b in pairs),
        shared_zeros=matched_zero,
        within_001=sum(abs(a - b) <= 0.01 + 1e-9 for a, b in pairs),
        positive_pairs=len(nonzero),
        median_score_over_scaled=median(nonzero) if nonzero else None,
    )


def run():
    peers, source_hash = peer_data()
    series, settings, current_rates, manifest = collect(peers)
    rows = {}
    stats = defaultdict(list)
    for cid, peer in peers.items():
        samples = sorted(series[cid], key=lambda v: v["received_ms"])
        bounds = {k: bracket(samples, peer[k]) for k in ("field_read", "book_read")}
        row = dict(
            slug=settings[cid][-1]["slug"],
            peer=peer,
            observations=samples,
            brackets=bounds,
        )
        row["local_rates_around_field"] = {}
        for listing, rates in (
            ("current", current_rates[cid]),
            ("multi", settings[cid]),
        ):
            rb = bracket(rates, peer["field_read"])
            row["local_rates_around_field"][listing] = {
                side: {k: rates[rb[side]["i"]][k] for k in ("received_ms", "rate")}
                if rb[side]
                else None
                for side in ("before", "after")
            }
            row["local_rates_around_field"][listing]["same_second"] = [
                {k: rates[x["i"]][k] for k in ("received_ms", "rate")}
                for x in rb["same_second"]
            ]
        rows[cid] = row
        stats["peer_one"].append((peer["scaled"], peer["one"]))
        for clock, half in bounds.items():
            for direction in ("before", "after"):
                if half[direction] is None:
                    continue
                s = samples[half[direction]["i"]]
                for label, value in (
                    ("one", s["yes"]["one"] if s["yes"] else None),
                    ("observed", s["observed_competitor"]),
                ):
                    if value is not None:
                        stats[f"{clock}_{direction}_{label}"].append(
                            (peer["scaled"], value)
                        )
    return dict(
        peer_source=PEER,
        peer_sha256=source_hash,
        input_minutes=manifest,
        comparison={k: comparison(v) for k, v in stats.items()},
        markets=rows,
    )


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False, indent=2, allow_nan=False))
