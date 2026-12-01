"""Build the owner's public task feed from verified assignments and local counters."""

from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path
import json
import re
import subprocess

from latency.run import DATA, HERE, JOURNAL, write_json

NAME = re.compile(r"^(\d{8}-\d{4}Z)-[\w-]+\.md$", re.ASCII)
INCOMING = re.compile(r"^\d{8}-\d{4}Z-(?:claude|claude-local|astra)-(?:codex|all)-")
SOURCE_URL = "https://github.com/alloben812/polymarket-lab/blob/journal/journal/"
STATE = {"взята", "идёт", "ждёт данных", "сдана"}
# Reconciled the journal through the 22:35 UTC handoff against the assignment
# register (including earlier reminders about work already taken). Open work
# from before this commit stays in the register. Reading a later letter does
# not accept it: it remains queued until its source appears in the register.
QUEUE_BASE = "445cf6f757fecc5257fd19e3d9425b96c5bbee45"
REMOTE = "refs/remotes/origin/journal"
RECIPIENT = re.compile(r"\b(?:codex|кодекс|все|всем|all)\b", re.I)
SELF = re.compile(r"^(?:codex|кодекс[ау]?)$", re.I)
ACTOR = r"(codex|кодекс[ау]?|astra|астр[аеуы]|claude[- ]local)"
DIRECTED = re.compile(
    r"\b" + ACTOR + r"\s*(?:[—:]|,\s*(?:проверь|сделай|выполни|запусти|сними)\b)"
    r"|(?:\b(?:только|поручено|поручаю)\s+|\b(?:задание|поручение|задача)\s+(?:(?:для|к)\s+)?)"
    + ACTOR
    + r"\b",
    re.I,
)
EXPLICIT = re.compile(
    r"^(?:выполнить|действие|сделать|поручение|задание|взять)\b", re.I
)
TARGET_HEADING = re.compile(
    r"^(?:задание (?:для )?(?:codex|кодекс[ау]?)|"
    r"что нужно от (?:codex|кодекс[а]?|C[-‑]\d+)|к твоей живой записи)\b",
    re.I,
)


def moment(value):
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("UTC offset required")
    return stamp.astimezone(UTC)


def timestamp(when):
    return when.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def read_json(path, default):
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return default


def note_read(data, revision, when, scheduled):
    if not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise ValueError("journal commit required")
    interval = timedelta(minutes=15)
    next_time = scheduled + max(1, (when - scheduled) // interval + 1) * interval
    dest = data / "status" / "journal-read.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    write_json(
        dest,
        dict(
            read_revision=revision,
            last_read_utc=timestamp(when),
            next_read_utc=timestamp(next_time),
        ),
    )


def git(journal, *args):
    return subprocess.run(
        ["git", "-C", str(journal), *args],
        capture_output=True,
        text=True,
        timeout=3,
        check=True,
    ).stdout


@lru_cache(maxsize=16)
def new_letters(journal, base, revision):
    paths = git(
        journal,
        "diff",
        "--raw",
        "--abbrev=40",
        "--diff-filter=A",
        base,
        revision,
        "--",
        "journal/",
    )
    return incoming_names(paths)


def incoming_names(paths):
    found = {}
    for row in paths.splitlines():
        metadata, path = row.split("\t", 1)
        p = Path(path)
        if (
            p.parent != Path("journal")
            or not NAME.fullmatch(p.name)
            or not INCOMING.match(p.name)
        ):
            continue
        try:
            source_time(p.name)
        except ValueError:
            continue
        # diff --raw: old mode, new mode, old oid, new oid, status.
        # ls-tree: mode, type, oid. Both come from a pinned local commit.
        fields = metadata.split()
        found[p.name] = fields[3] if metadata.startswith(":") else fields[2]
    return found


def plain(line):
    return (
        re.sub(r"\[(.*?)\]\([^)]*\)", r"\1", line)
        .strip(" #*")
        .replace("**", "")
        .replace("`", "")
        .strip()
    )


def action_title(message):
    lines = [s.strip() for s in message.splitlines() if s.strip()]
    if not lines:
        return None
    fields = re.fullmatch(
        r"от:\s*.+?\s*·\s*кому:\s*(.+?)\s*·\s*нужно:\s*(.+)", lines[0], re.I
    )
    if not fields or not RECIPIENT.search(fields[1]):
        return None
    need = fields[2].strip()
    # Broadcasts may instruct only Astra or Claude-local. Scope in the
    # request field takes precedence over a mention elsewhere in the dispatch.
    header_actors = DIRECTED.findall(need)
    actors = header_actors or DIRECTED.findall("\n".join(lines[1:]))
    if actors and not any(SELF.fullmatch(first or second) for first, second in actors):
        return None
    headings = [
        plain(s.split("**", 2)[1])
        if s.startswith("**") and s.count("**") >= 2
        else plain(s)
        for s in lines[1:]
        if s.startswith(("#", "**"))
    ]
    if not EXPLICIT.match(need):
        # A receipt, an ordinary reply or a protocol update is not a task.
        # In mixed "к сведению и к …" letters, require an explicit work section.
        if need.casefold().startswith("к сведению и к "):
            return next((h[:200] for h in headings if TARGET_HEADING.match(h)), None)
        return None
    if actors and not header_actors:
        # In a joint dispatch surface the sentence addressed to Codex.
        for line in lines[1:]:
            for match in DIRECTED.finditer(line):
                if SELF.fullmatch(match[1] or match[2]):
                    title = plain(line[match.start() :])
                    return title[:200]
    if re.match(r"^взять\b", need, re.I):
        for line in lines[1:]:
            request = re.match(r"^(?:\d+[.)]\s*)?прошу (взять\b.+)", plain(line), re.I)
            if request:
                return request[1].split(". ")[0][:200]
    subject = need.partition("(")[2].rpartition(")")[0]
    if subject and re.match(
        r"подтвер(?:ди|дить)\s+(?:получение|прочтение)\b", subject, re.I
    ):
        return None
    if (
        subject
        and len(subject.split()) >= 2
        and not re.match(r"(?:п\.\s*\d|коротко\b|подробнее\b)", subject, re.I)
    ):
        return plain(subject)[:200]
    title = next((h for h in headings if h), None)
    if title is None:
        title = next(
            (
                plain(s)
                for s in lines[1:]
                if not s.startswith(("Ответ на", "Дополнение к", "Продолжение "))
            ),
            None,
        )
    if title:
        return title[:200]
    tail = EXPLICIT.sub("", need, count=1).strip(" ():.")
    return plain(tail)[:200] if tail else None


@lru_cache(maxsize=512)
def title_from_blob(journal, oid):
    return action_title(git(journal, "cat-file", "blob", oid))


@lru_cache(maxsize=8)
def queued_titles(journal, revision):
    try:
        git(journal, "merge-base", "--is-ancestor", QUEUE_BASE, revision)
    except subprocess.CalledProcessError:
        # A separate journal (such as a newly initialized clone in a test) has
        # no shared handoff. Inspect its current tree once per immutable tip.
        names = incoming_names(
            git(journal, "ls-tree", "-r", revision, "--", "journal/")
        )
    else:
        names = new_letters(journal, QUEUE_BASE, revision)
    out = {}
    for name, oid in names.items():
        title = title_from_blob(journal, oid)
        if title:
            out[name] = title
    return out


def source_time(name):
    match = NAME.fullmatch(name)
    if not match:
        raise ValueError("invalid journal source filename")
    return datetime.strptime(match[1], "%Y%m%d-%H%MZ").replace(tzinfo=UTC)


def queued_row(name, title, sent, now):
    return dict(
        id="journal-" + Path(name).stem,
        title=title,
        source_file=name,
        source_utc=timestamp(sent),
        source_url=SOURCE_URL + name,
        accepted_utc=None,
        accepted_evidence=None,
        accepted_by=False,
        state="в очереди",
        submitted_utc=None,
        submission_file=None,
        counter="Ожидает принятия",
        last_data_utc=None,
        expected=None,
        expected_utc=None,
        is_new=now - sent < timedelta(hours=2),
    )


def build(
    data=DATA, journal=JOURNAL, now=None, assignments=None, observations=None, repo=None
):
    from latency.panel_plan import pending_steps

    now = now or datetime.now(UTC)
    if assignments is None:
        assignments = read_json(HERE / "panel_assignments.json", [])
    if observations is None:
        from latency.panel_progress import progress

        observations = progress(data)
    try:
        processed = (data / "journal-last-read").read_text().strip()
    except FileNotFoundError:
        processed = ""
    receipt = read_json(data / "status" / "journal-read.json", {})
    read_at = receipt.get("last_read_utc")
    due = receipt.get("next_read_utc")
    tasks, backlog, accepted = [], [], set()
    for entry in assignments:
        started = moment(entry["accepted_utc"])
        age = now - started
        if age < timedelta(0):
            continue
        source_file = entry["source_file"]
        accepted.add(source_file)
        observed = observations.get(entry["progress_key"], {})
        submitted = entry.get("submitted_utc")
        if submitted and moment(submitted) > now:
            submitted = None
        state = observed.get("state", "взята")
        if state not in STATE or state == "сдана" and not submitted:
            state = "взята"
        if submitted:
            if now - moment(submitted) >= timedelta(days=1):
                continue
            state = "сдана"
        last = observed.get("last_data_utc")
        count = observed.get("counter", "Нет измерения")
        if entry["progress_key"] == "receipt" and submitted:
            last = submitted
            count = entry.get("counter") or "1 сообщение о сдаче"
        rows = backlog if not submitted and age >= timedelta(days=1) else tasks
        rows.append(
            dict(
                id=entry["id"],
                title=entry["title"],
                source_file=source_file,
                source_utc=timestamp(source_time(source_file)),
                source_url=SOURCE_URL + source_file,
                accepted_utc=timestamp(started),
                accepted_evidence=entry.get("accepted_evidence"),
                accepted_by="не позднее"
                in (entry.get("accepted_evidence") or "").lower(),
                state=state,
                submitted_utc=timestamp(moment(submitted)) if submitted else None,
                submission_file=entry.get("submission_file") if submitted else None,
                counter=count,
                last_data_utc=last,
                expected=observed.get("expected") or entry.get("expected"),
                expected_utc=entry.get("expected_utc"),
                is_new=age < timedelta(hours=2),
            )
        )
    tasks.sort(key=lambda t: (t["accepted_utc"], t["id"]), reverse=True)
    unread = None
    try:
        revision = git(journal, "rev-parse", "--verify", REMOTE + "^{commit}").strip()
        for name, title in queued_titles(journal, revision).items():
            sent = source_time(name)
            if name not in accepted and sent <= now:
                backlog.append(queued_row(name, title, sent, now))
        if re.fullmatch(r"[a-f0-9]{40}", processed):
            unread = sum(
                name not in accepted
                for name in new_letters(journal, processed, revision)
            )
    except (OSError, subprocess.SubprocessError):
        pass
    backlog.sort(
        key=lambda row: (
            row["state"] == "в очереди",
            row["accepted_utc"] or row["source_utc"],
            row["id"],
        ),
        reverse=True,
    )
    return dict(
        generated_utc=timestamp(now),
        timezone="Europe/Belgrade",
        journal=dict(
            last_read_utc=read_at,
            next_read_utc=due,
            unaccepted_messages=unread,
        ),
        tasks=tasks,
        backlog=backlog,
        plan_backlog=pending_steps(repo or data.parent.parent, assignments),
    )
