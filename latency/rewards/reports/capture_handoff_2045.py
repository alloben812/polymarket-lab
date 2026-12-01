"""Reproduce the fixed C12/C13 boundary from two local book and trade receipts."""

from collections import Counter
from datetime import UTC, datetime
import json

from latency.rewards.capture import ROOT, records
from latency.rewards.coverage_0730 import seal
from latency.rewards.quoter_account import print_receipt

EDGE = int(datetime(2026, 12, 1, 20, 45, tzinfo=UTC).timestamp()) // 60


def clock(ms):
    return datetime.fromtimestamp(ms / 1000, UTC).strftime("%H:%M:%S.%f")[:-3]


def main():
    plan = json.loads((ROOT / "campaign.json").read_bytes())
    if plan["end_minute"] != EDGE or EDGE - plan["start_minute"] != 1440:
        raise ValueError("Unexpected campaign interval")
    with (ROOT / "coverage.jsonl").open() as stream:
        coverage = Counter(json.loads(line)["minute"] for line in stream)
    if coverage[EDGE - 1] != 1 or coverage[EDGE] != 0:
        raise ValueError("Fixed C12 log overlaps the next recorder or misses its final slot")

    books, tapes = [], []
    for label, tick in (("C12", EDGE - 1), ("C13", EDGE)):
        raw = ROOT / "minutes" / f"{tick}.jsonl.zst"
        receipt = ROOT / "slots" / f"{tick}.json"
        if list(raw.parent.glob(f"{tick}.*")) != [raw]:
            raise ValueError(f"Missing or additional book file at {tick}")
        slot = json.loads(receipt.read_bytes())
        with records(raw, skip_books=True) as stream:
            ends = [row for row in stream if row["type"] in ("start", "end")]
        if ([row["type"] for row in ends] != ["start", "end"]
                or any(row["minute"] != tick for row in ends)
                or slot["requested_ms"] != ends[0]["start_ms"]
                or any(slot.get(k) != value for k, value in ends[1].items() if k != "type")):
            raise ValueError(f"Book receipt does not match its raw file at {tick}")
        tape = print_receipt(ROOT, tick)
        if tape is None or not (tape["bracket_older_s"] < tick * 60 <
                                (tick + 1) * 60 <= tape["bracket_latest_s"]):
            raise ValueError(f"Public prints do not bracket {tick}")
        books.append((label, tick, slot, seal(raw)))
        tapes.append((label, tick, tape, seal(ROOT / "trades" / f"{tick}.json.zst")))

    print("# Передача записи C12 → C13, 1 декабря 2026")
    print("\n| Источник | Минута UTC | Начало на Mac | Запечатано на Mac | Пары / рынки | SHA-256 файла стаканов |")
    print("|---|---|---|---|---:|---|")
    for label, tick, slot, digest in books:
        print(f"| {label} | {clock(tick * 60000)[:5]} | {clock(slot['requested_ms'])} "
              f"| {clock(slot['finished_ms'])} | {slot['both_books']} / {slot['eligible']} | `{digest}` |")
    print("\nВ каждой минуте одна запись начала и конца в одном файле. Квитанции "
          "обоих слотов совпадают с их запечатанными данными. Фиксированный журнал "
          "за 24 часа содержит последнюю минуту C12 ровно один раз и заканчивается на ней.")
    print("\nНаблюдение процессов в момент передачи на Mac. В 20:44:02.642 UTC команда "
          "`lsof` показала открытый на запись файл `29935964.jsonl.zst.open` у PID 10839 "
          "(C12). В 20:45:03.172 UTC файл `29935965.jsonl.zst.open` был открыт на запись "
          "у PID 11350 (продолжение C13). Идентификаторы относятся к наблюдавшимся "
          "процессам. Повтор ниже проверяет сохранённые файлы.")
    print("\n| Публичная лента | Минута UTC | Сделка раньше начала минуты, UTC "
          "| Сделка после конца или на границе, UTC | Получено достаточно данных на Mac, UTC | SHA-256 файла сделок |")
    print("|---|---|---|---|---|---|")
    for label, tick, tape, digest in tapes:
        print(f"| {label} | {clock(tick * 60000)[:5]} | {clock(tape['bracket_older_s'] * 1000)} "
              f"| {clock(tape['bracket_latest_s'] * 1000)} | {clock(tape['sealed_at_ms'])} | `{digest}` |")
    print("\n20:44 — последняя подтверждённая минута публичной ленты C12. "
          "20:45 — первая подтверждённая минута продолжения C13. Сборщик C13 "
          "допускает перенос ленты после появления всех 1 440 прежних квитанций. "
          "Снимки стакана сделаны в моменты обхода. Непрерывность изменений "
          "между снимками оценить по ним нельзя.")
    print("\nОфлайн-проверка из корня проекта\n\n```sh\n"
          "latency/.venv/bin/python -m latency.rewards.reports.capture_handoff_2045 "
          "| cmp - latency/rewards/reports/2026-12-01-2045Z-capture-handoff.md\n```")


if __name__ == "__main__":
    main()
