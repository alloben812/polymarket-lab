# RND2-04. Monthly precipitation

Common rules: `../COMMON.md` (and `studies/gaps/round1/COMMON.md` through it). Registry id RND2-04.
Frozen on 2026-12-01 00:10 UTC from the commit that carries this file, before any number of the test was computed.

## The critic's specification (word for word, from `docs/strategy-pool.md`, section «Раунд 2»)

*RND2-04. Месячные осадки.*
- Вопрос: остаются ли после суточного отчёта, убившего корзину, и после месячного CLM покупаемые цены на решённой стороне.
- Данные: архив стаканов 18.08-30.11 по лестницам NYC, Seattle, London за сентябрь-ноябрь (9 событий, около 60 ног); тексты CLI, CF6, CLM за эти месяцы — сначала найти архив (NCEI или версии продуктов forecast.weather.gov), не api.weather.gov; Met Office heathrowdata.txt; outcomes из gamma.
- Правило: корзина мертва с первого CLI, где накопленная сумма ≥ верхней границы + 0,05"; победитель — по CLM; Лондон — только по месячной цифре. Момент решения — выпуск продукта + 10 мин. Мера — показанные ask NO мёртвых корзин и ask победителя ≤ 0,985 до закрытия, с комиссией.
- Решающее число: суммарная чистая доступная стоимость по 9 событиям.
- Закрыть: < 50 USD, или медианный ask победителя ≥ 0,99 через 10 мин после CLM, или хоть одна метка расходится с расчётом. INCONCLUSIVE: нет стаканов для больше чем 3 из 9 событий или нет архива CLI (тогда живой журнал 1-2.12 и 1-2.01).
- Ловушки: правки качества (trace, пропущенные дни) у края корзины; NOWData «finalized» может отличаться от CLM; награды на ногах (часть цены — котировки фермеров, как в RND1-05).
- Исполнитель: Haiku; 4-5 часов.

## Coordinator's clarifications (they decide where they differ from the specification)

- Text products (CLI, CF6, CLM) come from the Iowa Environmental Mesonet text archive, which the lab already uses;
  not from `api.weather.gov`. The Met Office file is used only if its robots.txt and terms allow programs; otherwise
  the London events are left out and counted.
- The issuance time of a product is its archive timestamp; the decision time is that + 10 minutes.
- Books: recorded hours on disk first; further archive hours only around decision times, at most 40 hour files.
- Verdict: as written; the net value counts a wrong label as a full loss of the size taken.
