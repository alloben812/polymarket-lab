# Status page of the owner: sources

The page itself is published outside the repository; its address is kept in the session chat and is not written here.

- `status/template.html`: layout (made by a layout agent; the coordinator does not edit it).
- `status/status_data.json`: the plan by stages, conclusions, what is running, what waits for the owner, candidate cards.
- `status/cloud_rows.json`: rows of the block "new work" for the cloud window.
- `status/build_status.py`: builds `status/status.html` from the two data files, from `codex-status.json` (the status file of the other window) and from `reward_market_rows.json`.
- `reward_market_rows.json`: rows of the reward map (item 5.8) used by the page.

Build, from this folder:

```bash
git show origin/codex/release-race:latency/codex-status.json > codex-status.json
```

```bash
cd status && python3 build_status.py "$(TZ=Europe/Belgrade date '+%d.%m, %H:%M')"
```

The coordinator edits only the two data files. `status/status.html` and `codex-status.json` are build products and are not committed.
