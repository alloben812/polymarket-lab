#!/bin/bash
# Re-run hours whose split category files (.p1/.p2) were processed part by part by the first code version.
D=/home/user/polymarket-lab/data/exchange_sweep_books
S=/home/user/polymarket-lab/studies/gaps/exchange_sweep_books
python3 - > $D/logs/redo_list.txt <<'PY'
import json, glob, re
for f in sorted(glob.glob('/home/user/polymarket-lab/data/exchange_sweep_books/hours/*.done.json')):
    s = json.load(open(f))
    if any(re.search(r'\.p\d+\.parquet', x) for x in s['listed']) and not any('+' in (r.get('file') or '') for r in s['files']):
        print(s['tag'])
PY
for t in $(cat $D/logs/redo_list.txt); do rm -f $D/hours/$t.*; done
cat $D/logs/redo_list.txt | xargs -P 3 -I{} sh -c "python3 -I $S/sweep.py {} >> $D/logs/{}.redo.log 2>&1"
echo REDODONE >> $D/logs/redo.done
