"""Fetch the first 40 Part F candidate hours (sha1 order) one at a time; per hour: file list (names), opening_state, the category files that hold the eligible markets,
extract rows of the eligible markets (extract_f.py), delete the raw files at once. A failed hour is listed and not replaced. Log: data/.../fetch_f.log"""
import sys, os, json, subprocess, shutil, time, csv
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import net
import pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)) + "/"
D = net.D + "/"
BASE = "https://huggingface.co/datasets/chitoyuuri/polymarket-l2-v3-1-archive/resolve/main/v3.1/"
LIST = "https://huggingface.co/api/datasets/chitoyuuri/polymarket-l2-v3-1-archive/tree/main/v3.1/"
G = {"soccer-intl-ml": 105, "nba-ml": 130, "nfl-ml": 180, "cfb-ml": 180, "tennis-ml": 60, "esports-dota2-ml": 60, "esports-cs2-ml": 60}
STEM = {"cfb-ml": "sports.cfb", "esports-dota2-ml": "esports", "esports-cs2-ml": "esports"}
U = pd.read_parquet(D + "universe_all.parquet")
U = U[(U.smt == "moneyline") & U.fam.isin(G)].copy()
U["SG"] = U.S + pd.to_timedelta(U.fam.map(G), unit="m")
plan = json.load(open(D + "candidate_hours_F.json"))[:40]
os.makedirs(D + "exF", exist_ok=True); os.makedirs(D + "rawF", exist_ok=True); os.makedirs(D + "eligF", exist_ok=True)
log = open(D + "fetch_f.log", "a")
def L(s):
    log.write(time.strftime("%H:%M:%SZ ", time.gmtime()) + s + "\n"); log.flush()
failed = []
for rank, tag in enumerate(plan, 1):
    pk = D + f"exF/{tag}.pkl.gz"
    if os.path.exists(pk):
        continue
    h0 = pd.Timestamp(tag.replace("T", " ") + ":00", tz="UTC"); h1 = h0 + pd.Timedelta(hours=1)
    el = U[(U.SG <= h1) & ((U.closed > h0) | U.closed.isna())]
    el.to_csv(D + f"eligF/{tag}.csv", index=False, columns=["cid", "tok0", "tok1", "fam", "slug", "S", "closed"])
    stems = ["sports"] + (["sports.cfb"] if (el.fam == "cfb-ml").any() else []) + (["esports"] if el.fam.isin(["esports-cs2-ml", "esports-dota2-ml"]).any() else [])
    # sports file is always needed (tennis / NBA / NFL / intl soccer) unless every eligible market is cfb or esports
    if el.fam.isin(["cfb-ml", "esports-cs2-ml", "esports-dota2-ml"]).all():
        stems.remove("sports")
    raw = D + f"rawF/{tag}"
    shutil.rmtree(raw, ignore_errors=True); os.makedirs(raw)
    day, hh = tag[:10], tag[11:13]
    try:
        b = net.get(f"{LIST}{day}/{hh}?limit=1000")
        names = [x["path"].split("/")[-1] for x in json.loads(b)] if b else []
        json.dump(names, open(D + f"listing/{tag}.names.json", "w"))
        need = [f"{tag}.opening_state.parquet"]
        for n in names:
            for s in stems:
                if n == f"{tag}.{s}.parquet" or (n.startswith(f"{tag}.{s}.p") and n.endswith(".parquet") and "provenance" not in n and n[len(tag) + len(s) + 2:-8].isdigit()):
                    need.append(n)
        good = bool(names)
        for n in need:
            if n not in names and not n.endswith("opening_state.parquet"):
                continue
            if net.get(f"{BASE}{day}/{hh}/{n}", out=f"{raw}/{n}", timeout=900) is None:
                good = False; L(f"{tag} download failed {n}")
    except net.Forbidden as e:
        L(f"{tag} 403 final for host {e}"); shutil.rmtree(raw, ignore_errors=True); failed.append((tag, "403")); break
    if good:
        r = subprocess.run(["python3", "-I", HERE + "extract_f.py", raw, D + f"eligF/{tag}.csv", pk, ",".join(stems)], capture_output=True, text=True)
        L(f"rank {rank} {tag} stems={stems} eligible={len(el)} extract rc={r.returncode} {r.stdout.strip()[-400:]} {r.stderr.strip()[-300:]}")
        if r.returncode != 0:
            failed.append((tag, "extract")); 
    else:
        failed.append((tag, "download"))
    shutil.rmtree(raw, ignore_errors=True)
L(f"finished; failed={failed}")
json.dump(failed, open(D + "fetch_f_failed.json", "w"))
