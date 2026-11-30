"""Public USGS week feed for the dated, revision-sensitive counting market."""

from datetime import datetime, timezone
import re
import time
from urllib.error import HTTPError
from latency.sources.feeds import fact

SLUG = "how-many-5pt5-or-above-earthquakes-worldwide-november-30-december-6"
BASE = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/4.5_week.geojson"
START = int(datetime(2026, 11, 30, tzinfo=timezone.utc).timestamp() * 1000)
END = START + 7 * 86400_000


def bind(e, m, base):
    desc = base["rules"]
    if (
        e["slug"] != SLUG
        or set(base["tokens"]) != {"Yes", "No"}
        or not all(
            s in desc
            for s in (
                "5.5 or higher",
                "November 30, 2026, 12:00 AM UTC",
                "December 6, 2026, 11:59 PM UTC",
                "United States Geological Survey",
                "revisions",
            )
        )
    ):
        return
    label = m.get("groupItemTitle", "")
    match = re.fullmatch(r"(≤|more than )?(\d+)", label)
    if not match:
        return
    n = int(match[2])
    return dict(
        base,
        kind="usgs",
        family="earthquake-count",
        source="USGS Earthquake Hazards Program",
        independent=True,
        scheduled_ms=END,
        upper=None if match[1] == "more than " else n,
        lower=n + 1 if match[1] == "more than " else 0 if match[1] == "≤" else n,
    )


def snapshot(raw):
    if raw.get("type") != "FeatureCollection" or not isinstance(
        raw.get("features"), list
    ):
        raise ValueError("USGS schema")
    ids = {}
    for entry in raw["features"]:
        prop = entry["properties"]
        if prop.get("type") != "earthquake" or not START <= prop["time"] < END:
            continue
        if prop.get("mag") is not None and prop["mag"] >= 5.5:
            ids[entry["id"]] = (prop["time"], prop["updated"])
    return ids


def transition(markets, old, new, before, after):
    if len(new) <= len(old) or not old.keys() <= new.keys():
        return []
    added = new.keys() - old.keys()
    if len(added) != 1:
        return []
    event = next(iter(added))
    origin, updated = new[event]
    out = []
    for m in markets:
        lo, hi = m["lower"], m["upper"]
        if hi is not None and len(old) <= hi < len(new):
            side = "No"
        elif hi is None and len(old) < lo <= len(new):
            side = "Yes"
        else:
            continue
        out.append(
            dict(
                fact(m, side, updated, after, f"{event}/{updated}", False, before),
                source_value=len(new),
                prior_value=len(old),
                origin_ms=origin,
                provisional=True,
            )
        )
    return out


def record(markets, emit, end):
    from latency.sources.watcher import fetch, persist, ms, DATA, until

    selected = [m for m in markets if m["kind"] == "usgs"]
    if not selected or (DATA / "usgs.refused").exists():
        return
    old = before = None
    while time.time() < end:
        sent = ms()
        try:
            raw = fetch(BASE)
            after = ms()
            new = snapshot(raw)
            if old is not None:
                for f in transition(selected, old, new, before, after):
                    emit({"t": "fact", "feed": "usgs", "ms": after, "f": f})
            emit(
                {
                    "t": "poll",
                    "feed": "usgs",
                    "ms": after,
                    "sent": sent,
                    "count": len(new),
                    "generated": raw.get("metadata", {}).get("generated"),
                }
            )
            old, before = new, after
        except (ValueError, OSError, KeyError, TypeError) as e:
            code = e.code if isinstance(e, HTTPError) else None
            old = None
            emit({"t": "gap", "feed": "usgs", "ms": ms(), "code": code})
            if code in (403, 429, 451):
                persist(DATA / "usgs.refused", {"ms": ms(), "code": code})
                return
        until(min(end, time.time() + 61))
