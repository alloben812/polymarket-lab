"""Pinned book archive slices and Gamma identities for the C-6(b) family-hour sweep."""

from collections import Counter
from datetime import datetime, UTC, timedelta
from decimal import Decimal
from hashlib import sha1, sha256
import json
from pathlib import Path
import re
from urllib.parse import urlencode

import pyarrow as pa
import pyarrow.compute as pc
from pmlab.fees import market_rate
from .one_market import Remote, might
from .preflight import DATASET, REVISION, ROOT

TAG = {"lol": "league-of-legends", "mlb": "mlb"}
START = datetime(2026, 10, 1, tzinfo=UTC)
ENDS = {
    "lol": datetime(2026, 11, 11, tzinfo=UTC),
    "mlb": datetime(2026, 11, 1, tzinfo=UTC),
}
PROTO = "97e1b3f"
API = "https://huggingface.co/api/datasets/" + DATASET + "/tree/" + REVISION + "/v3.1/"
INDEX_RESPONSE_LIMIT = 4_000_000
MANIFEST_SIZE_LIMIT = 16_000_000
GAMMA = "https://gamma-api.polymarket.com/markets"
MENTION = re.compile(r"(?<![a-z0-9])(say|says|said|mention|mentions)(?![a-z0-9])")


def hours():
    h = START
    while h < max(ENDS.values()):
        yield h.strftime("%Y-%m-%dT%H"), [k for k, v in ENDS.items() if h < v]
        h += timedelta(hours=1)


def utc_ms(hour):
    return round(datetime.fromisoformat(hour).replace(tzinfo=UTC).timestamp() * 1000)


def hash_json(obj):
    return sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def index(r, hour):
    loc = hour[:10] + "/" + hour[11:]
    base = ROOT + "/" + loc + "/"
    listing = json.loads(r.fetch(API + loc + "?limit=1000", INDEX_RESPONSE_LIMIT))
    if len(listing) >= 1000:
        raise ValueError("archive listing reached pagination limit")
    tree = {v["path"].split("/")[-1]: v for v in listing if v["type"] == "file"}
    name = hour + ".manifest.json"
    spec = tree.get(name)
    if spec is None:
        # Preserve the runner's historical HTTP 404 / missing-hour checkpoint.
        r.fetch(base + name, INDEX_RESPONSE_LIMIT)
        raise ValueError("archive manifest missing from pinned directory listing")
    if spec["path"] != f"v3.1/{loc}/{name}":
        raise ValueError("wrong archive manifest path")
    size = spec["size"]
    if type(size) is not int or not 0 < size <= MANIFEST_SIZE_LIMIT:
        raise ValueError(f"archive manifest size outside bounded read: {size}")
    if size <= INDEX_RESPONSE_LIMIT:
        doc = r.fetch(base + name, size)
    else:
        doc = bytearray()
        for start in range(0, size, INDEX_RESPONSE_LIMIT):
            end = min(start + INDEX_RESPONSE_LIMIT, size)
            part = r.fetch(base + name, end - start, (start, end - 1, size))
            if len(part) != end - start:
                raise ValueError("incomplete archive manifest range")
            doc.extend(part)
    digest = sha256(doc).hexdigest()
    if spec.get("lfs"):
        matches = (
            digest == spec["lfs"].get("oid") and spec["lfs"].get("size", size) == size
        )
    else:
        blob = sha1(f"blob {size}\0".encode())
        blob.update(doc)
        matches = blob.hexdigest() == spec.get("oid")
    if len(doc) != size or not matches:
        raise ValueError("archive manifest differs from pinned Git object")
    m = json.loads(doc)
    if (
        m["hour"] != loc
        or m["layout_check"] != "PASS"
        or not isinstance(m.get("sub_tag_rows"), dict)
    ):
        raise ValueError("archive manifest hour, layout or tag coverage is invalid")
    return base, m, digest, tree


def descriptor(f, tree):
    name = f["file"]
    if (
        Path(name).name != name
        or name not in tree
        or tree[name]["size"] != f["size"]
        or tree[name].get("lfs", {}).get("oid") != f["sha256"]
    ):
        raise ValueError("manifest object does not match immutable Git object metadata")


def family_for(row):
    slug = row["slug"].lower()
    tags = {
        str(t.get("slug", "")).lower()
        for obj in [row, *row.get("events", [])]
        for t in (obj.get("tags") or [])
    }
    if MENTION.search(slug) or any("mention" in t for t in tags):
        return "other"
    return next((family for family in TAG if slug.startswith(family + "-")), "other")


def known_metadata(db, cids):
    wanted = sorted(set(cids))
    out = {}
    for pos in range(0, len(wanted), 300):
        batch = wanted[pos : pos + 300]
        cols = ",".join("?" for _ in batch)
        for r in db.execute(f"SELECT * FROM metadata WHERE cid IN ({cols})", batch):
            out[r["cid"]] = dict(r)
    return out


def lookup(db, reader, cids):
    known = known_metadata(db, cids)
    want = sorted(set(cids) - known.keys())
    for pos in range(0, len(want), 30):
        pending = set(want[pos : pos + 30])
        for closed in ["true", "false"]:
            if not pending:
                break
            query = [("closed", closed), ("include_tag", "true"), ("limit", "100")] + [
                ("condition_ids", x) for x in sorted(pending)
            ]
            response = json.loads(
                reader.fetch(GAMMA + "?" + urlencode(query), 8_000_000)
            )
            if not isinstance(response, list) or len(response) > len(pending):
                raise ValueError("unbounded Gamma identity response")
            with db:
                for r in response:
                    cid = r["conditionId"].lower()
                    if cid not in pending or not r.get("slug"):
                        raise ValueError("Gamma identity mismatch")
                    pending.remove(cid)
                    event = (r.get("events") or [{}])[0].get("slug") or re.sub(
                        r"(-\d{4}-\d{2}-\d{2}).*$", r"\1", r["slug"]
                    )
                    rate = market_rate(r)
                    db.execute(
                        "INSERT INTO metadata VALUES(?,?,?,?,?)",
                        (
                            cid,
                            family_for(r),
                            r["slug"],
                            event,
                            0.05 if rate is None else rate,
                        ),
                    )
        # A missing identity is never silently assigned from its tag.
        with db:
            db.executemany(
                "INSERT INTO metadata VALUES(?,'unknown',NULL,NULL,NULL)",
                [(cid,) for cid in pending],
            )


def _might_tag(stat, tags):
    return (
        not stat or not stat.has_min_max or any(stat.min <= k <= stat.max for k in tags)
    )


def get_trade_totals(
    reader, hour, active, update=lambda **kw: None, *, all_categories=False
):
    base, m, manifest, tree = index(reader, hour)
    # Check every category carrying any requested source tag, including pop culture
    # or uncategorised. Gamma slug/mentions resolve cases sharing a tag with a league.
    tags = {TAG[k] for k in active}
    if "mlb" in active:
        tags.add("baseball")
    categories = {cat for cat, hist in m["sub_tag_rows"].items() if set(hist) & tags}
    if all_categories:
        categories = {f["category"] for f in m["files"] if f["role"] == "lean"}
    data = {}
    files = []
    for f in m["files"]:
        if (
            f["role"] != "lean"
            or f["category"] not in categories
            or (not all_categories and f.get("sub_tag") and f["sub_tag"] not in tags)
        ):
            continue
        descriptor(f, tree)
        update(file=f["file"], stage="ranking_turnover")
        remote = Remote(reader, base + f["file"], f["size"])
        if remote.meta.num_row_groups != f["row_groups"]:
            raise ValueError("row group count differs")
        groups = []
        for i in range(remote.meta.num_row_groups):
            stats = remote.limits(i)
            if not might(stats.get("event_type"), "last_trade_price") or (
                not all_categories and not _might_tag(stats.get("sub_tag"), tags)
            ):
                continue
            fields = {"event_type", "market", "price", "size"}
            if not all_categories:
                fields.add("sub_tag")
            t = remote.group(i, fields)
            mask = pc.equal(t["event_type"], "last_trade_price")
            if not all_categories:
                mask = pc.and_(
                    mask, pc.is_in(t["sub_tag"], value_set=pa.array(sorted(tags)))
                )
            matched = t.filter(mask)
            groups.append([i, matched.num_rows])
            # Arrow retains the publisher's base-10 decimal precision.
            for r in matched.to_pylist():
                p, z = r["price"], r["size"]
                if (
                    p is None
                    or z is None
                    or not (0 <= p <= 1 and z > 0)
                    or len(r["market"]) != 32
                ):
                    raise ValueError("invalid archived trade quantity or identity")
                cid = "0x" + r["market"].hex()
                rec = data.setdefault(cid, [Decimal(0), 0])
                rec[0] += p * z
                rec[1] += 1
        files.append(dict(name=f["file"], sha256=f["sha256"], trade_groups=groups))
    if categories - set(f["category"] for f in m["files"] if f["role"] == "lean"):
        raise ValueError("missing a category named in archive tag counts")
    published_trades = (
        m["products"]["last_trade_price"]["row_count"]
        if "last_trade_price" in m["products"]
        else 0
    )
    if all_categories and sum(n for _, n in data.values()) != published_trades:
        raise ValueError(
            "cross-category trade prints do not reconcile with the hour manifest"
        )
    return data, dict(
        archive_trade_rows=published_trades,
        manifest_sha256=manifest,
        files=files,
        categories=sorted(categories),
        declared_candidate_tags=sorted(tags),
    )


def rank_hour(db, reader, hour, active, update, *, all_categories=False):
    rows, proof = get_trade_totals(
        reader, hour, active, update, all_categories=all_categories
    )
    update(stage="classifying_trade_markets")
    lookup(db, reader, rows)
    metadata = known_metadata(db, rows)
    dollars = Counter()
    trades = Counter()
    for cid, (usd, n) in rows.items():
        fam = metadata[cid]["family"]
        dollars[fam] += usd
        trades[fam] += n
    result = dict(
        hour=hour,
        scope="all_archive_trades" if all_categories else "archive_family_tags",
        active=active,
        usd={k: str(dollars[k]) for k in [*active, "other", "unknown"]},
        trade_rows={k: trades[k] for k in [*active, "other", "unknown"]},
        market_count=len(rows),
        observed_cid_totals_sha256=hash_json(
            {cid: [str(x), n] for cid, (x, n) in rows.items()}
        ),
        proof=proof,
        revision=REVISION,
    )
    return result
