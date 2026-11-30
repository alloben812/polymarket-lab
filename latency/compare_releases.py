"""Offline row comparison between two Git revisions. Never imports the release runner."""

import argparse
from collections import Counter
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
CONFIGS = {
    "jolts-2026-10": "jolts",
    "empsit-2026-11": "employment",
    "fomc-2026-12": "fomc",
    "cpi-2026-11": "cpi",
}
# Scale the coordinator's value into the independent map's native units.
QUANTITIES = {
    "JTS000000000000000JOL": ("jolts_openings_k", 1, "1"),
    "nonfarm_payroll_change": ("payrolls_change_k", 1000, "1"),
    "unemployment_rate": ("unemployment_rate", 1, "0.1"),
    "CUSR0000SA0": ("cpi_mom_sa", 1, "0.1"),
    "CUUR0000SA0": ("cpi_yoy_nsa", 1, "0.1"),
    "CUSR0000SA0L1E": ("core_mom_sa", 1, "0.1"),
    "CUUR0000SA0L1E": ("core_yoy_nsa", 1, "0.1"),
    "fomc_change_bps": ("fomc_upper_change_bps", 1, "25"),
}


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True)


def commit(revision):
    return git(
        "rev-parse", "--verify", "--end-of-options", revision + "^{commit}"
    ).strip()


def read(revision, path):
    return json.loads(git("show", revision + ":" + path))


def checksum(data):
    return hashlib.sha256(data.encode()).hexdigest()


def canonical_hash(value):
    return checksum(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    )


def number(value, factor=1):
    return None if value is None else Decimal(str(value)) * factor


def compare(candidate, reference):
    counts = Counter()
    rows, coverage, errors = [], [], []
    seen_ids, seen_tokens = set(), set()
    files = {
        name
        for name in git(
            "ls-tree", "--name-only", candidate + ":pilot/releases"
        ).splitlines()
        if name.endswith(".json")
    }
    expected = {f"{name}.json" for name in CONFIGS}
    if files != expected:
        errors.append(
            f"Состав файлов: отсутствуют {sorted(expected - files)}, добавлены {sorted(files - expected)}"
        )
    for config_id, stem in CONFIGS.items():
        snap = read(reference, f"latency/mapping/{stem}.json")
        if config_id + ".json" not in files:
            continue
        cfg = read(candidate, f"pilot/releases/{config_id}.json")
        if "config_sha256" in cfg:
            keys = (
                "tables",
                "ref",
                "sources",
                "require_cross_check",
                "max_rps_per_site",
                "T_utc",
                "rehearsal",
            )
            fields = {key: cfg.get(key) for key in keys}
            fields["sources"] = [
                {k: v for k, v in source.items() if not k.startswith("_")}
                for source in cfg["sources"]
            ]
            if canonical_hash(fields) != cfg["config_sha256"]:
                errors.append(f"{config_id}: контрольная сумма конфигурации")
        if (
            canonical_hash(cfg["tables"]) != cfg["table_sha256"]
            or cfg["T_utc"] != snap["release_at_utc"]
            or cfg["id"] != config_id
        ):
            errors.append(f"{config_id}: время, ID релиза или контрольная сумма таблиц")
        direct = {e["slug"]: e for e in snap["events"]}
        used = set()
        for table in cfg["tables"]:
            slug = table["event_slug"]
            if slug not in direct or slug in used:
                errors.append(f"{config_id}: неизвестное или повторное событие {slug}")
                continue
            used.add(slug)
            event = direct[slug]
            spec = QUANTITIES.get(event["series"])
            if not spec:
                errors.append(
                    f"{slug}: единицы неизвестны; сравнение границ невозможно"
                )
                continue
            qty, factor, step = spec
            if (
                table["quantity"] != qty
                or number(table["unit"]) != Decimal(step)
                or str(event["event_id"]) != str(table["event_id"])
                or event["title"] != table["event_title"]
            ):
                errors.append(f"{slug}: ряд, точность, ID события или название")
            refs = {m["slug"]: m for m in event["markets"]}
            compared = set()
            counts["events"] += 1
            for bucket in table["buckets"]:
                tag = bucket["market_slug"]
                if tag not in refs or tag in compared:
                    errors.append(
                        f"{slug}: неизвестный или повторный market_slug {tag}"
                    )
                    continue
                compared.add(tag)
                market = refs[tag]
                tests = {
                    "conditionId": (
                        market.get("condition_id", market.get("conditionId")),
                        bucket["condition_id"],
                    ),
                    "label": (market["label"], bucket["label"]),
                    "question": (market["question"], bucket["question"]),
                    "Yes": (market["yes_token"], bucket["yes_token"]),
                    "No": (market["no_token"], bucket["no_token"]),
                    "SHA правил": (
                        checksum(market["description"]),
                        bucket["rules_sha256"],
                    ),
                    "нижняя граница": (
                        number(market["lower"]),
                        number(bucket["lo"], factor),
                    ),
                    "верхняя граница": (
                        number(market["upper"]),
                        number(bucket["hi"], factor),
                    ),
                    "включение снизу": (market["lower_inclusive"], bucket["lo_incl"]),
                    "включение сверху": (market["upper_inclusive"], bucket["hi_incl"]),
                }
                differences = [
                    f"{k}: {a!s} → {b!s}"
                    for k, (a, b) in tests.items()
                    if a != b or type(a) is not type(b)
                ]
                for identifier, seen in [
                    (bucket["condition_id"], seen_ids),
                    (bucket["yes_token"], seen_tokens),
                    (bucket["no_token"], seen_tokens),
                ]:
                    if identifier in seen:
                        differences.append("повтор идентификатора")
                    seen.add(identifier)
                if differences:
                    errors.append(f"{tag}: " + "; ".join(differences))
                rows.append(
                    (
                        config_id,
                        table["key"],
                        market["label"],
                        market["market_id"],
                        " · ".join(differences) or "совпало",
                    )
                )
                counts["buckets"] += 1
            for missing in sorted(refs.keys() - compared):
                errors.append(f"{slug}: отсутствует корзина {missing}")
        for event in snap["events"]:
            if event["slug"] not in used:
                coverage.append(
                    (
                        stem,
                        event["slug"],
                        len(event["markets"]),
                        "основное событие вне конфигурации",
                    )
                )
        for key in (
            "related_events",
            "conditional_events",
            "outside_release_window_events",
        ):
            for e in snap.get(key, []):
                coverage.append(
                    (
                        stem,
                        e["slug"],
                        len(e["markets"]),
                        "связанные рынки или другой срок",
                    )
                )
    counts["tokens"] = len(seen_tokens)
    return counts, rows, coverage, errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--coordinator", required=True)
    parser.add_argument("--reference", default="0623aae")
    args = parser.parse_args()
    candidate, ref = commit(args.coordinator), commit(args.reference)
    counts, rows, coverage, errors = compare(candidate, ref)
    print("# Сверка таблиц программы с независимыми картами\n")
    print(f"Координатор `{candidate}`, независимые карты `{ref}`.\n")
    print(
        f"Сопоставлены {counts['buckets']} корзин в {counts['events']} событиях, "
        f"{counts['tokens']} уникальных токенов Yes/No. Расхождений данных в проверяемых полях: {len(errors)}.\n"
    )
    print(
        "Каждая строка сверяет событие, market slug, condition ID, Yes, No, вопрос, подпись, SHA-256 полного текста правил, обе границы и их включение. Числовой ID рынка ниже взят из независимой карты: программа его не хранит. Payrolls программы переведены из тысяч в рабочие места. Операционные расхождения разобраны в журнале.\n"
    )
    print(
        "| Релиз | Таблица | Корзина | ID рынка | Статическая сверка |\n|---|---|---|---:|---|"
    )
    for row in rows:
        print("| " + " | ".join(str(x).replace("|", "\\|") for x in row) + " |")
    print("\n## Покрытие независимой карты\n")
    print("| Релиз | Событие | Корзин | Отношение к конфигурации |\n|---|---|---:|---|")
    for row in coverage:
        print("| " + " | ".join(map(str, row)) + " |")
    if errors:
        print("\n## Расхождения\n")
        for err in errors:
            print("- " + err)
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
