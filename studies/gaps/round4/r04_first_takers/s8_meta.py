import json, glob, os, subprocess, datetime as dt, hashlib
S = "/home/user/polymarket-lab/studies/gaps"
D = "/home/user/polymarket-lab/data/round4_r04_first_takers"
def sha(p): return hashlib.sha256(open(p, "rb").read()).hexdigest()
A = json.load(open(f"{D}/stepA.json"))
done = sorted(os.path.basename(f)[:13] for f in glob.glob(f"{D}/hours/*.done.json"))
allh = [(dt.datetime(2026, 11, 20) + dt.timedelta(hours=i)).strftime("%Y-%m-%dT%H") for i in range(240)]
notp = [h for h in allh if h not in done]
rng = f"{notp[0]} to {notp[-1]} ({len(notp)} hours)" if notp else "none"
ff = []
for f in glob.glob(f"{D}/run_main*.log"):
    ff += [l.strip() for l in open(f) if "FETCH FAILED" in l]
now = subprocess.run(["date", "-u"], capture_output=True, text=True).stdout.strip()
json.dump({"start": "Tue Dec  1 05:41:05 UTC 2026", "end": now, "sha_protocol": sha(f"{S}/round4/r04_first_takers/protocol.md"), "sha_common2": sha(f"{S}/round2/COMMON.md"),
           "sha_common1": sha(f"{S}/round1/COMMON.md"), "not_processed": rng, "fetch_failed": ff or "none",
           "hours_done_total": len(done)}, open(f"{S}/round4/r04_first_takers/out/run_meta.json", "w"), indent=1)
print(open(f"{S}/round4/r04_first_takers/out/run_meta.json").read())
