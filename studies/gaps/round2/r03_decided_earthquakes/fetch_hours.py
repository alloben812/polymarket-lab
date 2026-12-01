"""Fetch the planned archive hours one at a time (<= 40): download <tag>.weather.parquet (+ parts from the list API if the plain file is missing)
and <tag>.opening_state.parquet, extract, delete the raw files at once. Stops fetching after STOP_AT (UTC clock). Log: data/.../fetch_hours.log"""
import sys, os, json, subprocess, shutil, time
sys.path.insert(0, "/home/user/polymarket-lab/studies/gaps/round2/r03_decided_earthquakes")
import net
D = "/home/user/polymarket-lab/data/r03_decided_earthquakes/"
HERE = "/home/user/polymarket-lab/studies/gaps/round2/r03_decided_earthquakes/"
BASE = "https://huggingface.co/datasets/chitoyuuri/polymarket-l2-v3-1-archive/resolve/main/v3.1/"
LIST = "https://huggingface.co/api/datasets/chitoyuuri/polymarket-l2-v3-1-archive/tree/main/v3.1/"
STOP_AT = sys.argv[1] if len(sys.argv) > 1 else "2026-12-01T01:50"
plan = json.load(open(D + "hours_plan.json")) + json.load(open(D + "hours_reserve.json"))
os.makedirs(D + "ex", exist_ok=True)
done = ok = 0
log = open(D + "fetch_hours.log", "a")
def L(s):
    log.write(time.strftime("%H:%M:%SZ ", time.gmtime()) + s + "\n"); log.flush()
for tag in plan:
    if ok >= 40:
        break
    if time.strftime("%Y-%m-%dT%H:%M", time.gmtime()) >= STOP_AT:
        L("stop time reached"); break
    pk = D + f"ex/{tag}.pkl"
    if os.path.exists(pk):
        ok += 1; continue
    raw = D + f"raw/{tag}"
    shutil.rmtree(raw, ignore_errors=True); os.makedirs(raw)
    day, hh = tag[:10], tag[11:13]
    names = [f"{tag}.opening_state.parquet", f"{tag}.weather.parquet"]
    good = True
    try:
        for n in names:
            r = net.get(f"{BASE}{day}/{hh}/{n}", out=f"{raw}/{n}", timeout=900)
            if r is None:
                if n.endswith("weather.parquet"):
                    b = net.get(f"{LIST}{day}/{hh}?limit=1000")
                    parts = [x["path"].split("/")[-1] for x in json.loads(b)] if b else []
                    parts = [p for p in parts if p.startswith(f"{tag}.weather.p") and "provenance" not in p]
                    if parts:
                        for p in parts:
                            if net.get(f"{BASE}{day}/{hh}/{p}", out=f"{raw}/{p}", timeout=900) is None: good = False
                    else:
                        good = False; L(f"{tag} no weather file")
                else:
                    good = False; L(f"{tag} no opening_state")
    except net.Forbidden as e:
        L(f"{tag} 403 final for host {e}"); shutil.rmtree(raw, ignore_errors=True); break
    if good:
        r = subprocess.run(["python3", "-I", HERE + "extract_eq.py", raw, D + "markets_extract.csv", pk], capture_output=True, text=True)
        L(f"{tag} extract rc={r.returncode} {r.stdout.strip()[-200:]} {r.stderr.strip()[-200:]}")
        if r.returncode == 0: ok += 1
    shutil.rmtree(raw, ignore_errors=True)
    done += 1
L(f"finished: ok={ok} tried={done}")
