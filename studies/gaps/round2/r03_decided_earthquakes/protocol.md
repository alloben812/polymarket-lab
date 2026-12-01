# RND2-03. Earthquakes already decided by the catalogue (with step 1 of RND2-07)

Common rules: `../COMMON.md` (and `studies/gaps/round1/COMMON.md` through it). Registry id RND2-03.
Frozen on 2026-12-01 00:10 UTC from the commit that carries this file, before any number of the test was computed.

## The critic's specification (word for word, from `docs/strategy-pool.md`, section «Раунд 2»)

*RND2-03. Решённые землетрясения до расчёта.*
- Вопрос: сколько чистых долларов в месяц дают тейкер по ≤ 0,985 и лежачая заявка по 0,97 на решённой стороне после метки каталога и до расчёта.
- Данные: архив стаканов 18.08-30.11 и ленты 90 дней по всем рынкам землетрясений; outcomePrices закрытых из gamma; одна выгрузка FDSN M5.5+ за те же месяцы (origin, preferred magnitude, place).
- Правило: решено «Да», когда предпочтительная магнитуда ≥ порога + 0,2 и место называет страну; решено «Нет» для порогов и стран в конце окна + 24 ч, если в каталоге нет события ≥ порога − 0,2. Момент решения — origin + 30 мин или конец окна + 24 ч. Тейкер: показанные ask победителя ≤ 0,985, комиссия rate·p·(1−p). Мейкер: bid 0,97, исполнение только сделками ленты по ≤ 0,97 после выставления, очередь как в R09.
- Решающие числа: D1 — чистые USD в месяц (тейкер + мейкер); D2 — число меток, разошедшихся с расчётом.
- Закрыть: D2 ≥ 1, или D1 < 30 USD в месяц, или медианная глубина по ≤ 0,985 равна 0 и мейкер ничего не собирает. INCONCLUSIVE: меньше 15 помеченных окон.
- Ловушки: пересмотр магнитуды в льготные дни (сначала RND2-07, шаг 1); место у границы или в море; недельные лестницы закрываются через 2 ч после конца окна — длинное окно только у месячных и «where»; картина RND1-04 (решённую сторону не продают).
- Исполнитель: Haiku для выгрузки, Sonnet для расчёта; 6-8 часов. Живая бумажная запись: закрытие «where» за ноябрь 4.12.

## Coordinator's clarifications (they decide where they differ from the specification)

- Step 0, before any label: from one FDSN pull that includes all magnitudes of each event, the share of events of
  2026-08-18..2026-11-30 whose preferred magnitude crossed one of the market thresholds between its first and its
  final value, and how long that took. It is reported and does not change the labelling rule.
- Books: recorded hours already on disk first; further archive hours only for decided windows, at most 40 hour files.
  Where no book exists the taker leg of that window is not computed and the window is counted as missing.
- Maker leg: the queue rule of R09 as written in its study files; the executor quotes it in NOTES_IMPL.md before
  computing. A bid is counted as filled only by tape trades at or below 0.97 after the bid's time, after the
  displayed size ahead of it at that price has traded.
- D1 is in USD a month for one account with at most 200 USD in open positions at a time, events in time order.
- Verdict: as written; INCONCLUSIVE with fewer than 15 labelled windows or with books missing for more than half of
  them (then the maker leg on tapes alone is reported as information).
