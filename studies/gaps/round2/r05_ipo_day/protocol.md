# RND2-05. IPO day

Common rules: `../COMMON.md` (and `studies/gaps/round1/COMMON.md` through it). Registry id RND2-05.
Frozen on 2026-12-01 00:10 UTC from the commit that carries this file, before any number of the test was computed.

## The critic's specification (word for word, from `docs/strategy-pool.md`, section «Раунд 2»)

*RND2-05. День IPO.*
- Вопрос: были ли 19.11 после закрывающего принта и после первого принта перпа в корзине доступные покупки выигравшей корзины по скидке, и сколько.
- Данные: сделки data API по рынкам капитализации на закрытии и цены открытия Anthropic за 19.11; часы `data/exchange_sweep_books/ext_hours_nov19`; минутные свечи ANT-USD через `listPerpsCandles`, если история хранится; closedTime из gamma (23:07:43 и 18:52:44 UTC).
- Правило: (а) капитализация — доллары тейкеров в выигравшей корзине по ≤ 0,97 в окне [21:00:30 UTC; closedTime] и показанные ask по ≤ 0,97 в архиве; (б) открытие — доллары в выигравшей корзине по ≤ 0,50 после первого принта перпа в этой корзине (18 012 993 379 акций по документации перпа) и до официального открытия.
- Решающее число: (а)+(б) ≥ 2 000 USD доступных после 30 с от сигнала.
- Закрыть: < 500 USD, или доля проигравших покупок по ≥ 0,97 больше 3%.
- Ловушки: число акций у двухклассовой компании (правило берёт страницу биржи, перп — полностью разводнённое число); в finance-other 57,3% добычи уходит за 0-1 с кошелькам с задержкой 1 с; одно событие — доказательство, не вердикт; следующий шаг только живая запись на IPO OpenAI или Kraken.
- Исполнитель: Sonnet; 4 часа.

## Coordinator's clarifications (they decide where they differ from the specification)

- One event: a CANDIDATE here is evidence, not a verdict, and the next step is a live paper record at the next IPO.
- Perp candles: the public read-only client documented in `data/pm_docs/perps_market-data.md`; if the history of
  19 November is not served, part (b) is INCONCLUSIVE and part (a) is reported alone against the same thresholds
  halved (pass at 1,000 USD, kill under 250 USD).
- The 30-second delay after each signal applies to both parts. Losers bought at 0.97 or more are measured on the same
  window as the winners.
