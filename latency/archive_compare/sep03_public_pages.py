"""Summarize the twelve saved first public taker pages for C11's September 3 gap.

Compare from the project root, using the retained anonymized captures on the Mac:
    latency/.venv/bin/python -m latency.archive_compare.sep03_public_pages | cmp - latency/archive_compare/sep03_public_pages.json
"""

from collections import Counter
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path

from .aug31_public_tapes import utc
from .stale_scan import OUT, accepted


HOUR = "2026-09-03T18"
ENDPOINT = "https://data-api.polymarket.com/v2/trades"
GAP_RECEIPT = Path(__file__).with_name("sep03_evening_gap.json")
PAGES = OUT / "sep03-public-18"


def epoch(hhmm):
    return int(datetime.fromisoformat(f"2026-09-03T{hhmm}:00+00:00").timestamp())


def inspect(target, gap):
    slug, market = target["slug"], target["market"]
    start, end = market["start_ms"] // 1000, market["end_ms"] // 1000
    cid = market["cid"]
    raw = (PAGES / f"{slug}.json").read_bytes()
    page = json.loads(raw)
    expected_query = dict(
        condition=cid, start=start, end=end - 1, taker_only="true", limit=10
    )
    rows = page["rows"]
    if not (
        market["slug"] == slug == page["market_slug"] == f"btc-updown-5m-{start}"
        and target["acceptance_known"]
        and accepted(market, start * 1000)
        and page["url"] == ENDPOINT
        and page["response_http"] == 200
        and page["query"] == expected_query
        and page["page_rows"] == len(rows) <= 10
        and type(page["has_more"]) is bool
    ):
        raise ValueError(f"{slug}: page metadata or request differs")
    for row in rows:
        if not (
            row["condition_id"] == cid
            and type(row["timestamp"]) is int
            and type(row["outcome_index"]) is int
            and row["outcome_index"] in (0, 1)
        ):
            raise ValueError(
                f"{slug}: invalid timestamp, condition ID or binary outcome"
            )
    times = [row["timestamp"] for row in rows]
    own_hits = sum(start <= t < end for t in times)
    if page["rows_matching_market_and_window"] != own_hits:
        raise ValueError(f"{slug}: stored and measured window counts differ")
    return dict(
        slug=slug,
        condition_id=cid,
        window_utc=[utc(start), utc(end)],
        page_rows=len(rows),
        has_more=page["has_more"],
        first_trade_utc=utc(min(times)) if times else None,
        last_trade_utc=utc(max(times)) if times else None,
        rows_in_own_window=own_hits,
        rows_in_gap=sum(gap[0] <= t < gap[1] for t in times),
        rows_before_gap=sum(t < gap[0] for t in times),
        outcome_indices=dict(Counter(str(row["outcome_index"]) for row in rows)),
        rows_with_token_id=sum(
            any(
                row.get(k)
                for k in (
                    "asset",
                    "asset_id",
                    "assetId",
                    "token",
                    "token_id",
                    "tokenId",
                )
            )
            for row in rows
        ),
        observed_utc=page["observed_utc"],
        sanitized_file_sha256=sha256(raw).hexdigest(),
        recorded_http_body_sha256=page["response_sha256"],
    )


def measure():
    base_raw = GAP_RECEIPT.read_bytes()
    base = json.loads(base_raw)
    manifest = (OUT / "manifests" / f"{HOUR}.json").read_bytes()
    digest = sha256(manifest).hexdigest()
    if digest != base["hours"][HOUR]["receipt"]["local_manifest_sha256"]:
        raise ValueError("market manifest differs from the sealed archive comparison")
    targets = json.loads(manifest)["targets"]
    expected = {
        f"btc-updown-5m-{t}" for t in range(epoch("18:00"), epoch("19:00"), 300)
    }
    if (
        len(targets) != 12
        or {t["slug"] for t in targets} != expected
        or {p.stem for p in PAGES.glob("*.json")} != expected
    ):
        raise ValueError("page files or predetermined market windows differ")
    gap = [epoch(base["gap"][k]) for k in ("first_without", "reviewed_end_exclusive")]
    pages = [inspect(t, gap) for t in sorted(targets, key=lambda t: t["start_ms"])]
    if len({p["condition_id"] for p in pages}) != len(pages):
        raise ValueError("duplicate condition IDs across windows")
    counts = Counter()
    for p in pages:
        counts.update(p["outcome_indices"])
    return dict(
        endpoint=ENDPOINT,
        query_scope="First page per condition, limit=10, taker_only=true, own window in epoch seconds",
        selection_manifest_sha256=digest,
        gap_receipt_sha256=sha256(base_raw).hexdigest(),
        gap_utc_half_open=[utc(t) for t in gap],
        pages=pages,
        totals=dict(
            pages=len(pages),
            rows=sum(p["page_rows"] for p in pages),
            rows_with_verified_condition=sum(p["page_rows"] for p in pages),
            outcome_indices=dict(counts),
            rows_with_token_id=sum(p["rows_with_token_id"] for p in pages),
            rows_in_gap=sum(p["rows_in_gap"] for p in pages),
            rows_in_own_window=sum(p["rows_in_own_window"] for p in pages),
            rows_before_gap=sum(p["rows_before_gap"] for p in pages),
            first_trade_utc=min(p["first_trade_utc"] for p in pages if p["page_rows"]),
            last_trade_utc=max(p["last_trade_utc"] for p in pages if p["page_rows"]),
            by_continuation={
                key: dict(
                    pages=sum(p["has_more"] == flag for p in pages),
                    rows=sum(p["page_rows"] for p in pages if p["has_more"] == flag),
                )
                for key, flag in [("terminal", False), ("more_available", True)]
            },
        ),
        interpretation=(
            "У девяти ответов API указал конец выдачи по данному запросу. "
            "У остальных трёх проверена только первая страница. "
            "Время сравнивалось по фактическим секундам возвращённых сделок. "
            "Фильтр taker_only и строки за пределами запрошенного интервала "
            "оставляют открытым вопрос о реальном количестве исполнений на площадке. "
            "Идентификатор токена в обезличенных строках отсутствует. "
            "Хеш обезличенного файла пересчитан, хеш исходного HTTP-тела взят из записи сборщика."
        ),
    )


if __name__ == "__main__":
    print(json.dumps(measure(), ensure_ascii=False, indent=2, sort_keys=True))
