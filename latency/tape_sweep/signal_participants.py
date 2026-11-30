"""Describe aggregated purchases after causal jumps using anonymous, family-local ranks."""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import math
from bisect import bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from . import fetch, full_store, uncapped

HERE = Path(__file__).resolve().parent
STAGE = fetch.DATA / "signal-participants"
PRIZE = HERE / "signal_prize_manifest.json"
EVENTS = fetch.DATA / "signal-buyers/events.jsonl.gz"
TABLE = HERE / "signal_prize_table.jsonl.gz"


@dataclass
class Buyer:
    prints: int = 0
    settled: int = 0
    won: int = 0
    measured_600: int = 0
    events: int = 0
    last_event: tuple | None = None
    stake: float = 0
    settled_stake: float = 0
    fees_settled: float = 0
    pnl: float = 0
    pnl_600: float = 0
    delays: Counter = field(default_factory=Counter)


def median_delay(delays):
    n = sum(delays.values())
    if n == 0:
        return None
    positions = [(n - 1) // 2, n // 2]
    selected = []
    seen = 0
    for seconds, count in sorted(delays.items()):
        selected.extend(
            seconds for target in positions if seen <= target < seen + count
        )
        seen += count
    return sum(selected) / 2


def record_market(buyers, events, rows):
    """Count each print once, including at an exactly shared 600-second boundary."""
    ts = [r[0] for r in rows]
    handled = 0
    overlap = 0
    for k, e in enumerate(events):
        idx, t0 = e["i"], e["t0"]
        if idx >= len(rows) or ts[idx] != t0 or (k and idx <= events[k - 1]["i"]):
            raise ValueError("event index does not match the verified tape")
        anchor = rows[idx]
        implied = anchor[3] if anchor[2] == 0 else 1 - anchor[3]
        if not math.isclose(implied, e["anchor_price0"], abs_tol=1e-12, rel_tol=0):
            raise ValueError("wrong tape order within the anchor second")
        end = bisect_right(ts, t0 + 600, lo=idx)
        if k + 1 < len(events):
            next_idx = events[k + 1]["i"]
            if events[k + 1]["t0"] - t0 < 600:
                raise ValueError("unexpected cooldown")
            if next_idx < end:
                overlap += end - next_idx
                end = next_idx
        key = (e["cid"], t0)
        payout0, price0, rate = e["res"], e["P10"], e["rate"]
        for t, buy, token, price, size, label in rows[idx:end]:
            # SELL outcome A has the incremental exposure of BUY outcome B at its complement price.
            side = token if buy else 1 - token
            q = price if buy else 1 - price
            if (
                token not in (0, 1)
                or buy not in (0, 1)
                or not isinstance(label, str)
                or len(label) != 16
            ):
                raise ValueError("invalid compact trade")
            b = buyers[label]
            if b.last_event != key:
                b.events += 1
                b.last_event = key
            b.prints += 1
            b.stake += q * size
            b.delays[t - t0] += 1
            fee = size * rate * q * (1 - q)
            if payout0 is not None:
                if payout0 not in (0, 1):
                    raise ValueError("nonbinary settlement")
                payout = payout0 if side == 0 else 1 - payout0
                b.settled += 1
                b.won += int(payout)
                b.settled_stake += q * size
                b.fees_settled += fee
                b.pnl += size * (payout - q) - fee
            if price0 is not None:
                value = price0 if side == 0 else 1 - price0
                b.measured_600 += 1
                b.pnl_600 += size * (value - q) - fee
            handled += 1
    return handled, overlap


def public_top(buyers):
    # Stable final ties follow first chronological occurrence in (market rank, condition ID).
    ranked = sorted(
        (v for v in buyers.values() if v.settled),
        key=lambda v: (-v.pnl, -v.settled, -v.events),
    )
    return [
        dict(
            alias=f"Участник {i:02d}",
            events=b.events,
            prints=b.prints,
            first_five_second_prints=sum(
                n for delay, n in b.delays.items() if delay < 5
            ),
            median_delay_s=median_delay(b.delays),
            settled_prints=b.settled,
            winning_prints=b.won,
            fraction_buying_winner=b.won / b.settled,
            unresolved_prints=b.prints - b.settled,
            gross_purchase_usd=round(b.stake, 2),
            settled_purchase_usd=round(b.settled_stake, 2),
            fees_on_settled_purchases_usd=round(b.fees_settled, 2),
            pnl_at_settlement_usd=round(b.pnl, 2),
            marked_600s_prints=b.measured_600,
            pnl_at_600s_usd=round(b.pnl_600, 2) if b.measured_600 else None,
        )
        for i, b in enumerate(ranked[:10], 1)
    ]


def inputs():
    manifest = json.loads(PRIZE.read_bytes())
    if (
        manifest["families"] != 82
        or manifest["markets"] != 12300
        or manifest["events"] <= 0
    ):
        raise ValueError("part 1 not complete")
    event_bytes = EVENTS.read_bytes()
    table_bytes = TABLE.read_bytes()
    if (
        hashlib.sha256(event_bytes).hexdigest() != manifest["events_sha256"]
        or hashlib.sha256(table_bytes).hexdigest() != manifest["sha256"][TABLE.name]
    ):
        raise ValueError("part 1 input changed")
    if manifest["top10_sample"] == [] or len(set(manifest["top10_sample"])) != 10:
        raise ValueError("expected ten families")
    with gzip.open(io.BytesIO(table_bytes), "rt") as fh:
        selected = []
        for line in fh:
            r = json.loads(line)
            if (r["buyer"], r["delay_s"], r["budget_usd"], r["mark"], r["part"]) == (
                "C2",
                5,
                50,
                "settlement",
                "all",
            ):
                selected.append(r)
    if len(selected) != 82:
        raise ValueError("part 1 ranking slice missing")
    ordered = sorted(
        selected,
        key=lambda x: (
            -(x["sample_usd_week"] if x["sample_usd_week"] is not None else -math.inf),
            x["family"],
        ),
    )
    families = [x["family"] for x in ordered[:10]]
    if families != manifest["top10_sample"]:
        raise ValueError("family ranking differs from sealed manifest")
    grouped = defaultdict(list)
    with gzip.open(io.BytesIO(event_bytes), "rt") as fh:
        count = 0
        for line in fh:
            e = json.loads(line)
            count += 1
            if e["fam"] in families:
                grouped[e["fam"], e["rank"], e["cid"]].append(e)
        if count != manifest["events"]:
            raise ValueError("anchor roster mismatch")
    return manifest, families, grouped


def status(phase, **values):
    STAGE.mkdir(parents=True, exist_ok=True)
    fetch.atomic_json(
        STAGE / "status.json",
        dict(
            phase=phase,
            updated_utc=datetime.now(UTC).isoformat(timespec="seconds"),
            **values,
        ),
    )


def calculate():
    status("checking_inputs")
    manifest, families, grouped = inputs()
    totals = Counter()
    results = {}
    goal = len(grouped)
    with full_store.open_readonly() as db:
        full_store.require_complete(db)
        for fam in families:
            buyers = defaultdict(Buyer)
            audit = Counter()
            for (_, rank, cid), events in sorted(
                (k, v) for k, v in grouped.items() if k[0] == fam
            ):
                uncapped.protected()
                rows = []
                for page in full_store.market_pages(db, cid):
                    rows.extend(page)
                # Input pages are newest-first with a fixed provider order inside each second.
                rows.reverse()
                if any(a[0] > b[0] for a, b in zip(rows, rows[1:])):
                    raise ValueError("tape ordering mismatch")
                handled, overlap = record_market(buyers, events, rows)
                audit.update(
                    markets=1,
                    tape_rows=len(rows),
                    events=len(events),
                    attributed_prints=handled,
                    boundary_duplicates_avoided=overlap,
                )
                totals.update(
                    markets=1,
                    tape_rows=len(rows),
                    events=len(events),
                    attributed_prints=handled,
                )
                if totals["markets"] % 25 == 0:
                    status(
                        "reading",
                        family=fam,
                        families_done=len(results),
                        markets_total=goal,
                        **totals,
                    )
            ranked = public_top(buyers)
            if sum(v.prints for v in buyers.values()) != audit["attributed_prints"]:
                raise ValueError("missing attribution")
            audit.update(
                pseudonymous_groups=len(buyers),
                eligible_groups=sum(v.settled > 0 for v in buyers.values()),
                settled_prints=sum(v.settled for v in buyers.values()),
                unresolved_prints=sum(v.prints - v.settled for v in buyers.values()),
            )
            results[fam] = dict(**audit, participants=ranked)
    return dict(
        selection="C2; 5 seconds plus matching delay; 50 USD; settlement; observed sample USD/week; both registered halves",
        valuation="Actual prints of either economic side from the event anchor through +600s, including the anchor. Sell complement converted to buy. Ranking by all net incremental settlement P&L, in USD over 90 days. Unresolved prints excluded from P&L and winner fraction.",
        privacy="Family-local ordinal aliases only. One input group may combine several participants sharing the same eight leading hexadecimal digits; no identity, address, or stable label is exported.",
        events_sha256=manifest["events_sha256"],
        prize_protocol_sha256=manifest["protocol_sha256"],
        participant_family_selection_sha256=manifest["sha256"][TABLE.name],
        top10_sample=families,
        markets_with_events=goal,
        **dict(totals),
        families=results,
    )


def render(r):
    out = [
        "# Кто покупал после скачков",
        "",
        "Десять семейств взяты из основной таблицы пункта 1 по прибыли в наблюдаемой выборке для С2 с заявкой 50 долларов и задержкой 5 секунд плюс задержка площадки. Внутри семейства участники упорядочены по прибыли их фактических покупок с учётом официального исхода и комиссии за 90 дней.",
        "",
        "Учитываются обе стороны, начиная с первого принта скачка и до 600 секунд включительно. Продажа одного исхода учитывается как экономически равная покупка противоположного по дополнительной цене. На общей границе двух событий сделка приписана только одному событию. Точность времени — одна секунда. Часть покупок приходится на первые пять секунд, пока сам сигнал ещё не был подтверждён.",
        "",
        "Доля покупки выигравшей стороны рассчитана по числу сделок с известным исходом. Столбец прибыли описывает наблюдавшиеся сделки в этих интервалах. Позиции до скачка и после интервала неизвестны. Идентичность участников не устанавливалась. Исходные группы формировались по первым восьми шестнадцатеричным символам адреса и могут объединить нескольких участников. Номера в каждом семействе присвоены заново.",
        "",
    ]
    for fam in r["top10_sample"]:
        f = r["families"][fam]
        out.extend(
            [
                f"## {fam}",
                "",
                f"Событий {f['events']}, покупок {f['attributed_prints']}, из них без подтверждённого исхода {f['unresolved_prints']}.",
                "",
                "| Участник | События | Покупки | Медиана от скачка, с | Куплено на выигравшей стороне | Прибыль по исходу, $ |",
                "|---|---:|---:|---:|---:|---:|",
            ]
        )
        for p in f["participants"]:
            out.append(
                f"| {p['alias']} | {p['events']} | {p['prints']} | {p['median_delay_s']:g} | {p['winning_prints']}/{p['settled_prints']} ({p['fraction_buying_winner']:.1%}) | {p['pnl_at_settlement_usd']:.2f} |"
            )
        out.append("")
    out.extend(
        [
            "## Данные и повтор",
            "",
            "Команда из корня проекта:",
            "",
            "```sh",
            "latency/.venv/bin/python -m latency.tape_sweep.signal_participants",
            "```",
            "",
            f"SHA-256 таблицы отбора десяти семейств {r['participant_family_selection_sha256']}. "
            f"SHA-256 списка причинных событий {r['events_sha256']}.",
            "",
        ]
    )
    return "\n".join(out)


def run():
    STAGE.mkdir(parents=True, exist_ok=True)
    import fcntl

    with (STAGE / "run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            result = calculate()
            fetch.atomic_json(HERE / "signal_participants.json", result)
            report = HERE / "signal_participants.md"
            tmp = report.with_suffix(".md.tmp")
            tmp.write_text(render(result))
            tmp.replace(report)
            status(
                "complete",
                families_done=len(result["families"]),
                markets_total=result["markets_with_events"],
                markets=result["markets"],
                events=result["events"],
                attributed_prints=result["attributed_prints"],
                report_sha256=uncapped.sha_file(report),
                json_sha256=uncapped.sha_file(HERE / "signal_participants.json"),
            )
        except BaseException as exc:
            status("failed", error=type(exc).__name__)
            raise


if __name__ == "__main__":
    run()
