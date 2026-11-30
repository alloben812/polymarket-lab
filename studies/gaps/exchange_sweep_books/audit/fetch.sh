#!/bin/bash
# usage: fetch.sh <YYYY-MM-DDTHH> <cat1,cat2,...>   downloads opening_state + the hour's data files of those
# categories (all split parts) into data/exchange_sweep_books/raw/audit/<tag>/
set -u
TAG=$1; CATS=$2
DAY=${TAG:0:10}; HH=${TAG:11:2}
OUT=/home/user/polymarket-lab/data/exchange_sweep_books/raw/audit/$TAG
mkdir -p "$OUT"
UA="research-probe/1.0"
BASE="https://huggingface.co/datasets/chitoyuuri/polymarket-l2-v3-1-archive/resolve/main/v3.1/$DAY/$HH"
curl -s -A "$UA" "https://huggingface.co/api/datasets/chitoyuuri/polymarket-l2-v3-1-archive/tree/main/v3.1/$DAY/$HH?limit=1000" -o "$OUT/list.json"
NAMES=$(python3 -I -c "import json,sys; print('\n'.join(x['path'].split('/')[-1] for x in json.load(open(sys.argv[1]))))" "$OUT/list.json")
want() { local n=$1; for c in ${CATS//,/ }; do
  [[ $n == "$TAG.$c.parquet" || $n == "$TAG.$c.p"[0-9]*".parquet" ]] && return 0; done; return 1; }
for n in $NAMES; do
  if [[ $n == "$TAG.opening_state.parquet" ]] || want "$n"; then
    [ -s "$OUT/$n" ] || curl -s -L --fail -A "$UA" --max-time 900 -o "$OUT/$n" "$BASE/$n"
    echo "got $n $(stat -c %s "$OUT/$n")"
  fi
done
