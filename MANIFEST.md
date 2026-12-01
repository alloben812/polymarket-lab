# Evidence snapshots of the working branch

Written 2026-12-01 10:18 UTC by the coordinator window, at commit `42c0141` of `claude/night-candidates-20261127`.

The working branch keeps result tables of the studies out of git (`.gitignore`: `studies/**/out/` and others). They exist only on the disk of the cloud container, which is not kept forever. This branch holds compressed copies so that a fresh container can restore them. Nothing here is code to run.

## Archives

| Archive | Files | Raw size, MB | Archive size, MB | sha256 |
|---|---|---|---|---|
| `gaps-other-and-speed_infra.tar.xz` | 229 | 14.0 | 2.4 | `f6689702b9b2a66d91a914d0ec3c4633653c139aad1666ab7879261a7f8b361b` |
| `gaps-rounds-1-4.tar.xz` | 310 | 22.8 | 2.4 | `d1bd34a14dec733e8c16e4725ea84f2b070f3bb176202b87008e00dcfaea5920` |
| `gaps-soccer_follow_books.tar.xz` | 34 | 38.0 | 4.9 | `e68dcc70ea52457cd478492303a81dd992e48639f11445d4d8562bbbd72c6896` |
| `captures-20261127-20261201.tar.xz` | 87 | 75.9 | 8.1 | `bf492f91e95b431dc4c7443feed6d3c69e845532e7fb2dd7d68cb045228fdd60` |

- `gaps-rounds-1-4`: ignored result files (csv, json, md, txt, small logs) under `studies/gaps/round1` ... `round4`, with their paths.
- `gaps-soccer_follow_books`: the same for `studies/gaps/soccer_follow_books`.
- `gaps-other-and-speed_infra`: the same for every other folder of `studies/gaps` and for `studies/speed_infra`.
- `captures-20261127-20261201`: observations that cannot be downloaded again: the venue reward list as read on 2026-11-27 15:40 UTC and 2026-11-30 20:49 UTC (`reward_lists/`), order books of new and rewarded markets read on 2026-12-01 04:53-05:03 UTC (`books_20261201/`), and the coordinator book checks of 2026-12-01 04:28-05:55 UTC with their scripts and outputs (`bookcheck/`). Public market data only.

## Restore (from the root of a checkout of the working branch)

```bash
git fetch origin +evidence-snapshots:refs/remotes/origin/evidence-snapshots
for a in gaps-rounds-1-4 gaps-soccer_follow_books gaps-other-and-speed_infra; do git show origin/evidence-snapshots:$a.tar.xz | tar -xJf -; done
mkdir -p data/captures && git show origin/evidence-snapshots:captures-20261127-20261201.tar.xz | tar -xJf - -C data/captures
```

The fetch names its target on purpose: in a clone of one branch a plain `git fetch origin evidence-snapshots` does not create `origin/evidence-snapshots`. Checked on 2026-12-01 10:38 UTC in a fresh single-branch clone of the working branch: 573 result files restored, every one byte-identical with the files of the working disk, 87 capture files in place.

The files land at the paths the studies expect; all of them are git-ignored in the working branch.

## Not bundled

| Where | Files | MB | Why |
|---|---|---|---|
| `studies/wallets` | 1510 | 328.5 | tables of the wallet studies are not bundled because of their size; they are re-created by the scripts next to them |
| `pilot/out` | 21 | 20.4 | dry-run and selftest output of the cloud container, not a result |
| `studies/speed_infra` | 1 | 8.8 | raw-like capture or binary intermediate (.gz) |
| `studies/gaps` | 4 | 7.8 | raw-like capture or binary intermediate (.parquet) |
| `studies/speed_infra` | 9 | 4.4 | raw-like capture or binary intermediate (.jsonl) |
| `studies/gaps` | 1 | 0.1 | holds redirect addresses of a site challenge with a network address inside |
| `studies/gaps` | 1 | 0.1 | raw-like capture or binary intermediate (.jsonl) |

Also not bundled: the folder `data/` of the container (about 49 GB of downloaded and extracted public data: hourly order-book archive extracts, trade tapes, public market records, the lab's own live recording of 2026-11-27). The working branch's `HANDOFF.md` lists what is there and how each part is rebuilt. Files of the recorded order-book archive are under a non-commercial licence and are never kept in git.

## Trader addresses in the bundled tables

Ten bundled result files hold public trader addresses exactly as the public trade tape gives them (no names of the lab's owner, no keys): `studies/gaps/tennis_walkover/out/w4_prints.json`, `events_A.json`, `events_B.json`, `s4_tables.txt`; `studies/gaps/rewards_yield_map/out/wallets_daily.csv` and `wallets_table.md` (these two also hold public profile names); `studies/gaps/econ_release_sniper/out/part1.json`; `studies/gaps/copy_trading/out/selected.json`, `selected_typed.json`, `select_log.txt`; `studies/gaps/macro_nonus_race/out/measure.json`. Tables of the same kind are tracked in the working branch itself (`studies/wallets/esports/out`). The archive `captures-20261127-20261201` holds no trader address: its 40-character addresses are service addresses of the venue in market metadata (fields `asset_address`, `assetAddress`, `resolvedBy`, `submitted_by`; eight distinct values).

Corrected 2026-12-01 10:35 UTC: the first text of this file said that no wallet-level table was bundled; that was true only of the folder `studies/wallets`.
