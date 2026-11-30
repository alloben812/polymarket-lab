"""Check and merge the re-run event tables (CORRECTION.md).

usage: python3 -I refix_merge.py <fix dir> <original hours dir> <backup dir> <report json>
For every finished re-run job and every re-run category: the new ev table must have the same rows as the old one and
equal values in every column the old file had (nulls equal); the new rt and mk tables must equal the old ones on the
old columns. Only then the old ev file is moved to <backup dir> and the new one copied into the hours dir. rt, mk, nm
files stay as they were. Already merged files (backup present) are skipped.
"""
import glob, json, os, shutil, sys
import numpy as np, pandas as pd


def same(a, b):
    """old table a vs new table b: rows equal, every old column equal; returns list of problems"""
    if len(a) != len(b):
        return [f"rows {len(a)} vs {len(b)}"]
    bad = []
    for c in a.columns:
        if c not in b.columns:
            bad.append(f"missing {c}"); continue
        x, y = a[c], b[c]
        na = x.isna().to_numpy()
        if not (na == y.isna().to_numpy()).all():
            bad.append(f"nulls {c}"); continue
        if pd.api.types.is_numeric_dtype(x) and pd.api.types.is_numeric_dtype(y) and x.dtype != bool:
            if not np.allclose(x[~na].astype(float), y[~na].astype(float), rtol=0, atol=1e-9):
                bad.append(f"values {c}")
        elif not (x[~na].astype(str).to_numpy() == y[~na].astype(str).to_numpy()).all():
            bad.append(f"values {c}")
    return bad


def main():
    fixd, hd, bkd, rep = sys.argv[1:5]
    os.makedirs(bkd, exist_ok=True)
    report = json.load(open(rep)) if os.path.exists(rep) else {"merged": {}, "problems": {}}
    for dj in sorted(glob.glob(f"{fixd}/*.done.json")):
        s = json.load(open(dj)); tag = s["tag"]
        errs = {r["file"]: r["error"] for r in s["files"] if r.get("error")}
        for cat in s["refix_cats"]:
            key = f"{tag}.{cat}"
            if key in report["merged"]:
                continue
            old_ev = f"{hd}/{key}.ev.parquet"; new_ev = f"{fixd}/{key}.ev.parquet"
            if errs or not os.path.exists(new_ev):
                report["problems"][key] = errs or "no new ev file"; continue
            probs = []
            a, b = pd.read_parquet(old_ev), pd.read_parquet(new_ev)
            probs += ["ev " + p for p in same(a, b)]
            for k in ("rt", "mk"):
                fo, fn = f"{hd}/{key}.{k}.parquet", f"{fixd}/{key}.{k}.parquet"
                if os.path.exists(fo) != os.path.exists(fn):
                    probs.append(f"{k} presence"); continue
                if os.path.exists(fo):
                    probs += [f"{k} " + p for p in same(pd.read_parquet(fo), pd.read_parquet(fn))]
            if probs:
                report["problems"][key] = probs; continue
            nconf = int((b["conf"] == True).sum())
            report["merged"][key] = {"rows": len(b), "confirmed": nconf, "old_cols": len(a.columns), "new_cols": len(b.columns),
                                     "pg5_was_missing": "pg_5" not in a.columns, "xg5_was_missing": "xg_5" not in a.columns}
            shutil.move(old_ev, f"{bkd}/{key}.ev.parquet")
            shutil.copy2(new_ev, old_ev)
            report["problems"].pop(key, None)
    json.dump(report, open(rep, "w"), indent=0)
    print("merged", len(report["merged"]), "problems", len(report["problems"]), list(report["problems"].items())[:5])


if __name__ == "__main__":
    main()
