"""Decode only public, pre-mapped facts. Times are Unix milliseconds."""

from datetime import datetime
from decimal import Decimal, ROUND_FLOOR
import re
from zoneinfo import ZoneInfo


def fact(m, side, source_ms, received, key, final, previous_ms=None):
    return {
        "condition_id": m["condition_id"],
        "token": m["tokens"][side],
        "outcome": side,
        "event": m["event"],
        "family": m["family"],
        "independent": m["independent"],
        "source": m["source"],
        "source_ms": source_ms,
        "received_ms": received,
        "previous_ms": previous_ms,
        "key": key,
        "final": final,
    }


def team_side(label, sides):
    label = str(label or "").casefold().strip()
    result = [
        x for x in sides if label == x.casefold() or label.endswith(" " + x.casefold())
    ]
    return result[0] if len(result) == 1 else None


def sports_facts(obj, received, markets, previous):
    game = str(obj.get("gameId", ""))
    if game not in markets:
        return []
    match = re.fullmatch(r"(\d+)\s*-\s*(\d+)", str(obj.get("score", "")))
    if not match:
        return []
    score = tuple(map(int, match.groups()))
    old = previous.get(game)
    previous[game] = (score, bool(obj.get("ended")), received)
    if not old or old[1] or not obj.get("live") and not obj.get("ended"):
        return []
    terminal = bool(obj.get("ended")) and str(obj.get("status", "")).lower() in {
        "final",
        "f/ot",
        "f/so",
        "finished",
    }
    adds = [i for i in (0, 1) if score[i] > old[0][i] and score[1 - i] == old[0][1 - i]]
    if terminal and score[0] != score[1]:
        which = int(score[1] > score[0])
    elif not terminal and len(adds) == 1:
        which = adds[0]
    else:
        return []
    ts = None
    if terminal and obj.get("finishedAt"):
        try:
            t = datetime.fromisoformat(str(obj["finishedAt"]).replace("Z", "+00:00"))
            if t.utcoffset() is not None:
                ts = int(t.timestamp() * 1000)
        except ValueError:
            pass
    out = []
    for m in markets[game]:
        if "target_team" in m:
            mapped = [
                team_side(obj.get(k), m["teams"]) for k in ("homeTeam", "awayTeam")
            ]
            if None in mapped or len(set(mapped)) != 2:
                continue
            if terminal and str(obj.get("period", "")).upper() != "FT":
                continue
            side = "Yes" if mapped[which] == m["target_team"] else "No"
        else:
            side = team_side(obj.get(("homeTeam", "awayTeam")[which]), m["tokens"])
        if side:
            out.append(
                fact(
                    m,
                    side,
                    ts,
                    received,
                    f"{game}/{score}/{terminal}",
                    terminal,
                    old[2],
                )
            )
    return out


def candle_facts(obj, received, markets, previous):
    k = obj.get("data", obj).get("k", {})
    if k.get("x") is not True or k.get("i") != "1m" or not isinstance(k.get("T"), int):
        return []
    symbol = k["s"]
    close = k["T"] + 1
    old = previous.get(symbol)
    price = Decimal(k["c"])
    if old and old[0] >= close:
        return []
    previous[symbol] = (close, price, received)
    if not old or old[0] != close - 60000:
        return []
    out = []
    for m in markets.get(symbol, []):
        if close != m["end_ms"]:
            continue
        limit = Decimal(m["threshold"])
        side = "Yes" if price > limit else "No"
        out.append(
            dict(
                fact(m, side, close, received, f"{symbol}/{close}", True, old[2]),
                source_value=str(price),
                prior_value=str(old[1]),
            )
        )
    return out


def metar_value(obj):
    raw = str(obj.get("rawOb", ""))
    if raw.startswith("SPECI ") or obj.get("metarType") == "SPECI":
        return
    remark = re.search(r"\bT([01])(\d{3})[01]\d{3}\b", raw.partition(" RMK ")[2])
    if remark:
        value = Decimal(remark[2]) / 10 * (-1 if remark[1] == "1" else 1)
    else:
        grp = re.search(
            r"\s(M?\d{2})/(?:M?\d{2}|//)(?:\s|$)", raw.partition(" RMK ")[0]
        )
        if not grp:
            return
        value = Decimal(grp[1].replace("M", "-"))
    return int((value + Decimal(".5")).to_integral_value(rounding=ROUND_FLOOR))


def weather_facts(obj, received, markets, previous):
    station = obj.get("icaoId")
    if station not in markets:
        return []
    stamp = obj.get("obsTime")
    value = metar_value(obj)
    if value is None or type(stamp) is not int:
        return []
    out = []
    for m in markets[station]:
        day = datetime.fromtimestamp(stamp, ZoneInfo(m["zone"])).date().isoformat()
        if day != m["local_day"]:
            continue
        key = m["condition_id"]
        old = previous.get(key)
        if old and stamp <= old[0]:
            continue
        high = max(value, old[1]) if old else value
        previous[key] = (stamp, high, received)
        # Only a crossed, irreversible boundary, never a provisional daily maximum as winner.
        threshold = m["threshold"]
        crossing = high >= threshold if m["op"] == "or above" else high > threshold
        prior = old and (
            old[1] >= threshold if m["op"] == "or above" else old[1] > threshold
        )
        if old and crossing and not prior:
            out.append(
                fact(
                    m,
                    "Yes" if m["op"] == "or above" else "No",
                    stamp * 1000,
                    received,
                    f"{station}/{m['local_day']}/{threshold}/{m['op']}",
                    True,
                    old[2],
                )
            )
            out[-1].update(
                source_value=value, prior_daily_high=old[1], moment=f"{station}/{stamp}"
            )
    return out
