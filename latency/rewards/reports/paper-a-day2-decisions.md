# Счёт А. Доступность цен во вторые сутки

С 1 декабря 22:11 до 2 декабря 22:11 UTC запечатаны все **1 440** минутных решений. Минуту 2 декабря 22:11 исключаем. Обе модели счёта А получают одну корзину и одни входные цены. В **1 363** минутах правила допустили к котированию хотя бы один рынок. В остальных 77 минутах было три разных ситуации.

| Состояние решения | Минут |
|---|---:|
| В корзине есть рынок, допущенный к котированию | 1 363 |
| Корзина непустая, цена хотя бы одного рынка известна, допущенных рынков нет | 3 |
| Корзина непустая, ни у одного выбранного рынка нет цены | 14 |
| В почасовой корзине нет рынков | 60 |

В 108 разных контрактах было **13 620** сочетаний выбранного рынка и минуты решения. Каждое сочетание посчитано один раз. Под ценой понимается сохранённая средняя цена стакана (`mid`). Правила дополнительно проверяют ставку награды, размер и допустимые цены заявок и состояние рынка. Допуск означает возможность передать решение модели выставления заявок. Результаты постановок, исполнений и начислений учитываются отдельно. [Правила отбора](../quoter_selection.py) · [Стандартный отчёт счёта](paper-a-day-2.md)

| Что известно о выбранном рынке | На минуту решения | На отдельный исходный снимок |
|---|---:|---:|
| Цена известна, рынок допущен | 13 117 | 11 183 |
| Цена известна, правила отклонили рынок | 301 | 268 |
| Двусторонние цены расходятся, согласованной цены нет | 12 | 10 |
| У выбранного рынка отсутствует строка в решении | 190 | 136 |
| Всего | **13 620** | **11 597** |

С ценой отклонена 301 строка. В 138 зарегистрирована недопустимая цена заявки, в 113 ставка награды ниже порога, в 25 отсутствует необходимая сторона с достаточным размером, в 25 статус рынка не подтверждает возможность котирования. В 12 строках без согласованной цены записана причина `mirror_mismatch`. В 62 из 108 рынков цена была известна каждую минуту, когда они входили в корзину.

Использовано **1 228 разных исходных минутных снимков**. Из них 1 016 использованы однократно и 212 — в двух решениях. Для 846 решений взят снимок за предыдущую минуту, для 594 — за две минуты до решения. При повторном использовании пары «тот же рынок и тот же снимок» категория допуска ни разу не изменилась.

За период было 24 новых почасовых отбора: 22 раза выбраны десять рынков, один раз — семь, один раз корзина осталась пустой. Ещё 49 минут в начале периода использовали корзину из десяти рынков, отобранную 1 декабря в 22:00.

| Пример 2 декабря, UTC | Что сохранилось |
|---|---|
| 19:46 | В снимке 19:44 оба списка полны и есть пары книг для 240 рынков площадки. Среди десяти выбранных рынков счёта А нет ни одной сохранённой цены. |
| 20:00–20:59 | Отбор 20:00 использовал снимок 19:58. Полон только первый из двух списков, пар книг нет. Корзина осталась пустой на все 60 минут. |
| 21:29 и 21:30 | Семь выбранных рынков. Оба решения используют один неполный снимок 21:28. Ни одной цены в обоих решениях. |
| 22:00–22:10 | После отбора десяти рынков в каждой из 11 минут до границы суток был хотя бы один допущенный рынок. |

<details>
<summary>Покрытие по каждому из 108 рынков</summary>

В строке указано название контракта из каталога. Все числа в таблице относятся к разным минутам его нахождения в корзине. Полный идентификатор каждого контракта выводит команда ниже.

| Рынок | Минут выбран | Допущен | С ценой, отклонён | Строки нет | Цены расходятся |
|---|---:|---:|---:|---:|---:|
| bernard-cazeneuve-drops-out-of-french-presidential-election-by-february-28 | 300 | 292 | 1 | 6 | 1 |
| dario-amodei-announced-resignation-or-removal-by-june-30-2027 | 60 | 60 | 0 | 0 | 0 |
| dominique-de-villepin-drops-out-of-french-presidential-election-by-february-28 | 120 | 100 | 11 | 0 | 9 |
| edouard-philippe-drops-out-of-french-presidential-election-by-february-28 | 180 | 174 | 1 | 5 | 0 |
| fabien-roussel-drops-out-of-french-presidential-election-by-february-28 | 60 | 60 | 0 | 0 | 0 |
| highest-temperature-in-buenos-aires-on-december-3-2026-24c | 60 | 58 | 1 | 0 | 1 |
| highest-temperature-in-buenos-aires-on-december-3-2026-25c | 229 | 225 | 2 | 2 | 0 |
| highest-temperature-in-buenos-aires-on-december-4-2026-29c | 60 | 13 | 47 | 0 | 0 |
| highest-temperature-in-buenos-aires-on-december-4-2026-30c | 180 | 180 | 0 | 0 | 0 |
| highest-temperature-in-buenos-aires-on-december-4-2026-31c | 120 | 120 | 0 | 0 | 0 |
| highest-temperature-in-busan-on-december-3-2026-20c | 60 | 60 | 0 | 0 | 0 |
| highest-temperature-in-busan-on-december-4-2026-17c | 240 | 240 | 0 | 0 | 0 |
| highest-temperature-in-busan-on-december-4-2026-18c | 120 | 120 | 0 | 0 | 0 |
| highest-temperature-in-munich-on-december-3-2026-neg-1c | 60 | 60 | 0 | 0 | 0 |
| highest-temperature-in-munich-on-december-4-2026-0c | 60 | 59 | 1 | 0 | 0 |
| highest-temperature-in-munich-on-december-4-2026-1c | 120 | 113 | 7 | 0 | 0 |
| highest-temperature-in-seoul-on-december-4-2026-10c | 180 | 180 | 0 | 0 | 0 |
| highest-temperature-in-seoul-on-december-4-2026-11c | 60 | 60 | 0 | 0 | 0 |
| highest-temperature-in-tokyo-on-december-4-2026-18c | 60 | 60 | 0 | 0 | 0 |
| ilhan-omar-arrested-by-june-30-2027 | 289 | 281 | 3 | 5 | 0 |
| ilhan-omar-federally-charged-by-june-30-2027 | 169 | 166 | 1 | 2 | 0 |
| karim-bouamrane-drops-out-of-french-presidential-election-by-december-31 | 120 | 120 | 0 | 0 | 0 |
| lowest-temperature-in-hong-kong-on-december-3-2026-21c | 60 | 60 | 0 | 0 | 0 |
| lowest-temperature-in-hong-kong-on-december-3-2026-22c | 180 | 180 | 0 | 0 | 0 |
| lowest-temperature-in-hong-kong-on-december-4-2026-23c | 120 | 101 | 19 | 0 | 0 |
| marine-le-pen-drops-out-of-french-presidential-election-by-february-28 | 120 | 120 | 0 | 0 | 0 |
| natacha-polony-drops-out-of-french-presidential-election-by-february-28 | 60 | 60 | 0 | 0 | 0 |
| netanyahu-out-by-december-13-2026 | 60 | 60 | 0 | 0 | 0 |
| netanyahu-out-by-december-20-2026 | 71 | 62 | 7 | 2 | 0 |
| netanyahu-out-by-december-6-2026 | 120 | 120 | 0 | 0 | 0 |
| next-new-zealand-government-formed-by-december-15-2026 | 480 | 476 | 0 | 4 | 0 |
| next-new-zealand-government-formed-by-december-31-2026 | 780 | 772 | 4 | 4 | 0 |
| sydney-sweeney-confirmed-converted-to-judaism-before-2028 | 60 | 60 | 0 | 0 | 0 |
| taylor-swift-pregnant-before-2028 | 240 | 219 | 17 | 4 | 0 |
| taylor-travis-divorce-before-2028 | 120 | 113 | 5 | 2 | 0 |
| us-x-iran-effective-ceasefire-continues-through-december-15-20261130 | 60 | 55 | 3 | 2 | 0 |
| us-x-iran-effective-ceasefire-continues-through-december-31-20261130 | 60 | 57 | 1 | 2 | 0 |
| will-186-187-deputies-vote-yes-in-feijoo-first-investiture-vote | 300 | 300 | 0 | 0 | 0 |
| will-above-the-below-opening-weekend-box-office-be-less-than-1m | 191 | 188 | 1 | 2 | 0 |
| will-anubis-be-the-most-banned-map-at-pgl-major-singapore-2026 | 120 | 120 | 0 | 0 | 0 |
| will-artificial-score-at-least-92-on-the-rotten-tomatoes-tomatometer-20270111 | 60 | 60 | 0 | 0 | 0 |
| will-babymonster-release-a-song-before-2028 | 131 | 131 | 0 | 0 | 0 |
| will-blackpink-release-a-song-before-2028 | 120 | 120 | 0 | 0 | 0 |
| will-core-scientific-default-before-2028-1 | 60 | 58 | 0 | 2 | 0 |
| will-dolly-parton-be-time-person-of-the-year-2026 | 60 | 28 | 5 | 27 | 0 |
| will-donald-trump-publicly-insult-hakeem-jeffries-by-december-31-2026 | 180 | 180 | 0 | 0 | 0 |
| will-donald-trump-publicly-praise-benjamin-netanyahu-by-december-31-2026 | 60 | 60 | 0 | 0 | 0 |
| will-donald-trump-publicly-praise-delcy-rodriguez-by-december-31-2026 | 180 | 171 | 9 | 0 | 0 |
| will-donald-trump-publicly-praise-elon-musk-by-december-31-2026 | 60 | 49 | 9 | 2 | 0 |
| will-donald-trump-publicly-praise-flavio-bolsonaro-by-december-31-2026 | 120 | 120 | 0 | 0 | 0 |
| will-donald-trump-publicly-praise-luiz-inacio-lula-da-silva-by-december-31-2026 | 120 | 110 | 10 | 0 | 0 |
| will-donald-trump-publicly-praise-mark-rutte-by-december-31-2026 | 240 | 220 | 17 | 3 | 0 |
| will-donald-trump-publicly-praise-nicki-minaj-by-december-31-2026 | 180 | 173 | 3 | 4 | 0 |
| will-donald-trump-publicly-praise-volodymyr-zelenskyy-by-december-31-2026 | 60 | 60 | 0 | 0 | 0 |
| will-donald-trump-publicly-praise-zohran-mamdani-by-december-31-2026 | 60 | 58 | 0 | 2 | 0 |
| will-ed-sheeran-release-an-album-before-2028 | 120 | 112 | 2 | 6 | 0 |
| will-eurozone-gdp-growth-in-q4-2026-be-between-1pt2-and-1pt5 | 180 | 179 | 1 | 0 | 0 |
| will-fluidstack-default-before-2028-1 | 60 | 58 | 0 | 2 | 0 |
| will-george-michael-the-faith-tour-score-at-least-100-on-the-rotten-tomatoes-tomatometer-20261214 | 120 | 117 | 0 | 3 | 0 |
| will-george-michael-the-faith-tour-score-at-least-97-on-the-rotten-tomatoes-tomatometer-20261214 | 60 | 60 | 0 | 0 | 0 |
| will-illit-release-a-song-before-2028 | 191 | 191 | 0 | 0 | 0 |
| will-im-the-problem-morgan-wallen-be-the-top-album-in-the-us-for-2026 | 60 | 60 | 0 | 0 | 0 |
| will-itzy-release-a-song-before-2028 | 60 | 60 | 0 | 0 | 0 |
| will-jingle-bell-rock-bobby-helms-be-the-billboard-hot-100-2-song-for-the-week-of-december-12 | 120 | 120 | 0 | 0 | 0 |
| will-kai-cenats-mom-play-elden-ring-on-stream-by-january-31-2027 | 60 | 54 | 1 | 5 | 0 |
| will-labor-win-a-majority-in-the-2027-new-south-wales-state-election | 60 | 54 | 1 | 5 | 0 |
| will-lana-del-rey-release-an-album-before-2028 | 180 | 171 | 3 | 6 | 0 |
| will-mrbeasts-next-video-get-between-115-and-120-million-views-on-week-1-higher-brackets-20261128 | 491 | 482 | 2 | 7 | 0 |
| will-mrbeasts-next-video-get-between-120-and-125-million-views-on-week-1-higher-brackets-20261128 | 240 | 240 | 0 | 0 | 0 |
| will-newjeans-release-a-song-before-2028 | 180 | 180 | 0 | 0 | 0 |
| will-nscale-default-before-2028-1 | 60 | 57 | 1 | 2 | 0 |
| will-ohnepixel-finish-gta-vi-by-december-2 | 60 | 60 | 0 | 0 | 0 |
| will-oracle-default-before-2028-1 | 60 | 60 | 0 | 0 | 0 |
| will-partido-popular-pp-win-the-madrid-regional-election | 60 | 29 | 31 | 0 | 0 |
| will-psoe-be-in-the-next-spanish-government | 49 | 21 | 6 | 22 | 0 |
| will-reflection-default-before-2028-1 | 60 | 53 | 5 | 2 | 0 |
| will-the-amendment-of-19-june-2026-to-the-federal-act-on-the-declaration-of-general-applicability-of-collective-employment-agreements-be-approved-in-switzerlands-february-28-2027-popular-vote | 180 | 173 | 1 | 6 | 0 |
| will-the-bank-of-brazil-make-no-change-to-the-target-for-the-selic-rate-at-the-march-2027-meeting | 60 | 60 | 0 | 0 | 0 |
| will-the-bank-of-japan-increase-the-uncollateralized-overnight-call-rate-by-25-bps-at-the-march-2027-meeting | 11 | 11 | 0 | 0 | 0 |
| will-the-bank-of-korea-increase-the-base-rate-by-25-bps-at-the-february-2027-meeting | 120 | 120 | 0 | 0 | 0 |
| will-the-bank-of-korea-make-no-change-to-the-base-rate-at-the-february-2027-meeting | 60 | 60 | 0 | 0 | 0 |
| will-the-federal-decree-of-19-june-2026-on-the-approval-of-the-economic-partnership-agreement-between-the-efta-states-and-malaysia-be-approved-in-switzerlands-february-28-2027-popular-vote | 120 | 113 | 1 | 6 | 0 |
| will-the-hunger-games-sunrise-on-the-reaping-3rd-weekend-box-office-be-between-22pt5m-and-25m | 240 | 226 | 12 | 2 | 0 |
| will-the-hunger-games-sunrise-on-the-reaping-3rd-weekend-box-office-be-between-25m-and-27pt5m | 120 | 120 | 0 | 0 | 0 |
| will-the-next-israeli-coalition-be-y-t-b-d | 120 | 120 | 0 | 0 | 0 |
| will-the-popular-initiative-for-modern-citizenship-law-democracy-initiative-be-approved-in-switzerlands-february-28-2027-popular-vote | 60 | 60 | 0 | 0 | 0 |
| will-the-popular-initiative-yes-to-a-ban-on-the-import-of-foie-gras-foie-gras-initiative-be-approved-in-switzerlands-february-28-2027-popular-vote | 60 | 60 | 0 | 0 | 0 |
| will-the-swiss-national-bank-increase-the-snb-policy-rate-by-25-bps-at-the-june-2027-meeting | 60 | 60 | 0 | 0 | 0 |
| will-the-swiss-national-bank-increase-the-snb-policy-rate-by-25-bps-at-the-march-2027-meeting | 60 | 60 | 0 | 0 | 0 |
| will-the-swiss-national-bank-make-no-change-to-the-snb-policy-rate-at-the-march-2027-meeting | 60 | 59 | 1 | 0 | 0 |
| will-thinking-machines-default-before-2028-1 | 60 | 58 | 0 | 2 | 0 |
| will-trump-say-child-during-the-national-christmas-tree-lighting | 11 | 11 | 0 | 0 | 0 |
| will-trump-say-god-5-times-during-the-national-christmas-tree-lighting | 11 | 11 | 0 | 0 | 0 |
| will-trump-say-safe-or-safest-during-the-national-christmas-tree-lighting | 11 | 11 | 0 | 0 | 0 |
| will-twice-release-a-song-before-2028 | 60 | 60 | 0 | 0 | 0 |
| will-umich-consumer-sentiment-be-between-53pt0-and-55pt9-in-december | 60 | 60 | 0 | 0 | 0 |
| will-vox-hold-the-culture-ministry-in-the-next-spanish-government | 109 | 106 | 1 | 2 | 0 |
| will-vox-hold-the-environment-ministry-in-the-next-spanish-government | 229 | 226 | 1 | 2 | 0 |
| will-vox-hold-the-family-ministry-in-the-next-spanish-government | 180 | 180 | 0 | 0 | 0 |
| will-vox-hold-the-health-ministry-in-the-next-spanish-government | 49 | 11 | 36 | 2 | 0 |
| will-vox-hold-the-housing-ministry-in-the-next-spanish-government | 120 | 117 | 0 | 3 | 0 |
| will-vox-hold-the-industry-ministry-in-the-next-spanish-government | 109 | 104 | 3 | 2 | 0 |
| will-vox-hold-the-interior-ministry-in-the-next-spanish-government | 60 | 55 | 2 | 3 | 0 |
| will-vox-hold-the-labour-ministry-in-the-next-spanish-government | 229 | 223 | 1 | 5 | 0 |
| will-vox-hold-the-transport-ministry-in-the-next-spanish-government | 120 | 117 | 0 | 3 | 0 |
| will-warren-buffett-rank-in-googles-top-5-most-searched-passings-in-the-us-of-2026 | 180 | 179 | 0 | 0 | 1 |
| will-zero-ad-the-birth-of-christ-score-at-least-60-on-the-rotten-tomatoes-tomatometer-20261214 | 49 | 46 | 1 | 2 | 0 |
| xavier-bertrand-drops-out-of-french-presidential-election-by-february-28 | 311 | 300 | 3 | 8 | 0 |

</details>

## Воспроизведение

Команда открывает базу счёта А для чтения и выбирает только 1 440 решений вторых суток. Последняя строка — SHA-256 упорядоченных исходных квитанций решений, `b301c4154fcd3ee7e92833f4c0954823c3507fd8927b8abb51ffa63b94fd67b7`.

```sh
PYTHONDONTWRITEBYTECODE=1 nice -n 10 latency/.venv/bin/python - <<'PY'
from collections import Counter, defaultdict
from contextlib import closing
from datetime import UTC, datetime
from hashlib import sha256
import json, sqlite3
from latency.book_gate.part_b_net import transfer_lock
from latency.rewards.quoter import HOME
from latency.rewards.quoter_store import unpack
from latency.run import DATA

start = int(datetime(2026, 12, 1, 22, 11, tzinfo=UTC).timestamp() // 60)
end = start + 1440
hours, sources, per_market = defaultdict(Counter), defaultdict(list), defaultdict(Counter)
source_market, rosters, names = {}, {}, {}
minutes, reasons, source_age = Counter(), Counter(), Counter()
empty, unpriced, rejected = [], [], []
proof = sha256()
uri = (HOME / "paper.sqlite").resolve().as_uri() + "?mode=ro"
with transfer_lock(DATA), closing(sqlite3.connect(uri, uri=True)) as db:
    db.execute("BEGIN")
    sql = "SELECT minute,observed_ms,reason,payload FROM decisions WHERE minute>=? AND minute<? ORDER BY minute"
    for expected, (t, seen, why, raw) in enumerate(db.execute(sql, (start, end)), start):
        assert t == expected and seen < t * 60000 and why == "sealed"
        proof.update(f"{t}/{seen}/{why}/".encode() + sha256(raw).digest())
        d = unpack(raw)
        h, src, roster = d["ranked_minute"], d["source_minute"], set(d["roster"])
        rows = {r["cid"]: r for r in d["rows"]}
        assert h // 60 == t // 60 and rosters.setdefault(h, roster) == roster
        assert len(roster) == len(d["roster"]) and len(rows) == len(d["rows"]) and rows.keys() <= roster
        assert src in (t-1, t-2) and d["source_finished_ms"] < t * 60000
        sources[src].append(t)
        source_age[t-src] += 1
        c = Counter()
        for cid in roster:
            r = rows.get(cid)
            if r is None:
                state = "missing"
            else:
                assert 0 <= t * 60000 - r["book_ms"] <= 120000
                assert not r["eligible"] or r["mid"] is not None
                names[cid] = r["slug"]
                if r["mid"] is None:
                    state = "no_mid"
                else:
                    state = "ok" if r["eligible"] else "rejected"
                if state != "ok":
                    reasons[r["reason"]] += 1
            assert source_market.setdefault((src,cid),state) == state
            c[state] += 1
            per_market[cid][state] += 1
        if not roster:
            label = "empty"
            empty.append(t)
        elif not c["ok"] and not c["rejected"]:
            label = "unpriced"
            unpriced.append(t)
        elif not c["ok"]:
            label = "rejected"
            rejected.append(t)
        else:
            label = "ok"
        minutes[label] += 1
        hours[h][label] += 1

assert sum(minutes.values()) == 1440
def utc(t):
    return datetime.fromtimestamp(t*60,UTC).strftime("%d %H:%M")
print("minute_states", sorted(minutes.items()))
print("cid_minutes", sorted(sum(per_market.values(), Counter()).items()))
print("cid_source_snapshots", sorted(Counter(source_market.values()).items()))
print("source_counts", sorted(Counter(map(len,sources.values())).items()), "source_ages", sorted(source_age.items()))
print("row_reasons", sorted(reasons.items()))
print("no_prices", list(map(utc,unpriced)), "priced_without_admission", list(map(utc,rejected)))
print("ranked_hours", [(utc(h),len(rosters[h]),dict(hours[h])) for h in sorted(hours)])
for hour,minute in [(19,44),(19,58),(21,28)]:
    src = int(datetime(2026,12,2,hour,minute,tzinfo=UTC).timestamp() // 60)
    slot = json.loads((HOME.parent/"slots"/f"{src}.json").read_bytes())
    print("example_source",utc(src),list(map(utc,sources[src])),slot["universe_closed"],slot["multi_closed"],slot["both_books"])
for cid in sorted(per_market, key=lambda cid: (names[cid],cid)):
    r = per_market[cid]
    print(cid,names[cid],sum(r.values()),r["ok"],r["rejected"],r["missing"],r["no_mid"])
print("decision_sha256",proof.hexdigest())
PY
```

SHA-256 полного вывода команды — `996a3f65b420339b4eaafe088de4a862549768817151608110f99d517d51d1e9`.
