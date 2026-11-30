#!/bin/bash
# usage: fetch_hour.sh <YYYY-MM-DDTHH> <raw_root>
# Downloads the hour's opening_state and crypto data file(s) into <raw_root>/<tag>/ (adapted from
# studies/gaps/nhl_repricing_follow/fetch_hour.sh). First tries <tag>.crypto.parquet directly; only if it is absent
# (split into crypto.pN parts) the folder listing is read. Neutral UA, 3 attempts per file, 90 s pause on 429, a 403
# is final. Exit 0 on success, 1 otherwise.
set -u
TAG=$1; ROOT=$2
DAY=${TAG:0:10}; HH=${TAG:11:2}
OUT=$ROOT/$TAG
mkdir -p "$OUT"
UA="research-probe/1.0"
BASE="https://huggingface.co/datasets/chitoyuuri/polymarket-l2-v3-1-archive/resolve/main/v3.1/$DAY/$HH"
get() {  # get <name>; returns 0 ok, 2 not found, 1 failed
  local n=$1 code
  for a in 1 2 3; do
    code=$(curl -s -L -A "$UA" --max-time 900 -w '%{http_code}' -o "$OUT/$n.part" "$BASE/$n")
    if [ "$code" = "200" ] && [ -s "$OUT/$n.part" ]; then mv "$OUT/$n.part" "$OUT/$n"; return 0; fi
    rm -f "$OUT/$n.part"
    echo "get $n http $code attempt $a" >&2
    [ "$code" = "404" ] && return 2
    [ "$code" = "403" ] && return 1
    [ "$code" = "429" ] && sleep 90 || sleep 10
  done
  return 1
}
get "$TAG.opening_state.parquet" || exit 1
get "$TAG.crypto.parquet"; rc=$?
[ $rc = 0 ] && exit 0
[ $rc = 1 ] && exit 1
ok=0
for a in 1 2 3; do
  code=$(curl -s -A "$UA" -w '%{http_code}' "https://huggingface.co/api/datasets/chitoyuuri/polymarket-l2-v3-1-archive/tree/main/v3.1/$DAY/$HH?limit=1000" -o "$OUT/list.json")
  [ "$code" = "200" ] && { ok=1; break; }
  echo "list $TAG http $code attempt $a" >&2
  [ "$code" = "403" ] && exit 1
  [ "$code" = "429" ] && sleep 90 || sleep 10
done
[ $ok = 1 ] || exit 1
NAMES=$(python3 -I -c "import json,sys; print('\n'.join(x['path'].split('/')[-1] for x in json.load(open(sys.argv[1]))))" "$OUT/list.json")
fail=0
for n in $NAMES; do
  if [[ $n =~ ^$TAG\.crypto\.p[0-9]+\.parquet$ ]]; then
    get "$n" || fail=1
  fi
done
ls "$OUT"/*.crypto*.parquet >/dev/null 2>&1 || fail=1
exit $fail
