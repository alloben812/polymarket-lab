import sys, json, hashlib, csv, collections
D, CSVP = sys.argv[1], sys.argv[2]
done = [json.loads(l) for l in open(f"{D}/add1/hours_done.jsonl")]
tags = sorted({d["tag"] for d in done if d.get("rc") == 0})
cnt = collections.Counter()
for r in csv.DictReader(open(CSVP)):
    if float(r["dollars_sent"]) > 0:
        cnt[r["t0_utc"][:13].replace(" ", "T")] += 1
cand = sorted(tags, key=lambda t: hashlib.sha1(t.encode()).hexdigest())
pick = [t for t in cand if cnt[t] >= 3][:4]
print(json.dumps({"n_done": len(tags), "pick": pick, "orders": {t: cnt[t] for t in pick},
  "sha1": {t: hashlib.sha1(t.encode()).hexdigest() for t in pick}}))
