"""Verify the EHAM temperature crossing and observed direct books around its receipt."""

from datetime import datetime
import json
from zoneinfo import ZoneInfo

from latency.clock_quality import ClockSeries, bound
from latency.sources.analyze import read_feed
from .ankara_1c_check import digest, inspect
from .beijing_8c_check import ROOT, utc

CHUNKS = ("1796121590533", "1796122221021", "1796122852552")
EVENT = "highest-temperature-in-amsterdam-on-december-1-2026"
SLUG = EVENT + "-5c"


def receipt():
    readings = list(read_feed(ROOT / CHUNKS[1] / "metar.jsonl.gz"))
    (f,) = [r["f"] for r in readings if r["t"] == "fact" and r["f"]["event"] == EVENT]
    before, nominal, at = (f[k] for k in ("previous_ms", "source_ms", "received_ms"))
    if not before < nominal < at or (f["prior_daily_high"], f["source_value"]) != (
        5,
        6,
    ):
        raise ValueError("station clocks or daily maximum differ")
    anchors = {
        "previous_read": before,
        "observation": nominal,
        "received": at,
        "plus_60s": at + 60000,
    }
    segments, identities = {}, []
    for name in CHUNKS:
        m, segments[name] = inspect(
            name, anchors if name == CHUNKS[1] else {}, SLUG, include_quotes=True
        )
        identities.append(
            {
                k: m.get(k)
                for k in (
                    "condition_id",
                    "tokens",
                    "station",
                    "local_day",
                    "zone",
                    "source",
                    "rules_sha256",
                    "threshold",
                    "op",
                    "delay_s",
                )
            }
        )
    market = identities[1]
    local = datetime.fromtimestamp(nominal / 1000, ZoneInfo(market["zone"]))
    if not (
        all(other == market for other in identities)
        and market["station"] == "EHAM"
        and str(local.date()) == market["local_day"]
        and market["op"] == "exact"
        and market["threshold"] == 5
        and f["independent"]
        and f["final"]
        and f["source"] == market["source"]
        and f["outcome"] == "No"
        and f["token"] == market["tokens"]["No"]
        and f["condition_id"] == market["condition_id"]
    ):
        raise ValueError("station fact and market binding disagree")
    reports = sorted(
        p
        for p in (ROOT / "reduced").glob("*.json")
        if p.stem.isdigit() and p.stem <= CHUNKS[-1]
    )
    (reduced,) = [
        r
        for p in reports
        for r in json.loads(p.read_bytes())["facts"]
        if r["event"] == EVENT
    ]
    if any(reduced.get(k) != v for k, v in f.items()):
        raise ValueError(
            "first city fact in reductions differs from captured METAR fact"
        )
    results = {
        k: reduced[k]
        for k in (
            "quality",
            "poll_interval_ms",
            "first_reaction",
            "missing_inputs",
            "paper",
            "receipt_baseline_diagnostic",
        )
    }
    polls = [
        {"sent": utc(r["sent"]), "received": utc(r["ms"]), "reports": r["reports"]}
        for r in readings
        if r["t"] == "poll" and before <= r["ms"] <= at
    ]
    spans = [(segments[s]["first_frame"], segments[s]["last_frame"]) for s in CHUNKS]
    if not (
        spans[0][1]
        < before
        < spans[1][0]
        < nominal
        < at
        < at + 60000
        <= spans[1][1]
        < spans[2][0]
    ):
        raise ValueError(
            "unexpected capture coverage around the previous reading or reaction minute"
        )
    clock_files = [ROOT.parent / "mac-clock" / f"{i}.json" for i in (2993537, 2993538)]
    clock = [json.loads(p.read_bytes()) for p in clock_files]
    return dict(
        market=market,
        source_fact=f,
        observation_local=local.isoformat(),
        elapsed_observation_to_receipt_ms=at - nominal,
        prior_read_to_receipt_ms=at - before,
        general_metar_polls=polls,
        closed_reductions=len(reports),
        registered_source_moments_in_city_day=1,
        first_reaction=results,
        gap_between_chunks_ms=[
            later[0] - earlier[1] for earlier, later in zip(spans, spans[1:])
        ],
        utc_within_20ms=ClockSeries(clock).classify(before, at),
        clock_checks=[
            dict(
                file=p.name,
                sha256=digest(p),
                end_utc=utc(v["end_ms"]),
                bound_ms=round(bound(v), 3),
            )
            for p, v in zip(clock_files, clock, strict=True)
        ],
        chunks=segments,
    )


if __name__ == "__main__":
    print(json.dumps(receipt(), default=str, indent=2, sort_keys=True))
