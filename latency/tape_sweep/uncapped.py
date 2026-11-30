"""Post-hoc C-8 calculation on full tapes. Run after the registered report and backfill."""

from collections import Counter, defaultdict
from contextlib import ExitStack
from datetime import UTC, datetime
import fcntl
import gzip
from hashlib import sha256
import json
import math
import os
import shutil
import tempfile
import time

from . import fetch, finalize

LABEL = "Не записано заранее: снят предел 4 000 строк."
WEEKS = 90 / 7
AFTER_5S = ("5-10", "10-30", "30-120", "120-600")
FIELDS = (
    "markets",
    "previously_truncated",
    "rows",
    "older_rows",
    "tape_usd",
    "older_usd",
)


def protected():
    fetch.sleep_to(fetch.exclusion_until(time.time(), safety=15))


def utc():
    return datetime.now(UTC).isoformat(timespec="seconds")


def sha_file(path):
    with path.open("rb") as f:
        from hashlib import file_digest

        return file_digest(f, "sha256").hexdigest()


def export_market(market, pages, expected_rows, expected_usd, destination):
    """Tapes are API newest-first. The frozen s3 reverses equal-second order once."""
    rows = []
    boundary = fetch.RETAIN
    older_usd = volume = 0.0
    last = None
    for page in pages:
        protected()
        for row in page:
            if len(row) != 6 or last is not None and row[0] > last:
                raise ValueError(
                    "incomplete or out-of-order API tape for " + market["cid"]
                )
            last = row[0]
            usd = row[3] * row[4]
            if not math.isfinite(usd) or usd < 0:
                raise ValueError("invalid tape turnover")
            if len(rows) >= boundary:
                older_usd += usd
            volume += usd
            rows.append(row)
    if len(rows) != expected_rows or not math.isclose(
        volume, expected_usd, rel_tol=1e-9, abs_tol=1e-5
    ):
        raise ValueError(
            "full tape count or turnover differs from original page census"
        )
    rows.sort(key=lambda r: r[0])
    with gzip.open(
        destination / (market["cid"] + ".jsonl.gz"), "wt", compresslevel=1
    ) as f:
        json.dump(rows, f, separators=(",", ":"))
    record = dict(
        cid=market["cid"],
        fam=market["fam"],
        rank=market["rank"],
        rows=len(rows),
        truncated=False,
        usd=round(volume, 2),
    )
    metric = dict(
        markets=1,
        previously_truncated=int(len(rows) > boundary),
        rows=len(rows),
        older_rows=max(0, len(rows) - boundary),
        tape_usd=volume,
        older_usd=older_usd,
    )
    return record, metric


def export_all(db, sample, out, market_pages):
    out.mkdir()
    totals = defaultdict(Counter)
    with (out / "status.jsonl").open("w") as status:
        for market in sample:
            cid = market["cid"]
            meta = db.execute(
                "select done,cursor,n,total_usd from markets where cid=?", (cid,)
            ).fetchone()
            if meta is None or not meta["done"] or meta["cursor"]:
                raise ValueError("original tape not complete")
            record, metrics = export_market(
                market, market_pages(db, cid), meta["n"], meta["total_usd"], out
            )
            status.write(json.dumps(record) + "\n")
            totals[market["fam"]].update(metrics)
    return totals


def coverage(counts):
    return {
        **{k: counts[k] for k in FIELDS},
        "older_tape_turnover_fraction": counts["older_usd"] / counts["tape_usd"]
        if counts["tape_usd"]
        else None,
    }


def measures(row):
    values = dict(
        turnover_after5s_per_week=sum(row["stale_usd_by_bucket"][k] for k in AFTER_5S)
        / WEEKS,
        taker_profit_after5s_per_week=row["stale_profit_after5s_per_week"],
    )
    for rule in ("UB", "R1", "R2"):
        values[rule + "_5s_50_per_week"] = row["sims"][rule + "|5|50|1"]["per_week"]
    return values


def report(sample, results, registered, summary, by_family, storage, sources):
    capped = {r["family"]: r for r in registered}
    grouped = Counter()
    for m in sample:
        grouped[m["fam"]] += m["vol"] or 0
    if (
        len(results) != len(grouped)
        or set(capped) != set(grouped)
        or {r["family"] for r in results} != set(grouped)
        or set(by_family) != set(grouped)
        or summary["markets_failed"]
        or summary["markets_used"] != len(sample)
        or summary["r_eff"] != 150
        or sum(c["rows"] for c in by_family.values()) != summary["rows"]
    ):
        raise ValueError("family/report scope does not match full sample")
    all_counts = Counter()
    families = []
    for row in results:
        family = row["family"]
        counts = by_family[family]
        prior = capped[family]
        if (
            row["markets_truncated"] != 0
            or row["rows"] != counts["rows"]
            or row["markets"] != counts["markets"]
            or prior["rows"] != counts["rows"] - counts["older_rows"]
            or prior["markets"] != row["markets"]
            or prior["markets_truncated"] != counts["previously_truncated"]
        ):
            raise ValueError("capped and full estimator inputs disagree for " + family)
        all_counts.update(counts)
        scale = (
            row["volume_in_family"] / grouped[family]
            if grouped[family] and row["volume_in_family"]
            else None
        )
        full = measures(row)
        old = measures(prior)
        public = {
            **row,
            "top3_wallets": [
                {k: v for k, v in wallet.items() if k != "w"}
                for wallet in row["top3_wallets"]
            ],
        }
        families.append(
            dict(
                family=family,
                coverage=coverage(counts),
                gamma_volume_multiplier=scale,
                weekly_usd={
                    k: dict(
                        registered=old[k],
                        full=v,
                        difference=v - old[k],
                        full_family_scaled=v * scale if scale is not None else None,
                    )
                    for k, v in full.items()
                },
                registered_decision=prior["decision"],
                frozen_metrics_full=public,
            )
        )
    return dict(
        label=LABEL,
        estimator_commit=fetch.PIN,
        sources=sources,
        storage=storage,
        r_eff=summary["r_eff"],
        markets=len(sample),
        events=summary["events"],
        confirmed=summary["confirmed"],
        families_passing=summary["families_passing"],
        coverage=coverage(all_counts),
        families=families,
    )


def tables(result, frozen_table):
    lines = [
        "# " + LABEL,
        "",
        f"Ранг {result['r_eff']}, рынков {result['markets']}, учтено строк {result['coverage']['rows']}. "
        f"За исходным пределом было {result['coverage']['older_rows']} строк в {result['coverage']['previously_truncated']} рынках.",
        "",
        f"Оборот этих строк составил {result['coverage']['older_usd']:,.2f} USD из {result['coverage']['tape_usd']:,.2f} USD во всей ленте. "
        "Первоначальный расчёт сохранён отдельно. Здесь применены те же правила, комиссии, пороги и разбивка по времени. "
        "Для каждого семейства оценка на весь рынок умножает недельную сумму по выборке на отношение оборота семейства к обороту выбранных рынков по Gamma. "
        "Некоторые поля Gamma выражены в акциях. UB использует последующую цену и служит верхней границей.",
        "",
        f"Полное постоянное хранилище лент занимает {result['storage'].get('allocated_store_bytes', 0):,} байт на диске. "
        "В эту цифру входят обе базы SQLite с их служебными файлами. Временные копии расчёта учитываются отдельно.",
        "",
        "## Полный расчёт и разница с зарегистрированным",
        "",
        "Для каждого показателя приведены доллары в неделю в выборке, разница с зарегистрированным расчётом и оценка полного расчёта по всему семейству. "
        "Оборот считает стоимость реально прошедших сделок. Прибыль тейкеров использует последующую оценку. Для UB, R1 и R2 задержка равна 5 с, бюджет 50 USD, доля доступной сделки 50%.",
        "",
        "| Семейство | Мера | По выборке | Разница | Оценка по семейству |",
        "|---|---|---:|---:|---:|",
    ]
    names = (
        "Оборот после 5 с",
        "Расчётная прибыль тейкеров после 5 с",
        "UB",
        "R1",
        "R2",
    )
    for row in result["families"]:
        for name, m in zip(names, row["weekly_usd"].values(), strict=True):
            est = (
                f"{m['full_family_scaled']:,.2f}"
                if m["full_family_scaled"] is not None
                else "—"
            )
            lines.append(
                f"| {row['family']} | {name} | {m['full']:,.2f} | {m['difference']:+,.2f} | {est} |"
            )
    lines.extend(["", "## Таблицы закреплённых программ", "", frozen_table.strip(), ""])
    return "\n".join(lines)


def published_receipt(stage):
    path = stage / "complete.json"
    if not path.is_file():
        return None
    receipt = finalize.loadfile(path)
    wanted = {"families_uncapped.json", "tables_uncapped.md"}
    hashes = receipt.get("sha256", {})
    if set(hashes) != wanted:
        return None
    if any(
        not (fetch.HERE / name).is_file() or sha_file(fetch.HERE / name) != digest
        for name, digest in hashes.items()
    ):
        return None
    return receipt


def run():
    from . import full_store

    os.umask(0o077)
    stage = fetch.DATA / "analysis_uncapped"
    stage.mkdir(exist_ok=True)
    with (stage / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with full_store.open_readonly() as tapes:
            full_store.require_complete(tapes)
            if fetch.get(tapes, "analysis") != "complete":
                raise ValueError("waiting for the registered capped analysis")
            receipt = published_receipt(stage)
            if receipt is not None:
                return receipt
            # Share the existing calculation locks, while the permanent tapes remain read-only.
            with ExitStack() as locks:
                for path in (
                    fetch.DATA / "analysis" / "lock",
                    fetch.DATA / "interim" / "run.lock",
                ):
                    path.parent.mkdir(parents=True, exist_ok=True)
                    f = locks.enter_context(path.open("a"))
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return calculate(tapes, stage, full_store.market_pages)


def calculate(tapes, stage, market_pages):
    sample_path = fetch.DATA / "original_sample.json.gz"
    universe_path = fetch.DATA / "universe.json"
    registered_path = fetch.HERE / "families.json"
    meta = finalize.loadfile(universe_path)
    sample = finalize.checked_metadata(
        fetch.sample(), finalize.loadfile(sample_path), meta
    )
    sources = dict(
        sample_sha256=sha_file(sample_path),
        universe_sha256=sha_file(universe_path),
        registered_families_sha256=sha_file(registered_path),
        frozen_scripts={},
    )
    storage = {}
    allocated = 0
    for alias, name in (("registered", "state.sqlite"), ("additional", "full.sqlite")):
        size = 0
        for suffix in ("", "-wal", "-shm", "-journal"):
            path = fetch.DATA / (name + suffix)
            try:
                st = path.stat()
            except FileNotFoundError:
                if suffix:
                    continue
                raise
            size += st.st_size
            allocated += st.st_blocks * 512
        storage[alias + "_store_bytes"] = size
    storage["sum_database_bytes"] = sum(storage.values())
    storage["allocated_store_bytes"] = allocated
    # Only this module owns scratch. The permanent tapes are separate and opened read-only.
    scratch = stage / "scratch"
    if scratch.exists():
        shutil.rmtree(scratch)
    if (
        finalize.disk_used() + storage["sum_database_bytes"] + 2_000_000_000
        >= fetch.DISK_BUDGET
    ):
        raise ValueError("insufficient quota headroom for temporary estimator inputs")
    scratch.mkdir()
    start = utc()
    try:
        out = scratch / "out"
        out.mkdir()
        tape_dir = scratch / "tapes"
        fetch.atomic_json(scratch / "sample.json", sample)
        fetch.atomic_json(out / "universe.json", meta)
        for script in finalize.SCRIPTS:
            code = fetch.blob(script)
            (scratch / script).write_bytes(code)
            sources["frozen_scripts"][script] = sha256(code).hexdigest()
        counts = export_all(tapes, sample, tape_dir, market_pages)
        events = scratch / "events.jsonl.gz"
        for script, args in zip(
            finalize.SCRIPTS,
            [
                (scratch / "sample.json", tape_dir, events),
                (scratch / "sample.json", tape_dir, events, out),
                (out,),
            ],
            strict=True,
        ):
            finalize.frozen_call(scratch / script, args, stage)
            if script == finalize.SCRIPTS[0]:
                for m in sample:
                    (tape_dir / (m["cid"] + ".jsonl.gz")).unlink()
        result = report(
            sample,
            finalize.loadfile(out / "families.json"),
            finalize.loadfile(registered_path),
            finalize.loadfile(out / "summary.json"),
            counts,
            storage,
            sources,
        )
        result["started_utc"] = start
        result["finished_utc"] = utc()
        json_bytes = (
            json.dumps(result, ensure_ascii=False, indent=1, allow_nan=False) + "\n"
        ).encode()
        text = tables(result, (out / "tables.md").read_text()).encode()
        paths = {}
        for name, data in (
            ("families_uncapped.json", json_bytes),
            ("tables_uncapped.md", text),
        ):
            with tempfile.NamedTemporaryFile(dir=fetch.HERE, delete=False) as tmp:
                tmp.write(data)
            os.replace(tmp.name, fetch.HERE / name)
            paths[name] = sha256(data).hexdigest()
        # A pair of public files is complete only when the final receipt matches both hashes.
        fetch.atomic_json(
            stage / "complete.json",
            dict(finished_utc=result["finished_utc"], sha256=paths),
        )
        return dict(
            markets=result["markets"],
            coverage=result["coverage"],
            families_passing=result["families_passing"],
            sha256=paths,
        )
    finally:
        shutil.rmtree(scratch)


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False, indent=2))
