"""Reproduce the Beijing 8°C observation and quote/print clocks using the saved 4.4 streams."""

from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal
import gzip
from hashlib import sha256
import json
from pathlib import Path

from latency.sources.first_reaction import Tape

ROOT = Path(__file__).resolve().parents[2] / "data/sources"
CHUNK = "1796097488701"
SLUG = "highest-temperature-in-beijing-on-december-1-2026-8c"


def utc(ms):
    return datetime.fromtimestamp(ms / 1000, UTC).isoformat(timespec="milliseconds")


def main():
    chunk = ROOT / CHUNK
    reduced = json.loads((ROOT / "reduced" / (CHUNK + ".json")).read_bytes())
    for name, expected in (
        ("manifest.json", reduced["manifest_sha256"]),
        *reduced["files"].items(),
    ):
        if sha256((chunk / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"fingerprint differs for {name}")
    manifest = json.loads((chunk / "manifest.json").read_bytes())
    (m,) = [item for item in manifest["markets"] if item["slug"] == SLUG]
    (fact,) = [r for r in reduced["facts"] if r["condition_id"] == m["condition_id"]]
    with gzip.open(chunk / "metar.jsonl.gz", "rt") as stream:
        metar = [json.loads(line) for line in stream]
    (event,) = [
        r["f"]
        for r in metar
        if r["t"] == "fact" and r["f"]["condition_id"] == m["condition_id"]
    ]
    if any(fact[key] != val for key, val in event.items()):
        raise ValueError("source fact differs from reduced copy")
    raw_rules = m["rules"].encode()
    if (
        sha256(raw_rules).hexdigest() != m["rules_sha256"]
        or fact["token"] != m["tokens"]["No"]
    ):
        raise ValueError("rule or token binding differs")
    legs = {tok: leg for leg, tok in m["tokens"].items()}
    tape = Tape(legs)
    prints = []
    last_no_snapshot = None
    gaps = []
    counts = {side: Counter() for side in legs.values()}
    with gzip.open(chunk / "book.jsonl.gz", "rt") as stream:
        for line in stream:
            row = json.loads(line)
            tape.accept(row)
            if row["t"] in ("gap", "segment"):
                gaps.append([utc(row["ms"]), row["t"]])
            e = row.get("e", {})
            if e.get("asset_id") not in legs:
                continue
            leg = legs[e["asset_id"]]
            counts[leg][e["event_type"]] += 1
            if (
                leg == "No"
                and e["event_type"] == "book"
                and row["ms"] <= fact["received_ms"]
            ):
                bids = [
                    Decimal(x["price"]) for x in e["bids"] if Decimal(x["size"]) > 0
                ]
                asks = [
                    Decimal(x["price"]) for x in e["asks"] if Decimal(x["size"]) > 0
                ]
                last_no_snapshot = [
                    utc(row["ms"]),
                    str(max(bids)) if bids else None,
                    str(min(asks)) if asks else None,
                ]
            if e["event_type"] == "last_trade_price":
                prints.append(
                    [row["ms"], leg, e.get("side"), e.get("price"), e.get("size")]
                )
    direct = m["tokens"]["No"]
    quotes = [(t, top) for t, k, top in tape.rows[direct] if k == "quote"]

    def quote(pair):
        if pair is None:
            return None
        t, top = pair
        return (
            [utc(t), *[str(v) if v is not None else None for v in top]]
            if top
            else [utc(t), None, None]
        )

    for flag, t in (
        ("previous_station_reading", fact["previous_ms"]),
        ("station_observation", fact["source_ms"]),
        ("first_mac_reading", fact["received_ms"]),
    ):
        before = next(((s, q) for s, q in reversed(quotes) if s <= t), None)
        after = next(((s, q) for s, q in quotes if s > t), None)
        recent = [[utc(s), *v] for s, *v in prints if t < s <= t + 60_000]
        first_direct = next((r for r in recent if r[1] == "No"), None)
        print(
            flag,
            utc(t),
            "direct NO bid/ask as of",
            quote(before),
            "next change",
            quote(after),
            "first 60s print",
            recent[:1],
            "first direct",
            first_direct,
        )
    print("latest complete direct NO snapshot before Mac receipt", last_no_snapshot)
    print(
        "last print in segment",
        [utc(prints[-1][0]), *prints[-1][1:]] if prints else None,
    )
    print(
        "wire", gaps, "last confirmed", utc(tape.confirmed), "frames per side", counts
    )
    print(
        "observation",
        event["source_value"],
        "prior high",
        event["prior_daily_high"],
        "quote/trade quality",
        [fact["first_reaction"][k]["quality"] for k in ("quote", "trade")],
    )
    print("same-station crossings before and including this fact")
    for p in sorted((ROOT / "reduced").glob("*.json")):
        if p.stem > CHUNK:
            break
        for f in json.loads(p.read_bytes()).get("facts", []):
            if f["event"] == m["event"] and f["source"] == fact["source"]:
                print(
                    f["key"],
                    f["source_value"],
                    utc(f["source_ms"]),
                    utc(f["received_ms"]),
                    f.get("first_reaction", {}).get("quote", {}).get("quality"),
                )
    print(
        "sha256 manifest",
        reduced["manifest_sha256"],
        "rules",
        m["rules_sha256"],
        "books",
        reduced["files"]["book.jsonl.gz"],
        "metar",
        reduced["files"]["metar.jsonl.gz"],
    )


if __name__ == "__main__":
    main()
