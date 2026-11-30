"""Replay the two independently discovered date cohorts with the registered receipt-clock engine."""

from collections import Counter, defaultdict
from datetime import UTC, datetime
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import pyarrow as pa
import pyarrow.compute as pc

from latency.book_gate.one_market import Remote
from latency.book_gate.preflight import REVISION
from latency.book_gate.frames import token
from latency.run import write_json
from . import archive, workflow, market_replay
from .semantic import DAYS, OUT
from .semantic_store import (
    RangeCache,
    checkpoint_hour,
    object_sha,
    write_gzip,
    file_sha,
)
from .archive import HOUR


class Trace:
    """Record a bounded digest of all immutable byte ranges without keeping raw pages."""

    def __init__(self, reader, cache):
        self.reader = reader
        self.cache = cache
        self.proof = sha256()
        self.ranges = 0

    def fetch(self, url, limit, byte_range=None):
        # Break wide column spans up so the other archive readers obtain regular slots.
        if byte_range and byte_range[1] - byte_range[0] + 1 > 4 * 1024**2:
            lo, hi, size = byte_range
            return b"".join(
                self.fetch(
                    url,
                    min(4 * 1024**2, hi - s + 1),
                    (s, min(s + 4 * 1024**2 - 1, hi), size),
                )
                for s in range(lo, hi + 1, 4 * 1024**2)
            )
        if byte_range:
            data = self.cache.get(
                url, byte_range, lambda: self.reader.fetch(url, limit, byte_range)
            )
        else:
            data = self.reader.fetch(url, limit, byte_range)
        if byte_range:
            self.proof.update(
                json.dumps(
                    (url.split("/")[-1], byte_range, sha256(data).hexdigest())
                ).encode()
                + b"\n"
            )
            self.ranges += 1
        return data

    @property
    def bytes(self):
        return self.reader.bytes

    @property
    def requests(self):
        return self.reader.requests


class View:
    def __init__(self, remote, ids=None):
        self.remote = remote
        self.metadata = remote.meta
        self.num_row_groups = remote.meta.num_row_groups
        self.ids = ids

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def read_row_group(self, i, columns, use_threads=False):
        if self.ids is not None and set(columns) in (
            {"market", "event_type"},
            {"market"},
        ):
            stat = self.remote.limits(i).get("market")
            kind = self.remote.limits(i).get("event_type")
            can_be_type = (
                not kind
                or not kind.has_min_max
                or any(kind.min <= k <= kind.max for k in archive.KEEP)
            )
            can_match = (
                not stat
                or not stat.has_min_max
                or any(stat.min <= c <= stat.max for c in self.ids)
            )
            if not can_match or not can_be_type:
                fields = {
                    "market": pa.array([], type=pa.binary(32)),
                    "event_type": pa.array([], type=pa.string()),
                }
                # PyArrow 20's indices_nonzero segfaults on a zero-chunk ChunkedArray.
                # Preselection only accesses columns by name. Flat empty Arrow arrays
                # keep both kernels well-defined without inventing a source row.
                return {col: fields[col] for col in columns}
        return self.remote.group(i, columns)


class SparseArchive(archive.Archive):
    def __init__(self, r, update):
        super().__init__(Trace(r, RangeCache(OUT / "ranges")), update)
        self.pointers = {}
        self.token_maps = {}
        self.map_receipts = {}
        self.all_ids = set()
        self.current = set()

    def immutable_size(self, url, expected):
        if url not in self.pointers:
            text = self.reader.fetch(url.replace("/resolve/", "/raw/"), 520).decode(
                "ascii"
            )
            m = re.fullmatch(
                r"version https://git-lfs.github.com/spec/v1\noid sha256:([0-9a-f]{64})\nsize (\d+)\n?",
                text,
            )
            if not m or m[1] != expected:
                raise ValueError(
                    "published Git-LFS pointer disagrees with pinned manifest"
                )
            self.pointers[url] = (m[1], int(m[2]))
        digest, size = self.pointers[url]
        if digest != expected:
            raise ValueError("source descriptor changed")
        return size

    def parquet(self, url, cap, checksum):
        if self.immutable_size(url, checksum) != cap:
            raise ValueError("manifest object size mismatch")
        return View(Remote(self.reader, url, cap), self.current)

    def canonical(self, doc, ids):
        cfg = doc["canonical_token_map"]
        if not re.fullmatch(
            r"v3\.1/maps/canonical-tokens-[\w.-]+\.parquet", cfg["object"]
        ):
            raise ValueError("invalid canonical map object")
        url = archive.ROOT.removesuffix("/v3.1") + "/" + cfg["object"]
        digest = cfg["sha256"]
        if digest not in self.token_maps:
            self.update(stage="canonical_map", file=cfg["object"].split("/")[-1])
            scope = object_sha(
                [REVISION, digest, sorted(cid.hex() for cid in self.all_ids)]
            )
            f = OUT / "maps" / (scope + ".json")
            if f.exists():
                note = json.loads(f.read_bytes())
                expected = note.pop("receipt_sha256")
                if (
                    note["scope"] != scope
                    or object_sha(note) != expected
                    or note["map_sha256"] != digest
                ):
                    raise ValueError("saved canonical token selection changed")
                self.token_maps[digest] = {
                    bytes.fromhex(cid): tuple(pair)
                    for cid, pair in note["pairs"].items()
                }
            else:
                old_proof, old_n = self.reader.proof, self.reader.ranges
                self.reader.proof, self.reader.ranges = sha256(), 0
                try:
                    pairs = self.read_map(url, digest)
                    note = dict(
                        scope=scope,
                        map_sha256=digest,
                        pairs={c.hex(): v for c, v in pairs.items()},
                        requested=len(self.all_ids),
                        missing=len(self.all_ids) - len(pairs),
                        input_ranges=self.reader.ranges,
                        input_range_sha256=self.reader.proof.hexdigest(),
                    )
                finally:
                    self.reader.proof, self.reader.ranges = old_proof, old_n
                expected = object_sha(note)
                f.parent.mkdir(exist_ok=True, parents=True)
                write_json(f, {**note, "receipt_sha256": expected})
                self.token_maps[digest] = pairs
            self.map_receipts[digest] = expected
        return {
            k: v
            for k, v in self.token_maps[digest].items()
            if k in set(ids.to_pylist())
        }

    def read_map(self, url, digest):
        remote = Remote(self.reader, url, self.immutable_size(url, digest))
        # Bind all discovery ids at once. Reading only one column interval per candidate
        # group avoids hashing half a gigabyte of unrelated tokens on each date.
        wanted = pa.array(sorted(self.all_ids), type=pa.binary(32))
        pairs = {}
        for i in range(remote.meta.num_row_groups):
            st = remote.limits(i).get("market")
            if (
                st
                and st.has_min_max
                and not any(st.min <= v <= st.max for v in self.all_ids)
            ):
                continue
            selected = remote.group(
                i, ["market", "canonical_token", "complement_token"]
            )
            for row in selected.filter(
                pc.is_in(selected["market"], value_set=wanted)
            ).to_pylist():
                if row["market"] in pairs:
                    raise ValueError("duplicate canonical token pair")
                pairs[row["market"]] = (
                    token(row["canonical_token"]),
                    token(row["complement_token"]),
                )
        return pairs

    def hour(self, stamp, markets):
        self.current = {bytes.fromhex(m["condition_id"][2:]) for m in markets}
        events, pairs, info = super().hour(stamp, markets)
        info["canonical_selection_sha256"] = self.map_receipts[info["canonical_sha256"]]
        return events, pairs, info


def bounds(r):
    if archive.ARCHIVE_REVISION != REVISION:
        raise ValueError(
            "semantic archive revision does not match its directory listing"
        )
    edges = []
    for day in DAYS:
        raw = r.fetch(
            f"https://huggingface.co/api/datasets/{archive.DATASET}/tree/{REVISION}/v3.1/{day}?limit=100",
            250000,
        )
        hrs = sorted(
            int(x["path"][-2:])
            for x in json.loads(raw)
            if x["type"] == "directory"
            and re.fullmatch(r"\d{2}", x["path"].split("/")[-1])
        )
        if not hrs or max(hrs) > 23 or len(hrs) != len(set(hrs)):
            raise ValueError("unverified two-date archive edges")
        edges.append(dict(day=str(day), hours=hrs, sha256=sha256(raw).hexdigest()))
    return dict(
        start_ms=workflow.START + edges[0]["hours"][0] * HOUR,
        end_ms=workflow.START + (24 + 1 + edges[1]["hours"][-1]) * HOUR,
        listings=edges,
    )


def sources():
    res = workflow.identity()
    root = Path(__file__).resolve().parents[2]
    files = [
        "latency/lead3_archive/semantic.py",
        "latency/lead3_archive/semantic_replay.py",
        "latency/lead3_archive/semantic_store.py",
        "latency/book_gate/part_b_net.py",
        "latency/book_gate/one_market.py",
    ]
    res["semantic_2051_sources"] = {
        f: sha256((root / f).read_bytes()).hexdigest() for f in files
    }
    return res


def seal(day, outputs, manifest, excluded, missing, identity, scope):
    root = OUT / "days"
    dest = root / (str(day) + ".decisions.jsonl.gz")
    write_gzip(dest, outputs)
    receipt = dict(
        day=str(day),
        source=identity,
        scope_sha256=scope,
        markets=len(outputs),
        classes=dict(Counter(o["market"]["semantic_class"] for o in outputs)),
        excluded=excluded,
        missing_hours=missing,
        archive=manifest,
        observations=sum(o["rows_read"] for o in outputs),
        file=dest.name,
        sha256=file_sha(dest),
        missing_canonical=[o["market"]["slug"] for o in outputs if not o["canonical"]],
    )
    write_json(root / (str(day) + ".json"), receipt)
    return receipt


def replay(db, r, update):
    src = sources()
    starts = bounds(r)
    write_json(OUT / "bounds.json", starts)
    arc = SparseArchive(r, update)
    all_rows = [
        json.loads(row[0])
        for row in db.execute("SELECT body FROM markets ORDER BY end_ms,cid")
    ]
    arc.all_ids = {bytes.fromhex(m["condition_id"][2:]) for m in all_rows}
    catalog_scope = object_sha([src, starts, all_rows])
    docs = []
    for day in DAYS:
        receipt = OUT / "days" / (str(day) + ".json")
        if receipt.exists():
            doc = json.loads(receipt.read_bytes())
            if (
                doc["source"] != src
                or doc.get("scope_sha256") != catalog_scope
                or sha256((receipt.parent / doc["file"]).read_bytes()).hexdigest()
                != doc["sha256"]
            ):
                raise ValueError("prior two-date checkpoint changed")
            docs.append(doc)
            continue
        markets, excluded = workflow.eligible(
            [
                m
                for m in all_rows
                if datetime.fromtimestamp(m["end_ms"] / 1000, UTC).date() == day
            ],
            starts,
        )
        events = defaultdict(list)
        pairs = {}
        misses = defaultdict(list)
        hours = []
        count_restored = 0
        for when, members in sorted(workflow.plan(markets, starts).items()):
            label = archive.hour_label(when)
            update(
                stage="archive_hour",
                day=str(day),
                hour=label,
                eligible_markets=len(markets),
                network_bytes=r.bytes,
            )
            if int(label[-2:]) not in next(
                d["hours"] for d in starts["listings"] if d["day"] == label[:10]
            ):
                for m in members:
                    misses[m["condition_id"]].append(label)
                continue
            hour_identity = object_sha(
                [catalog_scope, label, sorted(m["condition_id"] for m in members)]
            )

            def read_hour():
                arc.reader.proof = sha256()
                arc.reader.ranges = 0
                e, p, info = arc.hour(when, members)
                info["range_ledger_hour_sha256"] = arc.reader.proof.hexdigest()
                info["range_count"] = arc.reader.ranges
                return e, p, info

            e, p, info, restored = checkpoint_hour(
                OUT, day, label, hour_identity, read_hour
            )
            count_restored += int(restored)
            update(
                stage="hour_checkpoint",
                day=str(day),
                hour=label,
                checked_hours=len(hours) + 1,
                restored_hours=count_restored,
                range_cache_hits=arc.reader.cache.hits,
                range_cache_misses=arc.reader.cache.misses,
                bytes=r.bytes,
                requests=r.requests,
            )
            for cid, v in e.items():
                events[cid].extend(v)
            for cid, tokens in p.items():
                if cid in pairs and pairs[cid] != tokens:
                    raise ValueError("canonical pair changed")
                pairs[cid] = tokens
            hours.append(info)
        outputs = []
        for m in markets:
            cid = bytes.fromhex(m["condition_id"][2:])
            outputs.append(
                market_replay.run_market(
                    m,
                    pairs.get(cid, (None, None))[0],
                    events.pop(cid, []),
                    misses[m["condition_id"]],
                )
            )
        docs.append(
            seal(day, outputs, hours, excluded, dict(misses), src, catalog_scope)
        )
        aggregate(docs)
    compare_published(OUT / "result.json")
    update(
        stage="complete",
        report=str(OUT / "result.json"),
        bytes=r.bytes,
        requests=r.requests,
    )


def aggregate(docs):
    triggers = []
    hidden = 0
    unmeasured_runs = []
    for doc in docs:
        p = OUT / "days" / doc["file"]
        if sha256(p.read_bytes()).hexdigest() != doc["sha256"]:
            raise ValueError("decision checksum mismatch")
        with gzip.open(p, "rt") as f:
            for line in f:
                o = json.loads(line)
                rows = [
                    {
                        **{
                            k: o["market"][k]
                            for k in (
                                "condition_id",
                                "slug",
                                "semantic_class",
                                "close_ms",
                            )
                        },
                        **v,
                    }
                    for v in o["grids"][0]["rows"]
                    if isinstance(v, dict) and "bbo_match" in v
                ]
                for row in rows:
                    row["view"] = (
                        "native" if row.get("token") == o["canonical"] else "complement"
                    )
                    row["outcome"] = o["market"]["outcomes"][
                        o["market"]["tokens"].index(row["token"])
                    ]
                for v in o["grids"][0]["rows"]:
                    if isinstance(v, list) and v[1] == "unmeasured":
                        unmeasured_runs.append(
                            (v[0], o["market"]["condition_id"], v[2])
                        )
                hidden += sum(o["grids"][0]["bbo"].values()) - len(rows)
                triggers.extend(rows)
    triggers.sort(key=lambda x: (x["t_d"], x["condition_id"]))
    losses = [x for x in triggers if x["status"] == "filled" and x["won"] is False]
    stop = (losses[3]["t_d"], losses[3]["condition_id"]) if len(losses) >= 4 else None
    prefix = [
        x for x in triggers if stop is None or (x["t_d"], x["condition_id"]) <= stop
    ]
    bbo = Counter(
        "matched"
        if r["bbo_match"] is True
        else "mismatch"
        if r["bbo_match"] is False
        else "missing"
        for r in prefix
    )
    cols = (
        "t_d",
        "condition_id",
        "slug",
        "semantic_class",
        "status",
        "ask_at_trigger",
        "token",
        "outcome",
        "view",
        "cost_usd",
        "shares",
        "won",
        "bbo_match",
    )
    report = dict(
        days=[d["day"] for d in docs],
        universe_classes=dict(sum((Counter(d["classes"]) for d in docs), Counter())),
        receipts={d["day"]: d["sha256"] for d in docs},
        observed_loss_count=len(losses),
        observed_fourth_loss=({k: losses[3].get(k) for k in cols} if stop else None),
        prefix_bbo=dict(bbo),
        unlocated_triggers=hidden,
        bbo_ratio=(bbo["matched"] / len(prefix) if prefix else None),
        bbo_meets_97pct=(
            hidden == 0 and bool(prefix) and bbo["matched"] * 100 >= 97 * len(prefix)
        ),
        excluded=[x for d in docs for x in d["excluded"]],
        imperfect_hours=[
            x for d in docs for x in d["missing_hours"] if d["missing_hours"][x]
        ],
        missing_canonical=[x for d in docs for x in d["missing_canonical"]],
        decisions=[{k: r.get(k) for k in cols} for r in triggers],
    )
    unknown_before = sum(
        min(n, (stop[0] - t) // 5000 + 1) if stop else n
        for t, cid, n in unmeasured_runs
        if stop is None or (t, cid) <= stop
    )
    report["unmeasured_polls_through_observed_cutoff"] = unknown_before
    report["independent_data_gate"] = (
        "not_established"
        if (
            not report["bbo_meets_97pct"]
            or unknown_before
            or report["excluded"]
            or report["imperfect_hours"]
            or report["missing_canonical"]
            or len(docs) != 2
        )
        else "passed"
    )
    write_json(OUT / "result.json", report)
    return report


def compare_published(independent_result):
    """Open the earlier comparison ledger only after both new local tapes have been sealed."""
    measured = json.loads(independent_result.read_bytes())
    if measured["days"] != list(map(str, DAYS)):
        raise ValueError("two independent date seals required for comparison")
    path = Path(__file__).with_name("comparison-2037Z.json")
    expected = json.loads(path.read_bytes())["rows"]
    local = {(r["t_d"], r["slug"]): r for r in measured["decisions"]}
    checked = []
    for row in expected:
        at = round(
            datetime.fromisoformat(row["utc"].replace("Z", "+00:00")).timestamp() * 1000
        )
        own = local.get((at, row["slug"]))
        flags = {}
        if own:
            flags["status"] = own["status"] == row["cloud_status"].split(" ", 1)[0]
            prior = [
                v["status"]
                for v in measured["decisions"]
                if v["slug"] == row["slug"] and v["t_d"] < at
            ]
            if "двух missed" in row["cloud_status"]:
                flags["prior_misses"] = prior.count("missed") == 2
            if "после below_min" in row["cloud_status"]:
                flags["prior_below_min"] = "below_min" in prior
            flags["trigger_ask"] = str(own["ask_at_trigger"]) == str(
                row["cloud_trigger_ask"]
            ) or float(own["ask_at_trigger"]) == float(row["cloud_trigger_ask"])
            if row["cloud_winner"] in ("да", "нет"):
                flags["won"] = own["won"] == (row["cloud_winner"] == "да")
            if row["cloud_view"] in ("своя", "свой", "зеркало"):
                flags["view"] = own["view"] == (
                    "native" if row["cloud_view"] in ("свой", "своя") else "complement"
                )
        checked.append(
            dict(
                utc=row["utc"],
                slug=row["slug"],
                cloud_status=row["cloud_status"],
                observed=own,
                fields_equal=flags,
                matched=bool(own) and all(flags.values()),
            )
        )
    write_json(
        OUT / "comparison.json",
        dict(
            independent_result_sha256=sha256(
                independent_result.read_bytes()
            ).hexdigest(),
            published_reference_sha256=sha256(path.read_bytes()).hexdigest(),
            rows=checked,
            observed_fourth_loss=measured["observed_fourth_loss"],
            bbo=measured["prefix_bbo"],
            fixed_scope="2037Z only published one row for some markets; extra local retries are kept in result.json",
        ),
    )
