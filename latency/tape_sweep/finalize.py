"""Apply the frozen offline estimator to the verified 12,300-market sample."""

from __future__ import annotations
from collections import Counter
import argparse
import fcntl
import gzip
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

if __package__:
    from . import fetch
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import fetch

SCRIPTS = ("s3_events.py", "s4_report.py", "s5_tables.py")


def original_inputs():
    sources = (fetch.DATA / "original_sample.json.gz", fetch.DATA / "universe.json")
    if all(p.is_file() for p in sources):
        return sources
    # The project's existing journal monitor fetches this branch. Only read
    # JSON data from the coordinator, never import the new branch's code.
    revision = subprocess.check_output(
        [
            "git",
            "rev-parse",
            "--verify",
            "origin/claude/night-candidates-20261127^{commit}",
        ],
        cwd=fetch.ROOT,
        text=True,
    ).strip()
    paths = subprocess.check_output(
        ["git", "ls-tree", "-r", "--name-only", revision, "--", fetch.STUDY],
        cwd=fetch.ROOT,
        text=True,
    ).splitlines()
    relevant = [p for p in paths if p.endswith((".json", ".json.gz"))]
    universes = [p for p in relevant if "universe" in Path(p).name.lower()]
    samples = [
        p
        for p in relevant
        if any(
            w in Path(p).name.lower()
            for w in ("sample", "outcome", "resol", "price", "op.")
        )
    ]
    if not universes:
        return None

    def read(path):
        raw = subprocess.check_output(
            ["git", "show", f"{revision}:{path}"], cwd=fetch.ROOT
        )
        return json.loads(gzip.decompress(raw) if path.endswith(".gz") else raw)

    frozen = fetch.sample()
    for universename in universes:
        for samplename in samples:
            try:
                uni, data = read(universename), read(samplename)
                merged = checked_metadata(frozen, data, uni)
            except (ValueError, KeyError, TypeError):
                continue
            tmp = sources[0].with_suffix(".tmp")
            tmp.write_bytes(gzip.compress(json.dumps(merged).encode(), mtime=0))
            tmp.replace(sources[0])
            fetch.atomic_json(sources[1], uni)
            fetch.atomic_json(
                fetch.DATA / "metadata-source.json",
                {"revision": revision, "sample": samplename, "universe": universename},
            )
            return sources
    return None


def checked_metadata(sample, source, universe):
    """Only merge coordinator input with exactly matching condition IDs and frozen metadata."""
    if isinstance(source, list):
        by_id = {m["cid"]: m for m in source}
        if len(by_id) != len(source):
            raise ValueError("duplicate source metadata")
    elif isinstance(source, dict):
        by_id = {cid: {"cid": cid, "op": prices} for cid, prices in source.items()}
    else:
        raise ValueError("unrecognised resolution metadata")
    if set(by_id) != {m["cid"] for m in sample}:
        raise ValueError("resolution metadata must cover exactly the frozen sample")
    merged = []
    for m in sample:
        extra = by_id[m["cid"]]
        for key in ("slug", "fam", "rank", "part"):
            if key in extra and extra[key] != m[key]:
                raise ValueError("frozen metadata mismatch")
        if "op" not in extra:
            raise ValueError("missing original resolution prices")
        merged.append({**m, "op": extra["op"]})
    fam = Counter(m["fam"] for m in sample)
    if (
        set(universe["families"]) != set(fam)
        or sum(row["markets"] for row in universe["families"].values())
        != universe["markets"]
    ):
        raise ValueError("wrong universe/family counts")
    for f, row in universe["families"].items():
        if row["sample_markets"] != fam[f] or row["volume"] < 0:
            raise ValueError("invalid family metadata")
    return merged


def loadfile(path):
    if path.suffix == ".gz":
        with gzip.open(path, "rt") as stream:
            return json.load(stream)
    return json.loads(path.read_text())


def export_tapes(db, sample, out):
    """Write the newest up to 4,000 records in the stable timestamp order expected by s3."""
    out.mkdir(exist_ok=True)
    with (out / "status.tmp").open("w") as log:
        for market in sample:
            fetch.sleep_to(fetch.exclusion_until(time.time(), safety=5))
            cid = market["cid"]
            st = db.execute("SELECT * FROM markets WHERE cid=?", (cid,)).fetchone()
            if not st or not st["done"] or st["cursor"]:
                raise ValueError("incomplete API tape")
            rows = []
            for (data,) in db.execute(
                "SELECT data FROM pages WHERE cid=? AND data IS NOT NULL ORDER BY page",
                (cid,),
            ):
                rows.extend(json.loads(gzip.decompress(data)))
            if len(rows) != min(fetch.RETAIN, st["n"]):
                raise ValueError("missing estimator input")
            rows.sort(key=lambda row: row[0])
            path = out / f"{cid}.jsonl.gz"
            tmp = path.with_suffix(".tmp")
            with gzip.open(tmp, "wt") as fh:
                json.dump(rows, fh, separators=(",", ":"))
            tmp.replace(path)
            rec = {
                "cid": cid,
                "fam": market["fam"],
                "rank": market["rank"],
                "rows": len(rows),
                "truncated": st["n"] > fetch.RETAIN,
                "usd": round(sum(r[3] * r[4] for r in rows), 2),
            }
            log.write(json.dumps(rec) + "\n")
    (out / "status.tmp").replace(out / "status.jsonl")


def disk_used():
    return (
        int(
            subprocess.check_output(
                ["du", "-sk", str(fetch.ROOT / "latency/data")]
            ).split()[0]
        )
        * 1024
    )


def frozen_call(script, args, logdir):
    fetch.sleep_to(fetch.exclusion_until(time.time(), safety=5))
    with (logdir / (script.stem + ".log")).open("w") as log:
        p = subprocess.Popen(
            [sys.executable, "-I", str(script), *map(str, args)],
            stdout=log,
            stderr=log,
            start_new_session=True,
            cwd=logdir,
        )
        try:
            next_check = 0
            while p.poll() is None:
                if time.time() > next_check:
                    if disk_used() >= fetch.DISK_BUDGET - 500_000_000:
                        raise ValueError(
                            "Combined disk allowance reached during frozen calculation"
                        )
                    next_check = time.time() + 15
                end = fetch.exclusion_until(time.time(), safety=5)
                if end:
                    os.killpg(p.pid, signal.SIGSTOP)
                    fetch.sleep_to(end)
                    os.killpg(p.pid, signal.SIGCONT)
                time.sleep(1)
            if p.returncode:
                raise RuntimeError(f"{script.name} exit={p.returncode}")
        except BaseException:
            if p.poll() is None:
                os.killpg(p.pid, signal.SIGKILL)
                p.wait()
            raise


def scaled_table(rows, sample):
    volumes = Counter()
    for m in sample:
        volumes[m["fam"]] += m["vol"] or 0
    lines = [
        "## Основной расчёт по выборке и оценка для всего семейства",
        "",
        "Оборот — сумма прошедших сделок по старой цене через 5–600 секунд после скачка. "
        "Расчётная прибыль тейкеров учитывает последующую цену и комиссию. "
        "Суммы за 90 дней делятся на 90/7 недель. Для каждого показателя "
        "оценка по семейству равна недельной сумме в выборке, умноженной на отношение оборота "
        "семейства к обороту выбранных рынков по Gamma. В выборку вошли крупнейшие рынки. "
        "У части рынков Gamma измеряет оборот в акциях. Этот пересчёт предполагает "
        "одинаковый эффект на единицу оборота у всех рынков и не измеряет возможный заработок.",
        "",
        "Для заявки $50 UB задаёт потолок. Правила R1 и R2 берут цены, известные к пятой секунде, "
        "но отбор события допускает подтверждение скачка до десятой секунды. "
        "Поэтому кандидату нужна проверка по стакану на других рынках с сигналом, известным в момент решения.",
        "",
        "| Семейство | Доля оборота | Оборот 5+ с, выборка | Оборот 5+ с, оценка семейства "
        "| Прибыль тейкеров после комиссии, выборка | Прибыль тейкеров, оценка семейства "
        "| UB $50, потолок выборки | UB оценка | R1 $50 по выборке | R1 оценка | R2 $50 по выборке | R2 оценка |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        family = row["family"]
        total = row["volume_in_family"]
        share = volumes[family] / total if total and volumes[family] else None
        data = [family, f"{share:.2%}" if share else "—"]
        totals = [row["stale_usd_after5s"], row["stale_profit_after5s"]]
        totals.extend(
            row["sims"][f"{rule}|5|50|1"]["pnl"] for rule in ("UB", "R1", "R2")
        )
        for value in totals:
            weekly = value / (90 / 7)
            data.extend([f"{weekly:.2f}", f"{weekly / share:.2f}" if share else "—"])
        lines.append("| " + " | ".join(data) + " |")
    return "\n".join(lines) + "\n\n"


def finish(sample_path, universe_path):
    os.umask(0o077)
    stage = fetch.DATA / "analysis"
    stage.mkdir(exist_ok=True)
    lock = (stage / "lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    db = fetch.connection()
    state = fetch.status(db)
    if state["complete"] != 12300 or state["stop"]:
        raise ValueError(f"Waiting for verified tapes: {state['complete']}/12300")
    sample = checked_metadata(
        fetch.sample(), loadfile(sample_path), loadfile(universe_path)
    )
    # Export contains compact copies of retained rows. Leave headroom for events and output.
    source_size = sum(
        row[0] or 0 for row in db.execute("SELECT sum(length(data)) FROM pages")
    )
    if disk_used() + source_size + 2_000_000_000 >= fetch.DISK_BUDGET:
        raise ValueError("Disk allowance cannot cover frozen calculation")
    tapes = stage / "tapes"
    out = stage / "out"
    out.mkdir(exist_ok=True)
    fetch.atomic_json(out / "universe.json", loadfile(universe_path))
    fetch.atomic_json(stage / "sample.json", sample)
    for script in SCRIPTS:
        (stage / script).write_bytes(fetch.blob(script))
    export_tapes(db, sample, tapes)
    events = stage / "events.jsonl.gz"
    frozen_call(stage / SCRIPTS[0], (stage / "sample.json", tapes, events), stage)
    # s4 consumes status.jsonl, not the compact tapes themselves.
    for market in sample:
        (tapes / (market["cid"] + ".jsonl.gz")).unlink()
    frozen_call(stage / SCRIPTS[1], (stage / "sample.json", tapes, events, out), stage)
    frozen_call(stage / SCRIPTS[2], (out,), stage)
    result = loadfile(out / "families.json")
    summary = loadfile(out / "summary.json")
    if (
        len(result) != 82
        or summary["r_eff"] != 150
        or summary["markets_used"] != 12300
        or summary["markets_failed"]
    ):
        raise ValueError("Incomplete frozen output is unsuitable for publication")
    for row in result:
        # The requested aggregate can be checked without publishing even pseudonymised IDs.
        for wallet in row["top3_wallets"]:
            wallet.pop("w", None)
    tmp = fetch.HERE / "families.tmp"
    tmp.write_text(json.dumps(result, indent=1) + "\n")
    tmp.replace(fetch.HERE / "families.json")
    tables = (out / "tables.md").read_text()
    heading = (
        "# Полная выборка C-8\n\n12 300 рынков, 82 семейства, по 150 рынков на семейство. "
        "Запрошены все страницы каждой ленты. Для сопоставимого расчёта действуют исходные "
        "ограничения протокола, в том числе 4 000 новейших строк на рынок. Доход по известному "
        "постфактум исходу и цене через 10 минут — верхняя граница.\n\n"
    )
    heading += (
        f"API вернул {state['rows_seen']:,} строк, "
        f"полей с повторяющимся набором признаков внутри страницы или на границе — "
        f"{state['indistinguishable_rows']:,}. Транзакция может содержать несколько исполнений. "
        "Без номера исполнения одинаковые поля не доказывают, что строки задвоены. "
        "Частота торгов и концентрация участников относятся к ленте площадки.\n\n"
    )
    tmp = fetch.HERE / "tables.tmp"
    tmp.write_text(heading + scaled_table(result, sample) + tables)
    tmp.replace(fetch.HERE / "tables.md")
    if __package__:
        from .sensitivity import write_report
    else:
        from sensitivity import write_report

    def checkpoint():
        fetch.sleep_to(fetch.exclusion_until(time.time(), safety=15))

    write_report(db, sample, loadfile(universe_path), fetch.HERE, checkpoint)
    print(
        f"Published {len(result)} families, {summary['markets_used']} markets; passing {summary['families_passing']}"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--sample", type=Path, default=fetch.DATA / "original_sample.json.gz"
    )
    p.add_argument("--universe", type=Path, default=fetch.DATA / "universe.json")
    a = p.parse_args()
    finish(a.sample, a.universe)
