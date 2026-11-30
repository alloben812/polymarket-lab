"""Compute disjoint turnover floors from the frozen, price-free Gamma cohort."""

from collections import Counter, defaultdict
from decimal import Decimal
import gzip
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent.parent / "data" / "census"

SOCCER = set(
    """
acl2 acle afcq arg argcopa argpn aseanc aus aut bel1 bel2 bl2 bol1 bra bra2 bul bun cde chfa chi1 clf
col col1 col2 conl cze1 den ecu1 egy1 el1 el2 elc enl epl ere es2 es3 fif fin1 fl1 fpd fr2 gre1
idn1 idn2 isp isr itsb ja2 ja3 jap kor lal lib lva1 mex mex2 mls ned2 nirl1 nln nls nor par1 per1
pol por ptc qat1 rou1 rus saf1 scoc scop sea serc spl srb sud sui svk1 swe swe2 tur tur2 uae1 ucl
uel ukr1 unl uru1 uslc uwcl uwec uzb1 wsl
""".split()
)
SPORTS = {
    "Футбол, клубы и сборные": SOCCER,
    "НБА": {"nba"},
    "НХЛ": {"nhl"},
    "НФЛ": {"nfl"},
    "Канадский футбол": {"cfl"},
    "Студенческий футбол США": {"cfb"},
    "Студенческий баскетбол США": {"cbb", "cwbb"},
    "Баскетбол других лиг и сборных": set(
        "bkbsl bkcl bkeurocup bkfibaqam bkfibaqas bkfibaqeu bkjpn bkkbl bkligend bknbl euroleague".split()
    ),
    "Теннис": {"atp", "wta", "itf", "daviscup"},
    "Крикет": {"crint", "cricadt10", "cricilt20", "cricnpl", "cricwbbl"},
    "Шахматы": {"chess"},
    "ММА": {"ufc"},
    "Бейсбол KBO": {"kbo"},
    "League of Legends": {"lol"},
    "Counter-Strike": {"cs2"},
    "Dota 2": {"dota2"},
    "Valorant": {"val"},
    "StarCraft II": {"sc2"},
    "Rainbow Six": {"r6siege"},
    "Call of Duty": {"codmw"},
}
PREFIX = {prefix: family for family, prefixes in SPORTS.items() for prefix in prefixes}

# Positive markers only. An unmatched event remains visible in the residual.
RULES = [
    ("Теннис", r"nitto-atp|davis-cup|wta-finals"),
    ("Counter-Strike", "pgl-major-singapore"),
    ("Формула-1", r"^f1-|formula-1|formula-one"),
    ("Криптоактивы, Up/Down 5 минут", r"^(?:btc|eth|sol|xrp|doge|bnb|hype)-updown-5m-"),
    (
        "Криптоактивы, Up/Down 15 минут",
        r"^(?:btc|eth|sol|xrp|doge|bnb|hype)-updown-15m-",
    ),
    ("Криптоактивы, Up/Down 4 часа", r"^(?:btc|eth|sol|xrp|doge|bnb|hype)-updown-4h-"),
    (
        "Криптоактивы, прочие Up/Down",
        r"(bitcoin|ethereum|solana|xrp|dogecoin|btc|eth|sol|bnb|hype).*?(up-or-down|updown)",
    ),
    (
        "Криптоактивы, уровни/диапазоны",
        r"(bitcoin|ethereum|solana|xrp|dogecoin).*(above|price|hit|reach|dip|below)|what-price-will-(bitcoin|ethereum|solana|xrp|dogecoin)",
    ),
    (
        "Публикации в соцсетях, количество",
        r"-of-tweets|-of-posts|how-many-.*(tweet|posts)",
    ),
    ("Стоимость аренды GPU", r"average-rental-price"),
    (
        "Руководители компаний",
        r"announced-resignation-or-removal|ceo-|next-ceo|as-nvidia-ceo|rejoins-nvidia|jensen-huang-join-spacex",
    ),
    ("Публичные заявления о личных событиях", r"affair|divorce"),
    ("IPO и оценка частных компаний", r"-ipo-|^ipo-|-valuation-"),
    (
        "Внешняя политика, перемирия и военные действия",
        r"ceasefire|blockade|airspace-closed|peace-deal|invade|airstrike",
    ),
    ("Завершение игрового марафона стримера", r"finishes-gta"),
    ("Гражданская авиация и FAA", r"faa[s]?-|ground-stop"),
    (
        "Государственные назначения и отставки",
        r"out-as-secretary-|next-secretary-|out-as-prime-minister|as-fed-chair|as-prime-minister",
    ),
    (
        "Голосования и выборы",
        r"-election|winning-party|presidential-runoff|win-the-presidency",
    ),
    (
        "Акции, индексы и капитализация",
        r"largest-company|largest-companies|what-price-will-(nvda|ndx|spx|tsla|aapl|msft|amzn)|s-and-p-500|s-p-500|spx-|close-above.*(nvda|spx)|market-cap-of",
    ),
    ("Погода, температура", r"highest-temperature|lowest-temperature"),
    (
        "Товары и фьючерсы",
        r"price-will-(wti|gold|silver|brent)|crude-oil-price|oil-price",
    ),
    (
        "Искусственный интеллект, рейтинги/релизы",
        r"ranked-1-on-arena|best-ai-model|best-model|ai-model|gpt-6",
    ),
    ("Отчётность компаний", r"quarterly-earnings|earnings-call"),
    ("Торговая политика, тарифы", r"section-232|tariffs-|tariff-rate"),
    ("Токены, запуск и FDV", r"-fdv-|airdrop"),
    (
        "Макроэкономика и ставки",
        r"unemployment|inflation|fed-decision|interest-rate|gdp-growth",
    ),
    (
        "Публичные высказывания, упоминания",
        r"what-will-.*-say|how-many-times-will-.*-say",
    ),
    ("Кассовые сборы", r"box-office|total-domestic-gross"),
    ("Премии и награды", r"oscars|golden-globe|person-of-the-year"),
    (
        "Итоги шоу и конкурсов",
        r"win-the-voice|dancing-with-the-stars|miss-universe|eurovision-asia",
    ),
    ("Землетрясения", r"earthquake"),
]
# Manual review of the descriptions for the originally unmatched 133 contracts.
# Separate multi-factor and reference-odds contracts from their component markets.
REVIEWED = [
    (
        "Составные условия, разные факты",
        r"jensen-huang-resigned-or-removed-and-|dem-sweep-and-gas-hits",
    ),
    (
        "Электоральные котировки PredictionMarketOdds",
        r"nomination-odds|presidential-odds|trifecta-odds",
    ),
    (
        "Международные встречи и публичная дипломатия",
        r"-at-apec|apec-in-china|apec-trip|shake-hands|trump-leave-china|meets-with-kim-jong-un|peace-talks",
    ),
    (
        "Внешняя политика, перемирия и военные действия",
        r"hormuz-agreement|strike-in-yemen|military-action-against|iran-target-kuwait",
    ),
    ("Товары и фьючерсы", r"^xau-|(xauusd)-"),
    ("Акции, индексы и капитализация", r"^spy-|will-(open|nvda|spy)-hit-week"),
    ("Руководители компаний", "jensen-huang-join-a-new-company"),
    ("Отчётность компаний", r"q4-revenue-"),
    (
        "Сделки и кредитные события компаний",
        r"ai-companies-default|credit-downgrade|ai-labs-will-be-acquired",
    ),
    ("Голосования и выборы", r"mayor-combo-|senate-loser-concedes"),
    (
        "Государственные назначения и отставки",
        r"next-general-secretary|government-formed|impeached-and-removed|iranian-regime-fall",
    ),
    (
        "Правовые решения о конкретных лицах",
        r"arrested-by|federally-charged|who-will-trump-pardon",
    ),
    ("Законодательство и публичные слушания", r"testifies-before-congress|veto-a-bill"),
    (
        "Искусственный интеллект, рейтинги/релизы",
        r"text-arena-debut|gpt-astra|gemini-carbon|muse-spark-model|next-gemini-model",
    ),
    ("Counter-Strike", r"blast-rivals-hong-kong|iem-beijing-2026"),
    ("Публикации в соцсетях, количество", r"truth-social-posts|post-again-on-x"),
    ("Публичные высказывания, упоминания", r"trump-insult-hegseth"),
    (
        "Видеоигры, выпуск, сюжет и продажи",
        r"gta-vi-online-released|die-in-gta-vi|gta-vi-units-sold",
    ),
    ("Рейтинги продуктов/контента", r"gta-vi-metacritic-score"),
    ("Музыкальные чарты и продажи", r"album-first-week-sales"),
    ("Церемониальные публичные события", r"turkey-audibly|which-turkey"),
    ("Токены, привлечение средств", r"public-sale-on-metadao"),
    ("Просмотры видео", r"views-of-next-mrbeast"),
    ("Судоходство", r"hormuz-traffic"),
    ("Рейтинги поисковых запросов", r"most-searched-people-on-google"),
    ("Рейтинги стран и населения", r"world-happiness-report"),
    ("Индексы настроений", r"fear-greed-index"),
    ("Биржевые остановки торгов", r"nyse-marketwide-circuit-breaker"),
    ("Доступность онлайн-сервисов", r"claude-go-down-on-days"),
]
COMPILED = [(label, re.compile(pattern)) for label, pattern in REVIEWED + RULES]
UNKNOWN = "Без разметки"


def family(market):
    slug = market["event"]["slug"]
    sport = PREFIX.get(slug.split("-", 1)[0])
    if sport:
        return sport
    for label, matcher in COMPILED:
        if matcher.search(slug):
            return label
    return UNKNOWN


def main():
    rows = {}
    for closed in ("false", "true"):
        with gzip.open(ROOT / f"markets-{closed}.jsonl.gz", "rt") as f:
            for line in f:
                market = json.loads(line, parse_float=Decimal)
                cid = market["conditionId"]
                if not cid:
                    raise ValueError("missing conditionId")
                if cid not in rows or market["volumeNum"] > rows[cid]["volumeNum"]:
                    rows[cid] = market

    amounts = Counter()
    counts = Counter()
    events = defaultdict(Counter)
    digest = hashlib.sha256()
    for cid, market in sorted(rows.items()):
        category = family(market)
        volume = Decimal(market["volumeNum"])
        slug = market["event"]["slug"]
        digest.update(f"{cid}\t{slug}\t{volume}\n".encode())
        amounts[category] += volume
        counts[category] += 1
        events[category][slug] += volume
    print(
        f"Уникальных {len(rows)}, оборот {sum(amounts.values())}, SHA-256 {digest.hexdigest()}"
    )
    print(
        "| Семейство | Контрактов | Оборот выборки, $ млн | Пример из выборки | Дата снимка |"
    )
    print("|---|---:|---:|---|---|")
    for label, volume in amounts.most_common():
        if label != UNKNOWN and volume >= 1_000_000:
            slug = events[label].most_common(1)[0][0]
            # Round down so even the displayed figure is a lower bound.
            amount = (volume * 100 // 1_000_000) / 100
            print(
                f"| {label} | {counts[label]} | {amount:.2f} | [Правила](https://polymarket.com/event/{slug}) | 30.11.2026 |"
            )
    sub = sum(
        (v for k, v in amounts.items() if v < 1_000_000 and k != UNKNOWN), Decimal()
    )
    print(
        f"Подпороговые {sub:.2f}; без разметки {counts[UNKNOWN]} / {amounts[UNKNOWN]:.2f}."
    )
    if counts[UNKNOWN]:
        print("Крупнейшие неразмеченные события:")
        for slug, volume in events[UNKNOWN].most_common(15):
            print(f"{volume:.2f}\t{slug}")


if __name__ == "__main__":
    main()
