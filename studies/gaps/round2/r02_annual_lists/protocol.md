# RND2-02. December annual lists

Common rules: `../COMMON.md` (and `studies/gaps/round1/COMMON.md` through it). Registry id RND2-02.
Frozen on 2026-12-01 00:10 UTC from the commit that carries this file, before any number of the test was computed.

## The critic's specification (word for word, from `docs/strategy-pool.md`, section «Раунд 2»)

*RND2-02. Декабрьские годовые списки.*
- Вопрос: отстают ли боковые события одной публикации от главного события на десятки секунд и больше и сколько там можно купить.
- Данные: сделки data API (pmlab) по всем событиям Year in Search 2025 (#1 и #2 человек, США, ушедшие, сериалы, фильмы), Spotify Wrapped 2025, TIME POY 2025; closedTime из gamma.
- Правило: якорь A — первый блок, в котором будущий победитель главного события печатается по 0,90 и выше; для каждого бокового события покупка его будущего победителя 50 USD с лимитом 0,95, исполняется только сделками ленты в [A+5 с; A+35 с].
- Решающие числа: медианное отставание первого информированного принта бокового события от A; пул после A+5 с на публикацию.
- Пройдено: медиана ≥ 10 с и ячейка 50 USD ≥ 50 USD на публикацию по трём публикациям. Закрыть: боковые движутся в пределах 2 с от A или победители стоят ≥ 0,95 до A (утечка) в 2 из 3 публикаций.
- Ловушки: утечки и инсайд до публикации (картина Netflix из census); сопоставление поискового запроса с ногой; ленты крупных событий могут быть обрезаны; три публикации — мало, это доказательство, а не вердикт. Живая проверка на релизах 2026 только чтением страниц (robots разрешает) после того, как владелец прочитает условия Google, Spotify, TIME.
- Исполнитель: Sonnet; 6 часов офлайн.

## Coordinator's clarifications (they decide where they differ from the specification)

- Tapes: the public data API only. Events are found through gamma by their 2025 titles; the list of events and legs
  is written into NOTES_IMPL.md before any trade row is read.
- The rule buys the leg that later won, so it measures a ceiling for a reader of the published list, not a blind rule;
  results.md says so in its first paragraph.
- No page of Google, Spotify or TIME is requested in this run.
- Verdict: KILL as written under «Закрыть». CANDIDATE if the «Пройдено» condition holds in all three publications.
  INCONCLUSIVE otherwise, and also if the tapes of a headline event are truncated around A.
