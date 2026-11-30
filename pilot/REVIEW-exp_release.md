# Independent review of `pilot/exp_release.py` (2026-11-30)

Reviewer: Claude, fresh context. I did not write the runner. Scope: `exp_release.py` (sha256 `09cbeb5a6eae…`, 2,935
lines), the `smoke.py` helpers it calls, the four frozen configs in `pilot/releases/`, the fixtures,
`EXP-RELEASE.md`, `verification-release-2026-11-30.txt`, the study `studies/gaps/econ_release_sniper` (results.md,
audit.md), `AGENTS.md`, `NOTES.md` (update of 2026-11-27 evening). Nothing authenticated was sent; only the pinned SDK
in `pilot/.venv` and public endpoints (gamma, CLOB `/time` and `/books`, data-api v2) were used. My rehearsal ran on a
copy of the program in my scratchpad, so no existing file was touched. No commit, no push.

## Коротко для владельца (простым языком)

- **Вердикт для бумажного теста 1 декабря: можно, после правок (GO WITH FIXES).** Бумажный режим не может отправить
  заявку ни на одном пути. Таблицы «цифра → корзина» я сверил строка за строкой с текстом правил всех 68 рынков
  (8 событий). Все совпадают, и живой список рынков сегодня совпадает с замороженным.
- **Три правки до 1 декабря, каждая на несколько строк.**
  - **M1. Ответы 403 и 429.** Когда сайт отвечает «нельзя» (403) или «слишком часто» (429), программа продолжает
    стучаться 4 раза в секунду до T+180 с. Это сотни запросов. Так легко получить бан адреса ещё до релизов
    4 и 10 декабря. Нужно отступать.
  - **M2. Обнаружение зависит от формулировки.** Программа замечает новую страницу, только если поняла заголовочную
    фразу. Настоящих страниц BLS она не видела. Если в тексте окажется «Job openings were little changed» (вместо
    «was»), обнаружения не будет вовсе. Тогда не запишутся ни время, ни лента сделок, ни стакан, и замер 1 декабря
    пропадёт. Дату релиза программа читает надёжнее, по ней и надо засекать время. Отправка заявок по-прежнему
    требует точного разбора.
  - **M3. Порядок колонок в таблице JOLTS не проверяется.** Если колонки в настоящей таблице стоят иначе, чем
    программа думает, она может взять число год назад вместо октябрьского. Тогда она выберет **не ту корзину**. Я
    это воспроизвёл: 7 655 и 7 744 обе округляются до «7,7 млн», сверка с заголовком проходит, а корзина выходит
    другая. Нужно проверять заголовок колонок.
- **Живой режим пока закрыт.** Кроме условий из `EXP-RELEASE.md` (4 релиза на бумаге, настоящие страницы BLS и так
  далее) есть ошибки в учёте (L1–L7). Главная: принятая биржей заявка, у которой не удалось узнать исполнение,
  считается неисполненной. Тогда покупка не той корзины не включает постоянный стоп. Ещё одна: с флагом
  `--record` запись живой сессии уходит мимо учёта, и все стопы и пределы между релизами перестают работать.

## Verdict

**Paper test on 1 December: GO WITH FIXES** (M1-M3 before the run; each is a small patch below).
**Live mode: NO-GO** until L1-L7 below are fixed, in addition to the author's own preconditions in `EXP-RELEASE.md`
section «Что должно быть правдой…».

What holds today (verified, not taken from the author's report):

- `selftest`: `.venv/bin/python -I exp_release.py selftest` ran offline with exit 0 and printed "136 checks, ALL PASS".
  The 9 real-BLS checks are SKIPPED because no real BLS page is saved.
- Paper cannot post. `RealEnv.post` raises in paper mode (l. 1325). `on_detection` posts only under `self.live and
  dec["send"]` (l. 1676). Paper signs with a throwaway in-memory key (l. 1851-1855).
- Mapping tables. I rebuilt all 8 tables with the program's own `build_table` from gamma data fetched at about
  12:05 UTC. Zero differences against the frozen configs (tokens, condition ids, bounds, inclusivity, titles, questions,
  tick, fee 0.01, `secondsDelay` 0, negRisk). All 4 config hashes verify.
- Rules text, read market by market (one rules text per event, identical across its buckets):

  | event | what the rules resolve on | table | check |
  |---|---|---|---|
  | jolts-job-openings-october-2026 (8) | SA total nonfarm openings, **thousands** ("rounding in the headline will not impact settlement"); tie → higher bracket | `[lo, hi)` in thousands, guard 0.5 | correct; exact boundary skipped (conservative) |
  | november-unemployment-rate-2026 (9) | SA U-3, Table A-15, one decimal, first release only | point, 0.1 | correct; headline = A-15 U-3 |
  | how-many-jobs-added-in-november-2026 (7) | change in total nonfarm payrolls, Employment Situation Summary; tie → higher | `[lo, hi)` in thousands, guard 0.5 | correct; boundaries skipped (conservative) |
  | fed-decision-in-december-… (5) | bps change of the upper bound vs the level before the meeting; non-25 moves rounded **up** | point, unit 25 | correct; non-multiples refused (conservative); prev upper 4 matches the 28 Oct statement |
  | november-inflation-us-monthly (10) | CPI-U m/m **SA**, one decimal | point | correct quantity `cpi_mom_sa` |
  | november-inflation-us-annual (12) | CPI 12-month, **NSA**, one decimal | point | correct `cpi_yoy_nsa` |
  | core-cpi-mom-november-2026 (7) | core m/m SA, one decimal, "not the headline" | point | correct `core_mom_sa` |
  | core-cpi-yoy-november-2026 (10) | core 12-month NSA, one decimal | point | correct `core_yoy_nsa` |

- Documents that must be refused. I wrote my own adversarial documents (offline script; outcomes below), and none
  sends an order:
  - the previous release for each of JOLTS, CPI, Employment and Fed;
  - a document with the new embargo date but a September headline;
  - a truncated download (no Table A, cut mid-row, Fed cut before the decision sentence);
  - JOLTS 7,700 and payrolls 50k exactly on a boundary;
  - headline/table disagreement;
  - a two-decimal CPI figure;
  - an earlier-month sentence placed before the reference month.

  The one wrong-bucket case that does send is M3.
- Rehearsal (my own, on a copy, record in scratchpad). The local server served the September page, then **HTTP 403
  from T-5 s to T+8 s**, then the October page. Results:
  - the market check passed;
  - clock offset 0.077 ± 0.151 s before T and -0.019 ± 0.078 s after (consistent);
  - detection at local T+8.019 s, late bound T+8.092 s; value 7,612 mapped to 7.6M to 7.7M, and the order was
    **refused by the T+1.5 s rule** (correct);
  - no 40-hex address in the record;
  - the tape endpoint `data-api…/v2/trades` answers 200 and returns rows newest first (checked separately).

  During the 403 phase the poller sent **46 requests in 12.8 s (3.6/s)** without backing off (M1). The busiest 1 s
  window held 5 requests (S4).
- Caps on the live path: ticket ≤ 10, floor 5, 2 decimals (l. 196-207); ≤ 4 orders and ≤ 40 USD per decision
  (l. 1039-1044); one order per market across releases through the ledger (l. 1036). Also checked:
  - STOP file at start and before every post (l. 1718);
  - geoblock within 15 min (l. 1720);
  - FLOOR file, plus the balance check against it (l. 1575-1579);
  - own lock plus `exp_bids.live.lock`, which live `exp_fav.py` and `exp_bids.py` also hold (exp_fav l. 1690,
    exp_bids l. 990);
  - final guard on the signed order: BUY, FAK, not post-only, mapped token, no expiry, implied price ≤ 0.95,
    spend ≤ ticket (l. 1056-1073);
  - a rehearsal config is refused in live mode, and live sources must be https.

  All of these are present and on the single path to `env.post`.

## Must-fix before the paper run on 1 December

### M1. No back-off on 403 / 429 / 503: the poller keeps 4 requests/s until T+180 s (politeness, IP ban risk)

`poll_loop` (l. 1622-1646) treats every non-200 answer like a 304: it records it and sleeps the normal gap.
`SourcePoller.fetch` drops `Retry-After` (header filter l. 1185-1186). BLS has already answered 403 to scripted
clients from the lab sandbox (EXP-RELEASE.md l. 113-115). If it does so from the Mac, the program sends about 60
requests in the slow minute and about 720 in the fast 3 minutes. That risks a block of the owner's address before
4 and 10 December. Measured in my rehearsal: 46 requests in 12.8 s of 403.

Patch:

```python
# l. 1185: keep Retry-After
h = {k.lower(): v for k, v in r.headers.items()
     if k.lower() in ("etag", "last-modified", "age", "cache-control", "cf-cache-status", "x-cache", "date",
                      "retry-after")}

# poll_loop, before the loop
n_bad = 0
# poll_loop, right after self.rec("poll", **row) (l. 1644)
if r["code"] in (403, 429, 503):
    n_bad += 1
    ra = str(r["hdr"].get("retry-after") or "")
    wait = max(float(ra) if ra.isdigit() else 0.0, min(30.0, 2.0 ** n_bad))
    if r["code"] == 403 and n_bad >= 5:
        self.rec("source_refused", sync=True, url=src["url"], n=n_bad)
        out(f"  {src['url']}: HTTP 403 x{n_bad}; polling of this source stopped (the site refuses this machine)")
        break
    env.sleep(wait)
    continue
n_bad = 0
```

Add a selftest with a fake poller that answers 403 five times and then expects the loop to end (and one with 429 and
`Retry-After: 3` that expects a 3-second sleep).

### M2. "New document" is decided by the value regexes: a wording change loses the whole measurement

`is_new` needs the reference month, which comes **only** from the headline regex of each BLS parser
(l. 424, 524, 598, `_finish` l. 316-327). The poller calls `on_detection` only when `is_new` is true (l. 1638). Tape
and winner books are recorded only after a detection (l. 1475-1476, 1746-1800). I checked three plausible real
wordings, and each gives `is_new=False`, so there is **no detection at all**:

- `Job openings were little changed at 7.7 million …`. `FLAT` has "was little changed" but not "were little
  changed". The optional "were " is consumed, and the remaining "little changed" is not in the list (l. 288, 593).
- An Employment release that mentions October first, e.g. `Total nonfarm payroll employment declined by 105,000
  in October. Total nonfarm payroll employment rose by 64,000 in November …` (as in the combined release of
  December 2025). `ref_month` is the first hit's month (l. 524), so it becomes October.
- `The CPI-U increased 0.3 percent …` (abbreviated subject).

Wrong buckets are not at stake: nothing is sent. But no BLS parser has ever seen a real page. A missed phrase on
1 December means no detection time, no tape and no books, and the release is lost for the pass rule (4 releases).
Detection should rest on the embargo date, which is the most robust field. Exactness should stay with the values.

Patch (keeps `decide` unchanged: it still refuses `not is_new`):

```python
# Session: helper
def looks_new(self, pr: dict) -> bool:
    want = self.ref.get("release_date")
    return bool(pr["is_new"] or (want and pr.get("release_date") == norm_date(want)))

# preflight l. 1543
if pr is not None and self.looks_new(pr):
# poll_loop l. 1638 / 1642
if self.looks_new(pr) and not src.get("_already_new") and not self.detected.is_set():
    ...
if self.looks_new(pr) and src.get("_already_new"):
```

Also take `ref_month` from the reference-month hit, not the first hit (`r["ref_month"] = mon if mon == want else
r["ref_month"] or mon` in the three BLS parsers). For JOLTS, fall back to `title_month` when no headline matches.
Extend `FLAT` with `were little changed|little changed`. Add selftests for the three wordings above: each must give a
detection with `exact=False` and no order.

### M3. JOLTS Table A column order is assumed, not checked: a wrong bucket passes the headline cross-check

`parse_bls_jolts` takes the **third** thousands figure after `JOB OPENINGS Total` as October (l. 607-619). The
cross-check only requires that it rounds to the headline millions (l. 614-615). The real Table A layout has never been
seen (BLS refuses this sandbox). If the columns are in another order, or a column is added, a different month can
round to the same headline. Reproduced with the program's own parser and decision, frozen JOLTS config, headline
"7.7 million", Table A `7,655 7,523 7,744` (current month first):

```
[jolts table columns in another order (current first), headline 7.7] is_new=True exact=True
    vals={'jolts_openings_k': '7744/1'} SEND=[('openings', '7744', '7.7M to 7.8M')]     # truth 7,655 -> 7.6M to 7.7M
```

This is a wrong-bucket path. It is exactly the failure the audit says erases several right trades. In paper it would
corrupt the "mapped bucket resolved Yes" piece of the pass rule.

Patch: verify the column header before trusting column 3.

```python
# parse_bls_jolts, after m = re.search(...Total...) succeeds (l. 609)
blk = re.search(r"Table A\.(.{0,2000}?)JOB OPENINGS", t)
mons = [month_name(w) for w in re.findall(r"\b([A-Z][a-z]{2,8})\.?(?=[\s|(]|\d|$)", blk.group(1))] if blk else []
mons = [x for x in mons if x]
prev_m = MONTHS[MONTHS.index(want) - 1] if want in MONTHS else None
if not blk or mons[:3] != [want, prev_m, want] or "(p)" not in blk.group(1):
    r["problems"].append(f"Table A level columns {mons[:6]} are not [{want}, {prev_m}, {want}(p)]: column order "
                         f"unverified, value not taken")
```

The synthetic fixtures in `synthetic_bls("jolts", …)` (l. 2317-2320) and the two `SYNTHETIC-jolts-*.htm` files then
need a header line such as `Industry | Oct. | Sept. | Oct. | Oct. | Sept. | Oct. 2025 | 2026 | 2026(p) | …`. If the
real page differs, the patch refuses (nothing sent). With M2 the detection time is still measured. Apply the same idea
to CPI Table A (column 7 = reference month) and Employment Summary tables before they become required (L7).

## Live mode: blockers (in addition to the author's preconditions)

### L1. Uncertain or lagging fills are counted as "no fill": the wrong-bucket halt and the 30 USD stop can be bypassed

`build_ledger` (l. 1117-1150) counts exposure only if `filled_shares > 0` or `outcome in ("unknown", "filled")`. An
`accepted` order (the normal success outcome, l. 1731) is therefore treated as unfilled when:

- the fill query failed (`fill_unknown` row, l. 1812): there is no fill row;
- the account trade list lagged and returned 0 shares;
- the process died during the 120 s tape, before `my_fills` ran (l. 1801-1812).

Also, `D(o.get("cost") or o.get("usd") or 0)` with `cost == "0"` (a string, so truthy) gives a loss of 0 for an
`unknown` order. Reproduced (bucket resolved No in every row):

```
accepted, fill check failed (fill_unknown)        halt=None   loss=0
accepted, fill row shows 0 shares (lagging list)  halt=None   loss=0
unknown, fill row 0 shares                        halt=set    loss=0      <- loss understated
post intent only (killed during post)             halt=None   loss=0      <- see L3
```

Patch: worst case unless the exchange proved a zero match.

```python
for cid, o in orders.items():
    status = o.get("outcome")
    filled = D(o.get("filled_shares") or 0)
    making = D(o.get("making") or 0)                  # USD matched, from the post response
    if status in ("rejected", "refused") and filled == 0:
        continue
    proven_zero = (status == "accepted" and o.get("filled_shares") is not None and filled == 0 and making == 0)
    exposed = filled > 0 or status in ("unknown", "intent") or (status == "accepted" and not proven_zero)
    ...
    cost = max(D(o.get("cost") or 0), making, D(o["usd"]) if status in ("unknown", "intent") or
               (status == "accepted" and o.get("filled_shares") is None) else Decimal(0))
    if rr["yes_won"] is False and exposed:
        wrong.append(cid); loss += cost + D(o.get("fee") or 0)
```

Add selftests for the four rows above.

### L2. `run --live --record FILE` writes the live record outside the ledger's glob

`cmd_run` lets `--record` replace the path (l. 1858-1860). `live_record_files()` globs only
`out/exp-release-*.live.jsonl` (l. 1099-1100). A live session recorded elsewhere is invisible to the next start, which
removes all of these:

- one order per market;
- the "earlier order unresolved" refusal;
- the wrong-bucket halt;
- the 30 USD stop.

Patch: `if a.live and a.record: raise Refusal("--record is for paper/rehearsal only; live records live in out/")`, plus
a selftest.

### L3. No durable intent before `post_order`: a crash between the post and the record leaves no trace

`post_one` writes its `post` row only after `env.post` returns (l. 1728-1741). A kill, power loss or Ctrl+C
(`KeyboardInterrupt` is not an `Exception`, so l. 1739 does not catch it) after the request left the machine loses the
order from the ledger. Patch: before l. 1727, `self.rec("post", sync=True, live=True, condition_id=…, token=…,
usd=…, outcome="intent")`. In `build_ledger`, an `intent` without a later `post` row for the same `condition_id` is
`unknown` (the L1 patch already treats it as exposed). Keep the later row overriding the intent.

### L4. Detection is not atomic: two sources can both detect and post

The guard `not self.detected.is_set()` (l. 1638) is checked in each poll thread. `detected.set()` happens only after
all posts (l. 1679). The spec allows "source or sources", and `poll_loop` already starts one thread per source
(l. 1468-1470). With two sources that change within the same few hundred ms, both threads run `decide` with the same
ledger and both post: double orders, up to 8 and 80 USD. All four configs have one source today, so this is latent.
Patch: a `threading.Lock` plus a boolean `self._claimed` taken at the top of `on_detection`; the second caller records
`late_duplicate` and returns. Alternatively, refuse configs with more than one source in live mode.

### L5. The T+1.5 s rule uses wall time across a minute, with no clock-step detection and no deadline at the post

The offset is measured once at about T-60 s (l. 1521). The detection uses `time.time()` at receive (l. 1655-1660). An
NTP step or a manual clock change in between shifts `late_s` by the step, and nothing notices. The after-detection
offset (l. 1781) is recorded but never compared. The rule is also checked only at detection: fresh signing of every
order (l. 1667-1674) and sequential posts (l. 1677-1678) can push the last post seconds later. Order placement p99
is about 1.4 s per NOTES.md.

Patch:

- at preflight store `(time.time(), time.monotonic())` together with the offset;
- at receive, also take `monotonic()`;
- if the wall and monotonic elapsed times differ by more than 50 ms, record `clock_step` and refuse live;
- in `post_one`, refuse if `wall() - off["lo"] - T > MAX_DETECT_LATE_S + 0.5`;
- in `report`, flag a release whose two offset intervals do not overlap.

### L6. The config hash covers only `tables`

`table_hash(cfg["tables"])` (l. 176-177, 960) does not cover `ref` (`release_date`, `month`, `prev_upper`), `sources`
(URL and parser), `require_cross_check` or `max_rps_per_site`. `prev_upper` decides the FOMC bucket. The parser's
verb/"by" consistency checks catch most errors, but not all. Turning `require_cross_check` off is a silent loosening.
Patch: hash `{"tables", "ref", "sources", "require_cross_check", "max_rps_per_site", "T_utc"}` and re-freeze. For
compatibility, keep `table_sha256` and add `config_sha256`, required in live mode.

### L7. BLS cross-checks advisory, BLS parsers unverified on real pages

Already listed by the author (EXP-RELEASE.md, preconditions 2 and 3). I agree it is a blocker:

- for CPI, a document without Table A still sends all four orders (my "cpi table missing" case);
- for Employment, the Summary-table check is advisory;
- the CPI and Summary-table column positions (l. 496, 556-568) are as unverified as M3.

Required: the 9 saved real BLS pages pass `selftest` section 3, and `require_cross_check: true` is set with a column
header check as in M3.

## Should-fix

- **S1. Report counts "no stale print" as "ahead" (l. 1984-1985, 2004).** `ahead = True if fs is None`. If the winner
  already trades at 0.95 or higher before T (a well-expected number), there is no race to win, yet the release counts
  towards "ahead of the first stale print" on 3 of 4. My rehearsal printed "none on the tape; our detection ahead of
  it: True". Use `None` and print "no stale print (no race)". In the pass rule, count only releases with a stale
  print, or state the count separately. The report reads the record offline, so this can also be fixed after 1 Dec.
- **S2. The would-be fill uses the book at detection plus the round trip.** It does not use the book at detection plus
  order-entry latency (l. 1754-1770). The audit's third weakness is order-entry latency (p99 about 1.4 s today). The
  book loop already keeps all buckets once a second (l. 1591-1610, `books_by_t`). Add fills against the snapshots
  nearest det+0.5 s, det+1.0 s and det+1.5 s to the record and the report.
- **S3. Parser coverage (fail-safe, but it loses releases):**
  - `the unemployment rate, at 4.6 percent, changed little` (the Dec 2025 wording) and `the unemployment rate was
    4.4 percent` are not matched (l. 541-543). Both payroll and rate orders are then refused, because `exact` needs
    both;
  - JOLTS `were little changed` (see M2).
- **S4. Rate window.** The gap is measured from the previous send per source thread (l. 1645-1646). My rehearsal saw
  5 requests in one 1-second window. A per-host token bucket shared by the threads (and by the preflight baseline)
  would make "at most 4 per second per site" strict.
- **S5. One new-but-inexact document ends polling (l. 1638-1641).** If a CDN serves a partial page first, the paper
  run records a non-exact detection and stops. Consider recording the detection, then continuing to poll for up to
  5 s (record only, no second decision) to learn whether a complete page followed.
- **S6.** `load_config` accepts a table frozen 1 s before T. `freeze` requires 10 min (l. 924 vs l. 963). Apply the
  10-minute rule in live mode.
- **S7.** All orders are re-signed before the first post (l. 1667-1674). This adds latency for CPI (4 orders). Sign
  and post one order at a time, or post the pre-signed copies after the guard.
- **S8.** The Fed `release_date` is the first "<date> Federal Reserve issues FOMC statement" on the page (l. 349). A
  sidebar link to the previous statement placed before the header would make a new page not new. That is fail-safe;
  prefer the date nearest the `decided to` sentence.

## Residual risks (after the fixes)

- BLS from the owner's Mac. A 403 there ends the release for the paper test (with M1, politely). Akamai cache
  propagation may put detection after T+0.6 s whatever the code does.
- The CLOB `/time` answer is assumed to be **truncated** to the second (`offset_from_samples`, l. 1372-1384). If the
  server rounds, the bounds are off by up to 0.5 s with no warning. This cannot be checked without a better clock.
- Real layouts: until the 9 BLS pages are saved, every BLS figure rests on synthetic pages written from a description.
  M2 and M3 make a layout surprise fail safe and still measured; they do not make it parse.
- Mapping holds for today's market list (checked about 12:05 UTC). Preflight re-checks titles, questions, tokens and
  delay, but not the rules text. A rules edit after freezing (rare) would go unnoticed. Comparing `rules_sha256` in
  preflight is cheap.
- The "Nex" engine (mid-December) changes the race for everyone. Results from 1-10 December may not carry over.
- The paper test measures detection and mapping, not queue position. The audit's $36-170 a month range stays open
  until live fills exist.

## How I checked (reproducible)

- `cd pilot && .venv/bin/python -I exp_release.py selftest` → "136 checks, ALL PASS", exit 0.
- Gamma events for the 8 slugs fetched at about 12:05 UTC. I rebuilt the tables with `build_table` and diffed them
  field by field against the configs: no differences. I read the rules texts as quoted in the table above.
- Adversarial documents: I imported `exp_release` from a scratch script (proxy variables pointed at a dead port),
  built documents with `synthetic_bls` plus edits and from the real October Fed statement, then called the parser
  and `decide` with the frozen configs. Results:
  - wrong bucket sent: only M3;
  - no detection: "were little changed", October-first Employment, "The CPI-U increased", reworded CPI headline;
  - refused correctly: everything else listed under Verdict.
- `build_ledger` probed with the rows listed in L1.
- Rehearsal on a copy of the program:
  - `make-rehearsal` from `jolts-2026-10.json`;
  - a local server: previous page, then 403 from T-5 s to T+8 s, then the new page;
  - `run`, then `report`.
- `data-api.polymarket.com/v2/trades?condition=…` → 200, rows in descending time order, `start` ignored (the program
  filters by time itself). v1 `/trades` → 410 (retired).
