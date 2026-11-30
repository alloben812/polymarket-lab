"""Enumerate NHL match moneylines for the historical five-hour replay."""

import argparse
from datetime import datetime
import json
from pathlib import Path
import re
from urllib.parse import urlencode

from latency.book_gate.preflight import DATASET, HOURS, REVISION, ROOT, Reader
from pmlab.fees import market_rate

GAMMA = "https://gamma-api.polymarket.com"
COVERAGE = (
    "Intersection of pinned sports conditions with the fully paginated Gamma NHL "
    "moneyline list and the season-series match winners. Scheduled starts and "
    "retrospective closes do not filter membership."
)
OUT = Path(__file__).with_name("universe.json")
HOUR_MS = 3_600_000
GAME = re.compile(r"nhl-[a-z0-9]+-[a-z0-9]+-\d{4}-\d{2}-\d{2}$")


def stamp(text):
    if not text:
        return None
    value = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if value.tzinfo is None:
        raise ValueError(f"timestamp without zone: {text}")
    return round(value.timestamp() * 1000)


def pages(reader, params):
    after, seen = None, set()
    while True:
        query = dict(params, limit=100, order="id", ascending="true")
        if after:
            query["after_cursor"] = after
        url = GAMMA + "/markets/keyset?" + urlencode(query)
        data = json.loads(reader.fetch(url, 6_000_000))
        yield data["markets"]
        after = data.get("next_cursor")
        if not after:
            break
        if after in seen or not data["markets"]:
            raise ValueError("invalid Gamma pagination")
        seen.add(after)


def row(raw):
    slug = raw["slug"]
    if not GAME.fullmatch(slug):
        return None
    if raw.get("sportsMarketType") not in (None, "", "moneyline"):
        return None
    events = [ev for ev in raw.get("events", []) if ev["slug"] == slug]
    if len(events) != 1:
        raise ValueError(f"expected one game matching {slug}")
    ev = events[0]
    cid = raw["conditionId"].lower()
    tokens = json.loads(raw["clobTokenIds"])
    if (
        not re.fullmatch(r"0x[0-9a-f]{64}", cid)
        or len(tokens) != 2
        or len(set(tokens)) != 2
        or not all(t.isdecimal() for t in tokens)
    ):
        raise ValueError(f"invalid game identity or tokens for {slug}")
    return dict(
        condition_id=cid,
        tokens=tokens,
        market_id=str(raw["id"]),
        game_id=str(ev.get("gameId") or ev["id"]),
        event=slug,
        slug=slug,
        qualifying=True,
        fee_rate=market_rate(raw),
        delay_s=raw.get("secondsDelay"),
        start_ms=stamp(raw.get("gameStartTime") or ev.get("startTime")),
        created_ms=stamp(raw["createdAt"]),
        closed_ms=stamp(raw.get("closedTime")),
    )


def could_trade(market, hour):
    left = stamp(hour + ":00:00Z")
    # The endDate for a sports market is often its scheduled start, long before its close.
    return market["created_ms"] < left + HOUR_MS and (
        market["closed_ms"] is None or market["closed_ms"] >= left
    )


def archive_members(hour, reader):
    """Use the manifest-bound market index, or inspect only the lean condition column."""
    import pyarrow.compute as pc
    from latency.book_gate.one_market import MANIFEST, Remote

    desc = next(
        x for x in json.loads(MANIFEST.read_text())["hours"] if x["hour"] == hour
    )
    folder = hour[:10] + "/" + hour[11:]
    base = ROOT + "/" + folder + "/"
    tree = json.loads(
        reader.fetch(
            f"https://huggingface.co/api/datasets/{DATASET}/tree/{REVISION}/v3.1/{folder}",
            2_000_000,
        )
    )
    objects = {f["path"].split("/")[-1]: f for f in tree}
    name = hour + ".x_market_index." + desc["generation"][:8] + ".parquet"
    result = set()
    groups = 0
    if name in objects:
        remote = Remote(reader, base + name, objects[name]["size"])
        meta = remote.meta.metadata
        if json.loads(meta[b"manifest_sha256"]) == desc["manifest_sha256"]:
            for i in range(remote.meta.num_row_groups):
                data = remote.group(i, ["market", "category"])
                result.update(
                    data.filter(pc.equal(data["category"], "sports"))[
                        "market"
                    ].to_pylist()
                )
                groups += 1
            return result, dict(
                method="pinned_index", groups=groups, sports_conditions=len(result)
            )
    for f in desc["files"]:
        if f["role"] != "lean":
            continue
        info = objects[f["file"]]
        if info["size"] != f["size"] or info["lfs"]["oid"] != f["sha256"]:
            raise ValueError("sports file differs from pinned manifest")
        remote = Remote(reader, base + f["file"], f["size"])
        for i in range(remote.meta.num_row_groups):
            data = remote.group(i, ["market"])
            result.update(pc.unique(data["market"]).to_pylist())
            groups += 1
    return result, dict(
        method="pinned_lean_condition_column",
        groups=groups,
        sports_conditions=len(result),
    )


def season_events(reader):
    """Check the league's season series independently of the market type and NHL tag."""
    league = [
        s
        for s in json.loads(reader.fetch(GAMMA + "/sports", 1_000_000))
        if s["sport"] == "nhl"
    ]
    if len(league) != 1:
        raise ValueError("expected one NHL league")
    series = str(league[0]["series"])
    summaries, games = {}, {}
    for closed in ("true", "false"):
        params = dict(
            series_id=series,
            closed=closed,
            end_date_min="2026-09-01T00:00:00Z",
            order="id",
            ascending="true",
            limit=15,
        )
        visited = set()
        summaries[closed] = dict(pages=0, events=0)
        while True:
            result = json.loads(
                reader.fetch(GAMMA + "/events/keyset?" + urlencode(params), 12_000_000)
            )
            summaries[closed]["pages"] += 1
            summaries[closed]["events"] += len(result["events"])
            for ev in result["events"]:
                if not any(str(e["id"]) == series for e in ev["series"]):
                    raise ValueError("Gamma did not restrict the NHL series")
                for raw in ev["markets"]:
                    if raw["slug"] != ev["slug"] or not GAME.fullmatch(raw["slug"]):
                        continue
                    parsed = row(dict(raw, events=[ev]))
                    if parsed:
                        games[parsed["condition_id"]] = parsed
            cursor = result.get("next_cursor")
            if not cursor:
                break
            if cursor in visited or not result["events"]:
                raise ValueError("repeated or empty series page")
            visited.add(cursor)
            params["after_cursor"] = cursor
    return games, dict(
        series_id=series,
        season_dates_from="2026-09-01",
        queries=summaries,
        distinct_winner_markets=len(games),
    )


def collect(reader):
    observed, evidence = {}, {}
    for hour in HOURS:
        observed[hour], evidence[hour] = archive_members(hour, reader)
        print(hour, evidence[hour], flush=True)
    union = set().union(*observed.values())
    tag = json.loads(reader.fetch(GAMMA + "/tags/slug/nhl", 100_000))
    if tag["slug"] != "nhl":
        raise ValueError("unexpected league tag")
    rows, stats = {}, {}
    for closed in ("true", "false"):
        args = dict(tag_id=tag["id"], sports_market_types="moneyline", closed=closed)
        stats[closed] = dict(pages=0, listed=0)
        for items in pages(reader, args):
            stats[closed]["pages"] += 1
            stats[closed]["listed"] += len(items)
            for m in items:
                if bytes.fromhex(m["conditionId"][2:]) not in union:
                    continue
                selected = row(m)
                if selected is None:
                    continue
                cid = selected["condition_id"]
                if cid in rows and rows[cid] != selected:
                    raise ValueError(f"conflicting duplicated condition {cid}")
                rows[cid] = selected
    season, season_evidence = season_events(reader)
    additional = []
    for cid, m in season.items():
        if bytes.fromhex(cid[2:]) not in union:
            continue
        if cid not in rows:
            additional.append(cid)
        if cid in rows and rows[cid] != m:
            raise ValueError(f"series and tagged market metadata differ for {cid}")
        rows[cid] = m
    season_evidence["added_conditions"] = sorted(additional)
    by_hour = {
        h: sorted(cid for cid in rows if bytes.fromhex(cid[2:]) in observed[h])
        for h in HOURS
    }
    for h in HOURS:
        evidence[h]["outside_gamma_lifetime"] = [
            cid for cid in by_hour[h] if not could_trade(rows[cid], h)
        ]
    return dict(
        tag_id=tag["id"],
        gamma_endpoint=GAMMA + "/markets/keyset",
        queries=stats,
        archive_revision=REVISION,
        coverage=COVERAGE,
        season_crosscheck=season_evidence,
        evidence=evidence,
        archive_hours=by_hour,
        hours=by_hour,
        markets=dict(sorted(rows.items())),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUT)
    path = parser.parse_args().output
    data = collect(Reader())
    tmp = path.with_suffix(".tmp")
    tmp.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    )
    tmp.replace(path)
    print(
        "markets",
        len(data["markets"]),
        "per_hour",
        {h: len(v) for h, v in data["hours"].items()},
        data["queries"],
    )
