"""R4-05: run metadata for the report (times, hashes, request counts, memory peaks, checks). Run before s7_report.py; start time and hashes are those recorded in PROGRESS.md."""
import os as _os
_REPO = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), *([".."] * 4)))
import glob, hashlib, json, os, subprocess, datetime as dt
S = (_REPO + "/studies/gaps/round4/r05_birth_favourite")
D = (_REPO + "/data/round4_r05_birth_favourite")
R = (_REPO + "/studies/gaps")
def sha(p): return hashlib.sha256(open(p, "rb").read()).hexdigest()
start = dt.datetime(2026, 12, 1, 8, 4, 57, tzinfo=dt.timezone.utc)
end = dt.datetime.now(dt.timezone.utc)
def peak(path, lo, hi, col):
    m = 0
    for ln in open(path):
        p = ln.split()
        if len(p) > col and lo <= p[0] < hi: m = max(m, int(p[col]))
    return m / 1024
gl = [l for l in open(f"{D}/gamma_requests.log") if " GET " in l]
raw_left = sum(len(fs) for _, _, fs in os.walk(f"{D}/raw")) + (sum(len(fs) for _, _, fs in os.walk(f"{D}/raw_check")) if os.path.exists(f"{D}/raw_check") else 0)
du = subprocess.run(["du", "-sm", D], capture_output=True, text=True).stdout.split()[0]
def cnt(d):
    t = f = 0
    for fn in glob.glob(f"{D}/{d}/*.done.json"):
        j = json.load(open(fn)); t += 1; f += len({x["cat"] for x in j["files"]})
    return t, f
tm, fm = cnt("hours"); tf, ff = cnt("hours_fix")
meta = {"start": "08:04:57", "end": end.strftime("%H:%M:%S"), "minutes": round((end - start).total_seconds() / 60),
        "sha_protocol": sha(f"{R}/round4/r05_birth_favourite/protocol.md"), "sha_common2": sha(f"{R}/round2/COMMON.md"), "sha_common1": sha(f"{R}/round1/COMMON.md"),
        "frozen_at": "08:14:46",
        "c1": json.load(open(f"{S}/out/check_snapshots_replay.json")), "c3": json.load(open(f"{S}/out/check_walks.json")),
        "rss_peak_first_run_mb": max(peak(f"{D}/rss_hi.log", "08:11", "08:35", 1), 0),
        "rss_peak_second_run_mb": peak(f"{D}/rss_max.log", "08:35:00", "09:31:00", 2), "rss_peak_fix_run_mb": peak(f"{D}/rss_max.log", "09:31:30", "23:59", 2),
        "raw_left": raw_left, "data_mb": int(du), "gamma_requests": len(gl), "gamma_esports": 2006,
        "hf_tree": tm + tf, "hf_files": fm + ff, "hf_requests_lower": tm + tf + fm + ff + 20}
json.dump(meta, open(f"{S}/out/run_meta.json", "w"), indent=1)
print(json.dumps(meta, indent=1))
