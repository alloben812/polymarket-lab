#!/bin/bash
# one_hour.sh <tag>: fetch k-1 (prints), k, k+1 under a per-target dir (downloads serialised by flock), replay, delete raw.
set -u
T=$1; A=/home/user/polymarket-lab/studies/gaps/soccer_follow_books/audit; R=/home/user/polymarket-lab/data/soccer_follow_books/audit/raw2/$T
[ -f /home/user/polymarket-lab/data/soccer_follow_books/audit/STOP ] && exit 0
P=$(date -u -d "${T:0:10} ${T:11:2}:00 1 hour ago" +%Y-%m-%dT%H); N=$(date -u -d "${T:0:10} ${T:11:2}:00 1 hour" +%Y-%m-%dT%H)
( flock 9; $A/fetch.sh $T $R open && $A/fetch.sh $N $R open && $A/fetch.sh $P $R noopen ) 9>/home/user/polymarket-lab/data/soccer_follow_books/audit/dl.lock || { echo "$T fetch failed"; rm -rf $R; exit 1; }
cd /tmp && python3 -I $A/repro.py $T $R /home/user/polymarket-lab/data/soccer_follow_books/markets.parquet $A/ev_$T.csv
rm -rf $R
