#!/bin/bash
# Auditor's loop: fetch one hour, replay it, delete the raw files. usage: arun.sh <data_dir> <tags...>
D=$1; shift; S=$(dirname "$0")
for T in "$@"; do
  [ -s "$D/h_$T.json" ] && continue
  bash "$S/afetch.sh" "$T" "$D/raw" || { echo "$T fetch failed rc=$?"; rm -rf "$D/raw/$T"; continue; }
  python3 -I "$S/ahour.py" "$D/raw/$T" "$D/gamma.jsonl" "$D/btc1s.npz" "$D/h_$T.json" || echo "$T compute failed"
  rm -rf "$D/raw/$T"
done
echo DONE
