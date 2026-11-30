#!/bin/bash
# usage: run_one.sh <tag>  — fetch, recompute, delete raw
S=/home/user/polymarket-lab/studies/gaps/nhl_repricing_follow/audit
R=/home/user/polymarket-lab/data/nhl_repricing_follow/audit_raw
W=/home/user/polymarket-lab/data/nhl_repricing_follow/audit_work
T=$1
[ -s $W/ev_$T.json ] && { echo "$T done"; exit 0; }
$S/fetch.sh $T $R || { echo "$T FETCH FAILED"; exit 1; }
python3 -I $S/arecomp.py $R/$T $W/gamma_nhl.json $W/ev_$T.json
rm -rf $R/$T
