"""Main run, phase A: every hour 2026-11-26T00..2026-11-29T23 plus 2026-11-30T00..04 (marks) through s3_fetch_extract.py,
in time order, 2 hours in flight (each downloads one file at a time -> at most 2 downloads in flight); after a 429
(file SLOW exists) one hour in flight. Skips hours with a done file. Stop: kill this process (pkill -f driver_fetch.py);
resume: start it again. Log: data/rewards_yield_map/fetch.log"""
import os, subprocess, time, datetime as dt
ROOT = "/home/user/polymarket-lab/data/rewards_yield_map"
HERE = os.path.dirname(os.path.abspath(__file__))
hours = []
t = dt.datetime(2026, 11, 26)
while t < dt.datetime(2026, 11, 30, 5):
    hours.append(t.strftime("%Y-%m-%dT%H")); t += dt.timedelta(hours=1)
todo = [h for h in hours if not os.path.exists(f"{ROOT}/ext/{h}.done.json")]
running = {}
fails = {}
while todo or running:
    cap = 1 if os.path.exists(f"{ROOT}/SLOW") else 2
    while todo and len(running) < cap:
        h = todo.pop(0)
        lf = open(f"{ROOT}/fetch.log", "a")
        running[h] = subprocess.Popen(["python3", "-I", f"{HERE}/s3_fetch_extract.py", h], stdout=lf, stderr=lf, cwd="/tmp")
    time.sleep(2)
    for h, p in list(running.items()):
        if p.poll() is not None:
            del running[h]
            if p.returncode != 0:
                fails[h] = fails.get(h, 0) + 1
                with open(f"{ROOT}/fetch.log", "a") as lf:
                    lf.write(f"FAIL {h} rc={p.returncode} try={fails[h]}\n")
                if p.returncode == 3:
                    todo = []           # 403 is final for the host
                elif fails[h] < 3:
                    todo.insert(0, h)
with open(f"{ROOT}/fetch.log", "a") as lf:
    lf.write("DRIVER END\n")
