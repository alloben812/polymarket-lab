#!/bin/bash
# usage: fetch_hour.sh <YYYY-MM-DDTHH> <raw_root>
# Downloads the hour's opening_state and sports data files (all split parts sports.pN; not sports.cfb, not provenance)
# into <raw_root>/<tag>/. Neutral UA. Exit 0 on success, 1 if any file failed after 3 attempts.
set -u
TAG=$1; ROOT=$2
DAY=${TAG:0:10}; HH=${TAG:11:2}
OUT=$ROOT/$TAG
mkdir -p "$OUT"
UA="research-probe/1.0"
BASE="https://huggingface.co/datasets/chitoyuuri/polymarket-l2-v3-1-archive/resolve/main/v3.1/$DAY/$HH"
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
  if [[ $n == "$TAG.opening_state.parquet" || $n == "$TAG.sports.parquet" || $n =~ ^$TAG\.sports\.p[0-9]+\.parquet$ ]]; then
    got=0
    for a in 1 2 3; do
      code=$(curl -s -L -A "$UA" --max-time 900 -w '%{http_code}' -o "$OUT/$n.part" "$BASE/$n")
      if [ "$code" = "200" ] && [ -s "$OUT/$n.part" ]; then mv "$OUT/$n.part" "$OUT/$n"; got=1; break; fi
      echo "get $n http $code attempt $a" >&2
      rm -f "$OUT/$n.part"
      [ "$code" = "403" ] && break
      [ "$code" = "429" ] && sleep 90 || sleep 10
    done
    [ $got = 1 ] || fail=1
  fi
done
ls "$OUT"/*.sports*.parquet >/dev/null 2>&1 || fail=1
exit $fail
