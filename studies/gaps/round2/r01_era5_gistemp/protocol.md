# RND2-01. ERA5 against GISTEMP

Common rules: `../COMMON.md` (and `studies/gaps/round1/COMMON.md` through it). Registry id RND2-01.
Frozen on 2026-12-01 00:10 UTC from the commit that carries this file, before any number of the test was computed.

## The critic's specification (word for word, from `docs/strategy-pool.md`, section «Раунд 2»)

*RND2-01. ERA5 против GISTEMP.*
- Вопрос: точнее ли модель по ERA5 цены рынка на месячных корзинах GISTEMP к моменту бюллетеня C3S, и где стоит рынок места года против арифметики.
- Данные: суточный и месячный ряд ERA5 (Climate Pulse, одна выгрузка; robots разрешает); месячная таблица GISTEMP v4 — скачивает владелец руками один раз (robots GISS запрещает программу); даты бюллетеней C3S (страницы climate.copernicus.eu, по одной); список закрытых месячных событий «Temperature Increase (ºC)» и «1st, 2nd, or 3rd hottest» 2024-09…2026-10 через gamma; цены — `prices-history` CLOB и ленты лаборатории, где есть.
- Правило (замораживается до расчёта): GISTEMP_m = a + b·ERA5_m, подгонка на 120 месяцах до целевого месяца, только данные до бюллетеня; вероятности корзин нормальные с остаточным SD; точка входа — бюллетень C3S + 1 ч (запасная — плановая дата GISS минус 3 дня); покупка корзины при (модель − ask) ≥ 0,10, 20 USD, держать до разрешения, комиссия включена. Часть B: до 10.12.2026 записать P(место 1) из точных значений января-октября, ноября GISS и ERA5 за декабрь и нужную аномалию декабря.
- Решающие числа: Brier модели минус Brier середины рынка (парно по событию); средний чистый результат на событие с бутстрепом по событиям, нижняя граница 90% > 0.
- Закрыть, если: остаточный SD > 0,06 °C; Brier модели не ниже рыночного хотя бы на 24 лестницах; середина рынка уже ставит ≥ 0,8 на реализованную корзину в ≥ 70% месяцев к точке входа; правило в минусе после комиссии. INCONCLUSIVE, если цен меньше чем на 24 лестницы.
- Ловушки: GISS пересчитывает весь ряд каждый месяц (подгонять на версии, доступной на дату); база 1951-1980 против 1991-2020; правило ничьей; объёмы 2026 года в 100 раз меньше 2024-25 (ответ о деньгах даст только рынок места года); заметка GISS о дрейфе AIRS от 13.11.2026.
- Исполнитель: Sonnet (Haiku хватит для выгрузок); 6-8 часов работы, часть B — 1 час до 10.12.

## Coordinator's clarifications (they decide where they differ from the specification)

- GISTEMP history for the fit comes only from a host whose robots.txt and terms allow programs (for example a public
  dataset repository that republishes the monthly table under an open licence). It is never requested from
  `data.giss.nasa.gov`. If no such source is found, the values of 2024-09..2026-10 are taken as the midpoints of the
  resolved monthly buckets (gamma outcomes), the fit uses what an allowed source gives, and the report says that the
  owner's one manual download would complete it.
- Vintage: the fit for month m uses only values an observer had before the C3S bulletin of month m. Where the allowed
  source holds only today's revised series, this is stated and the residual SD is also reported on the bucket
  midpoints, which are true to their dates.
- Entry price: the best ask at the entry time from the recorded books where the lab has them, otherwise the last
  trade price before the entry time from `prices-history`, flagged; fills only against displayed depth where books
  exist, otherwise 20 USD is assumed filled at that price and the result is labelled as a tape result.
- Verdict: KILL if any condition under «Закрыть» fires. CANDIDATE if none fires, at least 24 ladders are priced and
  the lower 90% bootstrap bound of the mean net result per event is above 0. INCONCLUSIVE otherwise.
- Part B is a dated forecast file (`partB_forecast.md`) with P(rank 1), the December anomaly needed and the inputs; it
  is written by this run and is not a trade.
