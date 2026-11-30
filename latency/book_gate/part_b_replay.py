"""Extract every market of the selected archive family-hours and run the two registered measures."""

from collections import Counter, defaultdict
from hashlib import sha256
import json
import pyarrow as pa
import pyarrow.compute as pc
from latency.run import write_json
from .frames import venue_ms
from .part_b_net import protect
from .one_market import Remote, FIELDS
from .opening_history import validate_book
from .part_b_source import (
    TAG,
    index,
    descriptor,
    lookup,
    utc_ms,
    hash_json,
    known_metadata,
)

KINDS = {"book", "price_change", "best_bid_ask", "last_trade_price", "market_resolved"}


def host_tags(family):
    return {TAG[family], "baseball"} if family == "mlb" else {TAG[family]}


def matching_group(remote, i, fields, ids):
    data = remote.group(i, fields)
    return data.filter(pc.is_in(data["market"], value_set=ids))


def _eligible_specs(doc, tags):
    cats = {c for c, ts in doc["sub_tag_rows"].items() if tags & set(ts)}
    return [
        f
        for f in doc["files"]
        if f["role"] == "lean"
        and f["category"] in cats
        and (not f["sub_tag"] or f["sub_tag"] in tags)
    ]


def roster(reader, hour, family, base, doc, sig, tree, *, exhaustive=False):
    tags = host_tags(family)
    idx = hour + ".x_market_index." + doc["generation"][:8] + ".parquet"
    if idx in tree:
        remote = Remote(reader, base + idx, tree[idx]["size"])
        if json.loads(remote.meta.metadata.get(b"manifest_sha256", b'""')) == sig:
            members = defaultdict(set)
            for i in range(remote.meta.num_row_groups):
                t = remote.group(
                    i,
                    ["market", "files"]
                    if exhaustive
                    else ["market", "files", "sub_tag"],
                )
                if not exhaustive:
                    t = t.filter(
                        pc.is_in(t["sub_tag"], value_set=pa.array(sorted(tags)))
                    )
                for row in t.to_pylist():
                    members[row["market"]].update(row["files"])
            return dict(members), "matched_hour_index"
    members = set()
    for f in (
        [x for x in doc["files"] if x["role"] == "lean"]
        if exhaustive
        else _eligible_specs(doc, tags)
    ):
        descriptor(f, tree)
        rem = Remote(reader, base + f["file"], f["size"])
        for i in range(rem.meta.num_row_groups):
            st = rem.limits(i).get("sub_tag")
            if (
                not exhaustive
                and st
                and st.has_min_max
                and not any(st.min <= k <= st.max for k in tags)
            ):
                continue
            t = rem.group(i, ["market"] if exhaustive else ["market", "sub_tag"])
            if not exhaustive:
                t = t.filter(pc.is_in(t["sub_tag"], value_set=pa.array(sorted(tags))))
            members.update(pc.unique(t["market"]).to_pylist())
    # The mismatched index is never used to prune shards. An identified market
    # may have changed category inside the same hour.
    return {cid: None for cid in members}, "direct_lean_scan"


def has_ids(remote, i, ids):
    st = remote.limits(i).get("market")
    return not st or not st.has_min_max or any(st.min <= c <= st.max for c in ids)


def extract(reader, base, doc, tree, members, update):
    ids = pa.array(sorted(members), type=pa.binary(32))
    rows = defaultdict(list)
    sources = []
    specs = {f["file"]: f for f in doc["files"]}
    for name, spec in specs.items():
        if spec["role"] != "lean" or not any(
            s is None or name in s for s in members.values()
        ):
            continue
        descriptor(spec, tree)
        update(stage="replay_events", file=name)
        remote = Remote(reader, base + name, spec["size"])
        prov = None
        for i in range(remote.meta.num_row_groups):
            if not has_ids(remote, i, members):
                continue
            stat = remote.limits(i).get("event_type")
            if (
                stat
                and stat.has_min_max
                and not any(stat.min <= k <= stat.max for k in KINDS)
            ):
                continue
            market = remote.group(i, ["market"])["market"]
            ix = pc.indices_nonzero(pc.is_in(market, value_set=ids))
            if not len(ix):
                continue
            p = specs[name.removesuffix(".parquet") + ".provenance.parquet"]
            if prov is None:
                descriptor(p, tree)
                prov = Remote(reader, base + p["file"], p["size"])
            if prov.meta.num_row_groups != remote.meta.num_row_groups:
                raise ValueError("provenance groups differ")
            t = remote.group(i, FIELDS)
            meta = prov.group(i, ["row_ordinal", "sequence"])
            if t.num_rows != meta.num_rows or not t["row_ordinal"].take(ix).equals(
                meta["row_ordinal"].take(ix)
            ):
                raise ValueError("provenance ordinal mismatch")
            t = t.take(ix).append_column("sequence", meta["sequence"].take(ix))
            for r in t.to_pylist():
                if r["event_type"] in KINDS:
                    rows[r["market"]].append(r)
        sources.append([name, spec["sha256"]])
    opening = [f for f in specs.values() if f["role"] == "opening_state"]
    if len(opening) != 1:
        raise ValueError("one opening state is required")
    f = opening[0]
    descriptor(f, tree)
    remote = Remote(reader, base + f["file"], f["size"])
    fields = {
        "market",
        "asset_id",
        "bids",
        "asks",
        "best_bid",
        "best_ask",
        "book_as_of",
        "book_source",
        "derived",
        "bba_as_of",
        "resolved",
    }
    tops = defaultdict(list)
    for i in range(remote.meta.num_row_groups):
        if not has_ids(remote, i, members):
            continue
        c = remote.group(i, ["market"])
        ix = pc.indices_nonzero(pc.is_in(c["market"], value_set=ids))
        if not len(ix):
            continue
        names = {
            remote.meta.row_group(i).column(j).path_in_schema.split(".")[0]
            for j in range(remote.meta.row_group(i).num_columns)
        }
        t = remote.group(i, fields & names).take(ix)
        for r in t.to_pylist():
            tops[r["market"]].append(r)
    sources.append([f["file"], f["sha256"]])
    return rows, tops, sources


def canonical(rows):
    counts = Counter(r["asset_id"] for r in rows if r["event_type"] == "best_bid_ask")
    order = counts.most_common()
    if not order or (len(order) > 1 and order[0][1] == order[1][1]):
        return None
    return order[0][0]


def causal_open(openings, rows, asset, start):
    s = [r for r in openings if r["asset_id"] == asset and not r.get("derived")]
    if len(s) != 1:
        return None
    r = s[0]

    def carried(as_of, kinds):
        return (
            r.get(as_of) is not None
            and venue_ms(r[as_of]) < start
            and not any(
                v["asset_id"] == asset
                and v["event_type"] in kinds
                and venue_ms(v["timestamp"]) <= start
                for v in rows
            )
        )

    depth = (
        carried("book_as_of", {"book", "price_change"})
        and r.get("bids") is not None
        and r.get("asks") is not None
    )
    quote = carried("bba_as_of", {"best_bid_ask"})
    if not depth and not quote:
        return None
    if depth:
        validate_book(r)
    return dict(
        bids=r["bids"] if depth else None,
        asks=r["asks"] if depth else None,
        best_bid=r.get("best_bid") if quote else None,
        best_ask=r.get("best_ask") if quote else None,
        depth_proven=depth,
        quote_proven=quote,
        resolved=r.get("resolved") is True,
    )


def run_selected(db, reader, selected, out, update, *, exhaustive=False):
    from .part_b_metrics import score_market, summarize

    db.execute(
        """CREATE TABLE IF NOT EXISTS measures(family TEXT,hour TEXT,cid TEXT,digest TEXT NOT NULL,doc TEXT NOT NULL,PRIMARY KEY(family,hour,cid))"""
    )
    total = []
    diagnostic = []
    diagnostic_hours = defaultdict(list)
    all_hours = defaultdict(list)
    coverage = []
    for family, sel in selected.items():
        for nominated in sel["top"]:
            hour = nominated["hour"]
            update(stage="replay_roster", hour=hour, family=family, file=None)
            base, doc, sig, tree = index(reader, hour)
            rank = db.execute(
                "SELECT doc FROM ranked WHERE hour=? AND status='ok'", (hour,)
            ).fetchone()
            if not rank or json.loads(rank[0])["proof"]["manifest_sha256"] != sig:
                raise ValueError("ranking and replay manifests differ")
            all_members, mode = roster(
                reader, hour, family, base, doc, sig, tree, exhaustive=exhaustive
            )
            lookup(db, reader, ["0x" + v.hex() for v in all_members])
            meta = {
                bytes.fromhex(r["cid"][2:]): dict(r)
                for r in known_metadata(
                    db, ["0x" + v.hex() for v in all_members]
                ).values()
            }
            unresolved = [k for k, v in meta.items() if v["family"] == "unknown"]
            keys = sorted(k for k, v in meta.items() if v["family"] == family)
            start = utc_ms(hour)
            for pos in range(0, len(keys), 8):
                protect()
                batch = {
                    k: all_members[k]
                    for k in keys[pos : pos + 8]
                    if not db.execute(
                        "SELECT 1 FROM measures WHERE family=? AND hour=? AND cid=?",
                        (family, hour, meta[k]["cid"]),
                    ).fetchone()
                }
                if not batch:
                    continue
                rows, opens, proof = extract(reader, base, doc, tree, batch, update)
                with db:
                    for cid in batch:
                        stream = rows[cid]
                        c = canonical(stream)
                        result = dict(
                            cid=meta[cid]["cid"],
                            event_slug=meta[cid]["event"],
                            slug=meta[cid]["slug"],
                            category="esports" if family == "lol" else "sports",
                            family=family,
                            start_ms=start,
                            hour=hour,
                            rows_read=len(stream),
                            manifest_sha256=sig,
                            files=proof,
                            roster=mode,
                        )
                        if c is None:
                            result["missing"] = "no_unique_BBO_token"
                        else:
                            opening = causal_open(opens[cid], stream, c, start)
                            result.update(
                                score_market(
                                    stream,
                                    canonical=c,
                                    start_ms=start,
                                    fee_rate=meta[cid]["rate"],
                                    opening=opening,
                                )
                            )
                            early = {
                                r["event_type"]
                                for r in stream
                                if r["asset_id"] == c
                                and venue_ms(r["timestamp"]) + r["recv_lag_ms"]
                                <= start + 5000
                            }
                            depth = bool(opening and opening["depth_proven"])
                            quote = bool(opening and opening["quote_proven"])
                            result["opening_proven"] = depth and quote
                            result["history_available_by_first_quiet_window"] = (
                                depth or "book" in early
                            ) and (quote or "best_bid_ask" in early)
                            if opening and opening["resolved"]:
                                result["missing"] = (
                                    "resolved_opening_with_unknown_settlement_clock"
                                )
                        blob = json.dumps(
                            result,
                            sort_keys=True,
                            separators=(",", ":"),
                            allow_nan=False,
                        )
                        db.execute(
                            "INSERT INTO measures VALUES(?,?,?,?,?)",
                            (
                                family,
                                hour,
                                result["cid"],
                                sha256(blob.encode()).hexdigest(),
                                blob,
                            ),
                        )
            outputs = []
            for r in db.execute(
                "SELECT digest,doc FROM measures WHERE family=? AND hour=? ORDER BY cid",
                (family, hour),
            ):
                if sha256(r["doc"].encode()).hexdigest() != r["digest"]:
                    raise ValueError("score checkpoint changed")
                outputs.append(json.loads(r["doc"]))
            if len(outputs) != len(keys):
                raise ValueError("score checkpoint roster changed")
            covered = [r for r in outputs if not r.get("missing")]
            diagnostic.extend(covered)
            diagnostic_hours[family].append(start)
            whole = (
                not unresolved
                and len(covered) == len(outputs)
                and all(r["history_available_by_first_quiet_window"] for r in covered)
            )
            if whole:
                total.extend(covered)
                all_hours[family].append(start)
            coverage.append(
                dict(
                    family=family,
                    hour=hour,
                    whole_hour=whole,
                    unidentified=len(unresolved),
                    markets=len(keys),
                    canonical_unavailable=len(outputs) - len(covered),
                    opening_unproven=sum(not r["opening_proven"] for r in covered),
                    selection_complete=sel["selection_complete"],
                    score_sha256=hash_json(outputs),
                )
            )
            write_json(
                out / "results.json",
                dict(
                    complete=False,
                    coverage=coverage,
                    summary=summarize(total, hours_by_family=all_hours),
                ),
            )
    write_json(
        out / "results.json",
        dict(
            processing_finished=True,
            complete=exhaustive
            and all(x["selection_complete"] for x in selected.values())
            and all(x["whole_hour"] for x in coverage),
            diagnostic_on_measured_markets=summarize(
                diagnostic, hours_by_family=diagnostic_hours
            ),
            exhaustive_archive_scope=exhaustive,
            selection=selected,
            coverage=coverage,
            summary=summarize(total, hours_by_family=all_hours),
        ),
    )
