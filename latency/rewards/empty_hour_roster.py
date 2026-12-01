"""Reconstruct V's sealed 06:00 UTC choice and the next observed public snapshot."""

import argparse
from collections import Counter
from contextlib import closing
from datetime import UTC, datetime
from hashlib import sha256
import json
from pathlib import Path

from .age_spread import read_only
from .capture import ROOT, records as archive_records
from .quoter_engine import MINUTE
from .quoter_selection import read_snapshot, select_portfolio
from .quoter_store import pack, unpack
from .quoter_variants import account_home, qualifies

HOUR = 29935080  # 2026-12-01 06:00 UTC
END = HOUR + 11  # Includes the closed 06:10 minute.
REASONS = {
    "rate_below_50": "Ставка ниже 50 долларов в сутки",
    "crossing_or_outside_ticks": "Предложенная цена пересекает встречную либо выходит за допустимый шаг",
    "outside_band": "Цена вне полосы награды",
    "market_inactive_or_unknown": "Активность рынка отсутствует или не подтверждена",
    "unknown_parameters": "Неизвестные параметры",
    "pair_above_50": "Залог на пару выше 50 долларов",
    "missing_size_qualified_side": "На одной стороне стакана нет нужного объёма",
}


def stamp(ms):
    return datetime.fromtimestamp(ms / 1000, UTC).isoformat(timespec="milliseconds")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def open_states(rows):
    counts = Counter(r["active"] for r in rows)
    return {
        "confirmed_open": counts[True],
        "confirmed_inactive": counts[False],
        "unknown": counts[None],
    }


def snapshot(root, tick, cutoff):
    slot_path = root / "slots" / f"{tick}.json"
    books_path = root / "minutes" / f"{tick}.jsonl.zst"
    seal = json.loads(slot_path.read_bytes())
    if seal["minute"] != tick or seal["bytes"] != books_path.stat().st_size:
        raise ValueError("public slot differs from the archived minute")
    snap = read_snapshot(books_path, tick, cutoff, families=True)
    rows = snap["markets"]
    tail = {cid: r for cid, r in rows.items() if qualifies(r, "V")}
    chosen = select_portfolio({"markets": tail}) if snap["list_complete"] else []
    receipt = {
        "source_utc": stamp(tick * MINUTE),
        "sealed_utc": stamp(seal["finished_ms"]),
        "slot_sha256": digest(slot_path),
        "archive_sha256": digest(books_path),
        "rewards_listing_complete": snap["list_complete"],
        "all_books_complete": snap["books_complete"],
        "markets_in_reward_list": seal["eligible"],
        "reduced_market_rows": len(rows),
        "both_books": seal["both_books"],
        "with_mid": sum(r["mid"] is not None for r in rows.values()),
        "gamma_rows": seal["gamma_markets"],
        "fallback_rows": seal["fallback_markets"],
        "active_all": open_states(rows.values()),
        "active_extreme": open_states(tail.values()),
        "extreme": len(tail),
        "extreme_low": sum(r["mid"] <= 0.10 for r in tail.values()),
        "extreme_high": sum(r["mid"] >= 0.90 for r in tail.values()),
        "eligible_all": sum(r["eligible"] for r in rows.values()),
        "eligible_extreme": sum(r["eligible"] for r in tail.values()),
        "first_reason_among_rejected_extreme": dict(
            sorted(
                Counter(r["reason"] for r in tail.values() if not r["eligible"]).items()
            )
        ),
        "selected": [r["cid"] for r in chosen],
        "errors": seal["errors"],
    }
    return receipt, tail


def audit(root=ROOT):
    choices = {}
    previous = {}
    for strategy in ("A", "B", "V"):
        home = account_home(root / "quoter", strategy)
        with closing(read_only(home / "paper.sqlite")) as db:
            db.execute("BEGIN")
            earlier = db.execute(
                "SELECT payload FROM decisions WHERE minute=?", (HOUR - 2,)
            ).fetchone()
            previous[strategy] = set(unpack(earlier[0])["roster"])
            reason, observed_ms, blob = db.execute(
                "SELECT reason, observed_ms, payload FROM decisions WHERE minute=?",
                (HOUR,),
            ).fetchone()
            d = unpack(blob)
            choices[strategy] = {
                "ranked_utc": stamp(d["ranked_minute"] * MINUTE),
                "source_utc": stamp(d["source_minute"] * MINUTE),
                "evaluated_utc": stamp(d["evaluated_ms"]),
                "observed_utc": stamp(observed_ms),
                "persisted_utc": stamp(d["intent_persisted_ms"])
                if "intent_persisted_ms" in d
                else None,
                "intent_sha256": d.get("intent_sha256"),
                "decision_blob_sha256": sha256(blob).hexdigest(),
                "reason": reason,
                "roster": d["roster"],
            }
            if strategy != "V":
                continue
            source = d["source_minute"]
            persisted = d["intent_persisted_ms"]
            commitment = db.execute(
                "SELECT sha256 FROM intent_commitments WHERE minute=?", (HOUR,)
            ).fetchone()
            original = {
                k: v
                for k, v in d.items()
                if k not in ("intent_sha256", "intent_persisted_ms")
            }
            if (
                commitment != (sha256(pack(original)).hexdigest(),)
                or commitment[0] != d["intent_sha256"]
            ):
                raise ValueError(
                    "V decision does not match its pre-boundary commitment"
                )
            if not d["source_finished_ms"] <= persisted < HOUR * MINUTE:
                raise ValueError("decision or source was late")
            logs = list(
                db.execute(
                    "SELECT minute, records, audit FROM accounted WHERE minute>=? AND minute<? ORDER BY minute",
                    (HOUR, END),
                )
            )
            inputs = list(
                db.execute(
                    "SELECT minute, reason, payload FROM decisions WHERE minute>=? AND minute<? ORDER BY minute",
                    (HOUR, END),
                )
            )
            if [r[0] for r in logs] != list(range(HOUR, END)) or [
                r[0] for r in inputs
            ] != list(range(HOUR, END)):
                raise ValueError("closed paper receipts are incomplete")
            counts = {m: Counter() for m in ("P", "O")}
            for _, records, accounting in logs:
                if not unpack(accounting)["public_prints_available"]:
                    raise ValueError("missing public trade receipt")
                for rec in unpack(records):
                    counts[rec["model"]][rec["kind"]] += 1
            for tick, reason, payload in inputs:
                state = unpack(payload)
                if (
                    reason != "sealed"
                    or state["ranked_minute"] != HOUR
                    or state["rows"]
                    or state["roster"]
                    or state["intent_persisted_ms"] >= tick * MINUTE
                ):
                    raise ValueError(
                        "a V decision conflicts with the empty sealed hourly roster"
                    )
    old, old_tail = snapshot(root, source, HOUR * MINUTE)
    with archive_records(
        root / "minutes" / f"{source}.jsonl.zst", skip_books=True
    ) as packets:
        direct_gamma = {
            row["conditionId"]
            for p in packets
            if p["type"] == "gamma"
            for row in p["markets"]
        }
    waiting = [
        r for r in old_tail.values() if r["reason"] == "market_inactive_or_unknown"
    ]
    previous_rosters = {}
    for strategy, roster in previous.items():
        hits = sorted(roster & direct_gamma)
        previous_rosters[strategy] = dict(
            market_count=len(roster),
            in_direct_gamma=len(hits),
            direct_gamma_ids=hits,
            all_ids=sorted(roster),
            first_reason_in_extreme_subset=dict(
                Counter(
                    old_tail[c]["reason"] or "eligible"
                    for c in sorted(roster)
                    if c in old_tail
                )
            ),
        )
    follow = source + 1
    follow_ms = json.loads((root / "slots" / f"{follow}.json").read_bytes())[
        "finished_ms"
    ]
    new, new_tail = snapshot(root, follow, follow_ms)
    if follow_ms <= HOUR * MINUTE:
        raise ValueError(
            "the comparison snapshot was already sealed before the boundary"
        )
    if old["selected"] != choices["V"]["roster"]:
        raise ValueError("offline selection did not reproduce the sealed choice")
    prior = {}
    for cid, row in new_tail.items():
        if row["eligible"]:
            prev = old_tail.get(cid)
            prior[cid] = {
                "was_extreme": prev is not None,
                "active_in_source": prev["active"] if prev else None,
                "reason_in_source": prev["reason"] if prev else None,
            }
    return dict(
        hour_utc=stamp(HOUR * MINUTE),
        choices=choices,
        source=old,
        previous_rosters_at_source=previous_rosters,
        blocked_at_activity_check=dict(
            count=len(waiting),
            active_unknown=sum(r["active"] is None for r in waiting),
            end_time_known=sum(r["end_ms"] is not None for r in waiting),
        ),
        next_observation=new,
        next_seal_after_decision_ms=follow_ms - persisted,
        next_seal_after_boundary_ms=follow_ms - HOUR * MINUTE,
        next_eligible_previous_state=dict(sorted(prior.items())),
        observed_through_exclusive=stamp(END * MINUTE),
        checked_minutes=END - HOUR,
        observed={
            m: {k: c[k] for k in ("quote", "fill", "sample")} for m, c in counts.items()
        },
    )


def markdown(report):
    old, new = report["source"], report["next_observation"]
    counts = old["first_reason_among_rejected_extreme"]
    d = report["choices"]["V"]
    lines = [
        "# Почему у бумажного счёта В в 06:00 UTC получился пустой список",
        "",
        f"1 декабря решение сохранено в {d['persisted_utc'][11:23]} UTC для часа 06:00–07:00. "
        f"Оба списка наград завершены. В снимке за 05:58 было {old['markets_in_reward_list']} рынков с пулом, "
        f"обе книги получены для {old['both_books']}, середину получилось измерить для {old['with_mid']}. "
        f"Из них {old['extreme_low']} имели середину ≤0,10 и {old['extreme_high']} — ≥0,90. "
        f"Ни один из {old['extreme']} крайних рынков не прошёл все условия. Счета А и Б выбрали по "
        f"{len(report['choices']['B']['roster'])} рынков. Данные относятся к перечню рынков наград в этом снимке.",
        "",
        "У каждого крайнего рынка учтено одно основание отказа — первое по порядку проверок в котировщике.",
        "",
        "| Причина | Крайних рынков |",
        "|---|---:|",
    ]
    lines += [
        f"| {REASONS[key]} | {n} |"
        for key, n in sorted(counts.items(), key=lambda kv: -kv[1])
    ]
    a = old["active_extreme"]
    prior = report["previous_rosters_at_source"]
    gate = report["blocked_at_activity_check"]
    previously_blocked = sum(
        x["was_extreme"]
        and x["active_in_source"] is None
        and x["reason_in_source"] == "market_inactive_or_unknown"
        for x in report["next_eligible_previous_state"].values()
    )
    lines += [
        "",
        f"На всём перечне Gamma подтвердила открытый рынок для {old['active_all']['confirmed_open']} из "
        f"{old['markets_in_reward_list']}, у {old['active_all']['unknown']} статус неизвестен. В группе крайних "
        f"подтверждён открытый статус у {a['confirmed_open']}, закрытый или неактивный у "
        f"{a['confirmed_inactive']}, неизвестный у {a['unknown']}. Именно проверка активности стала "
        f"первой причиной отказа в {counts['market_inactive_or_unknown']} случаях. У остальных ранее сработало другое условие.",
        "",
        f"У всех {gate['count']} рынков, дошедших до проверки активности, время окончания было известно, "
        f"статус активности был неизвестен у {gate['active_unknown']}. В прямом ответе Gamma за 05:58 были "
        f"{prior['A']['in_direct_gamma']} из {prior['A']['market_count']} рынков предыдущей корзины А, "
        f"{prior['B']['in_direct_gamma']} из {prior['B']['market_count']} той же корзины Б и "
        f"{prior['V']['in_direct_gamma']} из {prior['V']['market_count']} корзины В. Из прежних рынков В "
        f"для {prior['V']['first_reason_in_extreme_subset']['market_inactive_or_unknown']} первым основанием "
        f"отказа был статус активности, для {prior['V']['first_reason_in_extreme_subset']['rate_below_50']} — ставка. "
        "При составлении раннего запроса Gamma регистратор даёт приоритет бумажной корзине А. "
        "[Отбор рынков для раннего запроса](../capture.py#L244)",
        "",
        f"Следующий снимок (05:59) был запечатан в {new['sealed_utc'][11:23]} UTC, "
        f"на {report['next_seal_after_boundary_ms']} мс после границы и на {report['next_seal_after_decision_ms']} мс после "
        f"сохранения решения. В нём были прямые метаданные Gamma для {new['gamma_rows']} рынков и обе книги для "
        f"{new['both_books']}. В нём условиям В соответствовали {new['eligible_extreme']} рынков. "
        f"Из них {previously_blocked} уже имели крайнюю середину в первом снимке, где их первым основанием "
        f"отказа был неизвестный статус активности. Правило с бюджетом отбора вместило бы "
        f"{len(new['selected'])} из них. Фактический список часа остался пустым.",
        "",
        f"По запечатанным решениям, учёту и публичной ленте за {report['checked_minutes']} минут, "
        f"с 06:00 до {report['observed_through_exclusive'][11:16]} UTC без правой границы, "
        f"в P/O соответственно постановок {report['observed']['P']['quote']}/{report['observed']['O']['quote']}, "
        f"исполнений {report['observed']['P']['fill']}/{report['observed']['O']['fill']}. "
        "Бумажный счёт применил заранее заданные фильтры к доступным на момент выбора данным. "
        "Исправление алгоритма для воспроизведения решения не требуется. Полнота данных всей площадки неизвестна.",
        "",
        "Повтор из корня рабочего клона на Mac читает только сохранённые файлы.",
        "",
        "```sh",
        "latency/.venv/bin/python -m latency.rewards.empty_hour_roster | cmp - latency/rewards/reports/paper-v-0600-empty-roster.json",
        "latency/.venv/bin/python -m latency.rewards.empty_hour_roster --format md | cmp - latency/rewards/reports/paper-v-0600-empty-roster.md",
        "```",
        "",
        "[Квитанция с идентификаторами, хешами исходников и решений](paper-v-0600-empty-roster.json)",
    ]
    return "\n".join(lines) + "\n"


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=ROOT)
    cli.add_argument("--format", choices=("json", "md"), default="json")
    args = cli.parse_args()
    report = audit(args.root)
    if args.format == "md":
        print(markdown(report), end="")
    else:
        print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
