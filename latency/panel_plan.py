"""Future Codex work explicitly identified in the coordinator's published plan."""

from collections import Counter
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
import re
import subprocess

REF = "refs/remotes/origin/claude/night-candidates-20261127"
TITLE = "Найти источники для отобранных семейств и измерить их опережение рынка"
SOURCE_TITLE = (
    "По семействам с наибольшей добычей найдены источники, сообщающие исход, "
    "и измерено, на сколько секунд они раньше рынка"
)
# These fixed-window studies have registry IDs independent of their plan numbers.
REGISTRY_IDS = {
    "4.2": "macro-jolts",
    "4.3": "macro-jobs",
    "4.4": "source-recording",
    "5.6": "lead3-rerun",
    "5.9": "rewards",
    "5.11": "postgame-paper",
}
WAITING = re.compile(
    r"^(?:жд[её]т|ждут|ожидает(?:ся)?|ожидают(?:ся)?|не начат[аоы]?|"
    r"в очереди|запланирован[аоы]?)\b",
    re.I,
)
STARTED_OR_CLOSED = re.compile(
    r"\b(?:ид[её]т|в работе|выполня[ею]тся|начал[аи]?|начала?сь|уже начат[аоы]?|"
    r"стартовал[аио]?|передан[аоы]?|заверш[её]н[аоы]?|выполнен[аоы]?|сделан[аоы]?|"
    r"сдан[аоы]?|снят[аоы]?|закрыт[аоы]?|приостановлен[аоы]?)\b",
    re.I,
)


def git(repo, *args):
    try:
        result = subprocess.run(
            ["git", "-C", str(repo), *args],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            check=False,
            text=True,
            timeout=2,
        )
    except (OSError, subprocess.TimeoutExpired, UnicodeDecodeError):
        return ""
    return result.stdout.rstrip("\n") if result.returncode == 0 else ""


@lru_cache(maxsize=4)
def planned_rows(repo, revision):
    rows = []
    in_plan = False
    for number, line in enumerate(
        git(repo, "show", revision + ":HANDOFF.md").splitlines(), 1
    ):
        if not line.startswith("|"):
            in_plan = False
            continue
        cells = [s.strip() for s in line.strip().strip("|").split("|")]
        if len(cells) < 4:
            continue
        step, title, owner, status = cells[:4]
        if step in ("№", "#"):
            in_plan = owner == "Кто" and status.casefold().startswith("статус")
        elif in_plan and re.fullmatch(r"\d+(?:\.\d+)+", step):
            rows.append((number, step, title, owner, status))

    counts = Counter(step for _, step, *_ in rows)
    planned = []
    for number, step, title, owner, status in rows:
        if counts[step] != 1:
            continue
        parties = re.findall(r"(?:\([^()]*\)|[^,;()])+", owner.casefold())
        if not any(
            re.fullmatch(r"codex(?:\s*\([^()]*\))?", p.strip()) for p in parties
        ):
            continue
        if not title or not WAITING.match(status):
            continue
        if STARTED_OR_CLOSED.search(status):
            continue
        planned.append((number, step, title, owner, status))
    return planned


def is_assigned(entry, step, source_title, title):
    steps = entry.get("plan_steps") or []
    if isinstance(steps, str):
        steps = [steps]
    if step in steps or entry.get("plan_step") == step:
        return True
    slug = step.replace(".", "-")
    aliases = {step, slug, "plan-" + slug, "plan-" + step}
    if step in REGISTRY_IDS:
        aliases.add(REGISTRY_IDS[step])
    if entry.get("id") in aliases:
        return True
    assigned_title = (entry.get("title") or "").strip()
    if assigned_title in (source_title, title):
        return True
    return bool(
        re.match(
            r"^(?:(?:пункт|этап)\s+)?" + re.escape(step) + r"(?!\.\d)(?:\s|[.,:—–-]|$)",
            assigned_title,
            re.I,
        )
    )


def pending_steps(repo: Path, assignments: list[dict]) -> list[dict]:
    """Read the fetched plan. The full registry supersedes a plan row even after submission."""
    record = git(repo, "log", "-1", "--format=%H %cI", REF, "--", "HANDOFF.md")
    fields = record.split()
    if len(fields) != 2 or not re.fullmatch("[0-9a-f]{40}", fields[0]):
        return []
    revision, published = fields
    when = (
        datetime.fromisoformat(published).astimezone(UTC).isoformat(timespec="seconds")
    )
    result = []
    for line, step, source_title, owner, status in planned_rows(repo, revision):
        title, reason = source_title, status
        if step == "8.2" and source_title == SOURCE_TITLE:
            title = TITLE
            if status.casefold().rstrip(".").replace("ё", "е") == "ждет 8.1":
                reason = (
                    "Координатор ждёт результата пункта 8.1 перед отбором семейств."
                )
        if any(is_assigned(entry, step, source_title, title) for entry in assignments):
            continue
        result.append(
            dict(
                id="plan-" + step.replace(".", "-"),
                plan_step=step,
                title=title,
                state="по плану",
                source_url=f"https://github.com/alloben812/polymarket-lab/blob/{revision}/HANDOFF.md#L{line}",
                source_file="HANDOFF.md · " + step,
                source_utc=when.replace("+00:00", "Z"),
                expected=reason,
                owner=owner,
            )
        )
    return result
