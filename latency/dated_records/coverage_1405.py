"""Reconcile independent receive streams during the December 1 postgame gap."""

from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
from pathlib import Path

from latency.postgame.capture import read_segment
from latency.sources.reports.ankara_1c_check import inspect
from .annual_coverage import CATALOG, digest, stamp
from .annual_signals import universe
from .recorder import entries, replay
from .spotify_gap_0832 import HOME, TWO_DAYS, audit_session

DATA = HOME.parent.parent
POSTGAME = ("01796133930004143000", "01796133999716507000")
DATED = "01796133900014832000"
SOURCE = "1796133878219"
XTRACKER = ("1796132598718", "1796133242931")
START_SESSION = "01796128919860339000"


def wire_summary(times):
    gap, start, end = max((b - a, a, b) for a, b in zip(times, times[1:]))
    return dict(
        rows=len(times),
        first=stamp(times[0]),
        last=stamp(times[-1]),
        longest_ns=gap,
        longest_from=stamp(start),
        longest_to=stamp(end),
    )


def source_rows(source, feed):
    with gzip.open(DATA / "sources" / source / (feed + ".jsonl.gz"), "rb") as stream:
        for raw in stream:
            yield json.loads(raw), raw


def xtracker():
    readings = []
    gaps = []
    for source in XTRACKER:
        events = defaultdict(list)
        for item, _ in source_rows(source, "xtracker"):
            if item["t"] == "gap":
                gaps.append([stamp(item["ms"] * 10**6), item["reason"]])
            else:
                events[item["event"]].append(item)
        readings.append(events)
    if readings[0].keys() != readings[1].keys():
        raise ValueError("counter set changed")
    result = {}
    for event in sorted(readings[0]):
        a, b = readings[0][event][-1], readings[1][event][0]
        result[event] = dict(
            left=stamp(a["ms"] * 10**6),
            right=stamp(b["ms"] * 10**6),
            elapsed_ms=b["ms"] - a["ms"],
            counts=[a["total"], b["total"]],
            complete=[a["counter_complete"], b["counter_complete"]],
        )
    return dict(errors=gaps, boundaries=result)


def spotify_at(report, scope, time):
    live = {}
    for cid, first in report.first_yes.items():
        if (
            cid not in scope
            or first > time
            or report.open_losses.get(cid, time + 1) <= time
        ):
            continue
        last_seed = first
        for loss, restored in report.losses.get(cid, ()):
            if loss <= time < restored:
                break
            if restored <= time:
                last_seed = restored
        else:
            live[cid] = last_seed
    return {
        role: dict(
            valid=len(group),
            first_48h=stamp(min(group) + TWO_DAYS),
            all_48h=stamp(max(group) + TWO_DAYS),
        )
        for role in ("headline", "side")
        if (group := [seed for cid, seed in live.items() if scope[cid]["role"] == role])
    }


def receipt():
    post = [DATA / "postgame/segments" / (s + ".jsonl.zst") for s in POSTGAME]
    before, after = [
        [
            r
            for r in read_segment(p)
            if not r.get("condition_id") and r["kind"] in ("gap", "connected")
        ]
        for p in post
    ]
    (gap,) = before
    (connection,) = after
    left, right = gap["since_ns"], connection["until_ns"]
    if gap["reason"] != "receipt_clock_or_silence" or connection["since_ns"] != left:
        raise ValueError("paired global reset not found")

    # Only the market/heartbeat prefix through the right boundary is needed.
    times, kinds = [], Counter()
    market_proof = sha256()
    for r, raw in source_rows(SOURCE, "book"):
        t = r["ms"] * 10**6
        if t > right:
            break
        if t >= left:
            market_proof.update(raw)
            kinds[r["t"]] += 1
            if r["t"] in ("market", "heartbeat"):
                times.append(t)

    feed_activity = {}
    for feed in ("metar", "sports", "usgs", "xtracker"):
        hits = [
            r for r, _ in source_rows(SOURCE, feed) if left <= r["ms"] * 10**6 <= right
        ]
        feed_activity[feed] = dict(
            kinds=dict(Counter(r["t"] for r in hits)),
            first=stamp(hits[0]["ms"] * 10**6) if hits else None,
            last=stamp(hits[-1]["ms"] * 10**6) if hits else None,
            sha256=digest(DATA / "sources" / SOURCE / (feed + ".jsonl.gz")),
        )
    (fact,) = [
        r["f"]
        for r, _ in source_rows(SOURCE, "xtracker")
        if r["t"] == "fact" and left <= r["ms"] * 10**6 <= right
    ]
    reduced = json.loads((DATA / "sources/reduced" / (SOURCE + ".json")).read_bytes())
    manifest = json.loads((DATA / "sources" / SOURCE / "manifest.json").read_bytes())
    (market,) = [
        m for m in manifest["markets"] if m["condition_id"] == fact["condition_id"]
    ]
    if market["tokens"][fact["outcome"]] != fact["token"]:
        raise ValueError("counter outcome binding mismatch")
    _, books = inspect(
        SOURCE,
        {"previous_read": fact["previous_ms"], "read": fact["received_ms"]},
        slug=market["slug"],
    )
    (details,) = [r for r in reduced["facts"] if r["key"] == fact["key"]]
    feed_activity["xtracker"].update(
        fact=fact,
        market=market["slug"],
        quote_at_reads=books["observed"],
        prints=books["prints"],
        first_reaction=details["first_reaction"],
        wire_order_reversals_ms=books["file_order_reversals"],
        evidence_sha256=books["sha256"],
    )
    files = [
        p
        for p in sorted((HOME / "segments").glob("*.jsonl.zst"))
        if START_SESSION <= p.name.split(".")[0] <= DATED
    ]
    wire, families = [], Counter()
    for k, t, _, msg in entries(files[-1]):
        if k == "header":
            u = universe(HOME, msg)
            session = msg["session"]
        if left <= t <= right and k in ("frame", "heartbeat"):
            wire.append(t)
            if k == "frame":
                families.update({u.studies[row[1]] for row in msg})
    if session != int(START_SESSION):
        raise ValueError("dated session changed")

    catalog = json.loads(gzip.decompress(CATALOG.read_bytes()))
    scope = {
        m["condition_id"]: m
        for m in catalog["markets"]
        if m["family"] == "spotify_wrapped"
    }
    clm = Path(__file__).with_name("seattle-clm-1131-20261201.json")
    legs = json.loads(clm.read_bytes())["sources"]
    sea_scope = {
        r["condition_id"]: dict(
            tokens=[r["yes_token"], r["no_token"]], outcomes=["Yes", "No"]
        )
        for r in legs.values()
    }
    report = audit_session([p.name.split(".")[0] for p in files], scope | sea_scope)
    interrupted = {
        scope[cid]["slug"]: [
            (stamp(a), stamp(b), b - a) for a, b in spans if a <= right and b >= left
        ]
        for cid, spans in report.losses.items()
        if cid in scope and any(a <= right and b >= left for a, b in spans)
    }
    if report.confirmed < right or any(t < right for t in report.open_losses.values()):
        raise ValueError("incomplete right-hand Spotify evidence")

    sea_out = {}
    for name, r in legs.items():
        cid = r["condition_id"]
        if (
            cid not in report.first_yes
            or report.first_yes[cid] > left
            or report.open_losses.get(cid, right + 1) <= right
            or any(a <= right and b >= left for a, b in report.losses.get(cid, []))
        ):
            raise ValueError("missing direct Seattle depth within comparison")
        books = [replay(HOME, r["yes_token"], t) for t in (left, right)]
        if any(b["state"] != "observed" or b["mirror"] for b in books):
            raise ValueError("missing direct Seattle depth at boundary")
        sea_out[name] = [b["asks"][:1] for b in books]

    signature = "".join(p.name + " " + digest(p) + "\n" for p in files)
    return dict(
        input_sha256={p.name: digest(p) for p in [*post, CATALOG, clm]},
        xtracker_sha256={
            s: digest(DATA / "sources" / s / "xtracker.jsonl.gz") for s in XTRACKER
        },
        dated_ordered_files_sha256=sha256(signature.encode()).hexdigest(),
        dated_files=len(files),
        postgame=dict(
            left=stamp(left),
            detected=stamp(gap["detected_ns"]),
            right=stamp(right),
            elapsed_ns=right - left,
        ),
        other_source_activity=feed_activity,
        source_market=dict(
            **wire_summary(times), kinds=kinds, raw_rows_sha256=market_proof.hexdigest()
        ),
        dated_market=dict(
            **wire_summary(wire), study_frames=families, session=stamp(session)
        ),
        spotify=dict(
            before=spotify_at(report, scope, left),
            after=spotify_at(report, scope, right),
            losses=interrupted,
        ),
        seattle_direct_asks=sea_out,
        xtracker=xtracker(),
    )


if __name__ == "__main__":
    print(
        json.dumps(receipt(), indent=2, ensure_ascii=False, sort_keys=True, default=str)
    )
