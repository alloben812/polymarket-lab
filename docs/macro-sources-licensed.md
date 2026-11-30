# Licensed and commercial routes to scheduled macro numbers

Read on 2026-11-30 (all pages below were read that day unless a different date is given). Scope: paid or licensed
routes that deliver US macro figures (JOLTS 1 Dec, Employment Situation 4 Dec, FOMC 9 Dec, CPI 10 Dec, BEA PCE/GDP)
in machine-readable form, ideally within about one second of the scheduled time. Public agency routes (BLS Public
Data API, BEA, Fed RSS) are out of scope here. No accounts were created and no keys requested; each site got only a
few requests. Statements a vendor makes about itself are marked **(vendor claim)**.

Target to beat, taken from the lab's tape study (studies/gaps/econ_release_sniper): nothing stale trades before about
block +4 s, the main wave of buyers comes at block +6..+9 s (blocks lag matches by 1-3 s), and an order matched about
+1 s after the scheduled second would be ahead.

## 1. Structural fact: every vendor reads the same public page

- No media lockup exists for BLS, BEA or Census data any more. DOL discontinued its lockup on 3 June 2020 (Federal
  Register vol. 85 no. 102, 27 May 2020, https://www.govinfo.gov/content/pkg/FR-2020-05-27/html/2020-11297.htm; BLS
  notice https://www.bls.gov/bls/discontinuing-department-of-labor-media-lockup-effective-june-3.pdf). BEA and
  Census suspended their pre-release lockups from 16 March 2020
  (https://www.bea.gov/system/files/2020-03/suspension-of-pre-release-press-lockups-for-principal-federal-economic-indicators.pdf);
  the lockups were held in the DOL facility, which no longer exists for media. No later reinstatement was found.
- BLS states that data "are posted to the BLS or DOL websites immediately following the official release time" and
  that data "must be made available to all users at the same time"
  (https://www.bls.gov/blog/2020/ensuring-security-and-fairness-in-the-release-of-economic-statistics.htm).
- The DOL Inspector General report 17-26-001-11-001 (issued 26 June 2026,
  https://www.oig.dol.gov/public/reports/oa/2026/17-26-001-11-001.pdf, p. 5) describes the mechanism: release files
  are replicated to BLS' public-facing server, which since the May 2024 incident (CPI posted 31 minutes early, read by
  72 ISPs) is blocked from receiving data before 8:30 a.m. ET. There is no other distribution channel in the report.
- Consequence: licensed "fast" vendors (AlphaFlash, Bloomberg, LSEG, Haawks) cannot be earlier than bls.gov. They are
  faster readers of the same page, from servers close to it, with parsers per release. Their old lockup advantage is
  gone (the AlphaFlash/MNI text that still mentions "journalists in government lock-ups" predates 2020 for US data).
- **Unknown:** how these vendors read bls.gov at release time while BLS answers scripts with HTTP 403 and calls
  several downloads per second excessive. Nothing public says BLS whitelists vendors or offers them a feed. This is the
  one question worth asking BLS directly (a single email to BLS, not a probe).

## 2. Products an individual can buy today for under 100 USD per month

| Route | Covers | Delivery | Latency | Price | Licence / gate |
|---|---|---|---|---|---|
| X API pay-per-use, filtered stream on squawk accounts (e.g. accounts that post "US NFP +XXXK vs est") | Whatever the followed accounts post: in practice NFP, CPI, JOLTS, PCE, GDP, FOMC headlines | Streaming HTTP, 1 connection, 1,000 rules | X docs: filtered stream "approximately 4-5 seconds of P99 latency" (vendor claim, https://docs.x.com/x-api/posts/filtered-stream/introduction), plus the human/bot posting delay of the squawk account (not measured) | $0.005 per post read (https://docs.x.com/x-api/getting-started/pricing); a few posts per release cost cents | Developer account and key required (sign-up). Content is third-party posts, not the figure from the agency; mistyped headlines are possible. Lower latency only via "Powerstream" (Enterprise, price on request). Basic ($200) and Pro ($5,000) closed to new sign-ups in 2026 per third-party summaries |
| Interactive Brokers "Benzinga Breaking News via API" (TWS API news ticks) | Benzinga headlines; Benzinga does post US data headlines, coverage of each release not verified | TWS/IB Gateway API, streaming news ticks | Not stated anywhere found | USD 35 per month (https://www.interactivebrokers.com/docs/general/market-data-subscriptions/popular-market-data-subscriptions/news-data.md) | Requires a live IB account (sign-up, funding). IB market-data rules distinguish non-professional and professional subscribers; using the feed to trade on another venue is not addressed in the pages read |
| MetaTrader 5 built-in economic calendar (MQL5 `CalendarValueLast`) | Major US releases incl. NFP, CPI, JOLTS, PCE, GDP, FOMC rate | Polled inside the MT5 terminal; leaving MT5 needs an EA that forwards data | MQL5 docs say the calendar updates in real time (vendor claim). Independent: one user measured 3.5 s on an SNB rate (19 Sep 2019, https://www.mql5.com/en/forum/412430/page4); another said actuals come "within a minute"; a 14 Feb 2025 post calls the data "very delayed" for an NFP EA (https://www.mql5.com/en/forum/481447) | Free with any broker or demo account | Account with an MT5 broker (sign-up). MetaQuotes terms on exporting calendar data to another venue not read. The MQL5 book says the update time of calendar entries is not provided, so latency cannot be audited after the fact |
| JBlanked News API (wrapper over the MQL5 calendar) | Same as MQL5 calendar | REST polling | Free tier rate-limited to once every 5 minutes; VIP "unrestricted" (https://github.com/jblanked/JB-News) | Free / VIP price not found | Inherits MQL5 calendar lag; third-party, unofficial |
| TradingView alert with webhook on an economic series | US series exposed by TradingView's ECONOMICS data | Webhook POST from TradingView | Update lag of the economic series after release not documented; independent blog median 4.0 s from candle close to webhook receipt on a crypto chart (https://www.tv-hub.org/blog/tradingview-webhook-latency/) | Webhooks need a paid plan (price not checked) | Webhook delivery "may occasionally fail" (TradingView support, https://www.tradingview.com/support/solutions/43000529348-how-to-configure-webhook-alerts/) |
| Financial Modeling Prep economic calendar | Global calendar incl. US releases, actual/estimate/previous | REST polling | No latency claim found; docs page returned 403 to the fetcher | Premium reported at $49/month billed annually; sources conflict | Personal vs commercial plans exist; terms not read |
| Benzinga Pro Basic | Web terminal headlines | Browser only | Not stated | $37/month (Benzinga checkout page, via search snippet) | No API; no squawk |

## 3. Under 500 USD per month (human squawk and terminals, no retail API)

| Route | Covers | Delivery | Latency | Price | Licence / gate |
|---|---|---|---|---|---|
| Benzinga Pro Essential | Headlines and audio squawk incl. US data | Browser terminal, audio | Not stated | $197/month (Benzinga checkout page; the lab's docs/speed-infrastructure.md has the same figure) | No API in the retail plan; the Benzinga data API is sold separately by sales. Benzinga's own API docs show an economics REST endpoint (`/api/v2.1/calendar/economics`, actual/consensus/prior) but no economics WebSocket; WebSocket streams cover news, earnings, ratings (https://docs.benzinga.com/llms.txt) |
| Newsquawk Basic / Pro | Headline feed, research, economic calendar, audio squawk | Browser, app, audio | Not stated | $199 / $399 per month excl. VAT (https://newsquawk.com/pricing) | "Site licences, the API and five years of historical data" are enterprise-only, price on request |
| LiveSquawk | Headline feed and audio squawk | Browser, audio | "Ultra-low latency" (vendor claim, no figure) | £275 / $350 per month (https://livesquawk.com) | No public API; the site's own WebSocket serves its web player and is not offered to third parties |
| FinancialJuice | Headlines, squawk | Browser | Not stated | Not checked | No official API found; third-party "unofficial" wrappers exist and are not a licensed route |

Automated reading of these web terminals would be scraping, which is outside the lab's rules.

## 4. Above 500 USD per month, or company / professional agreement required

| Route | Covers | Delivery | Latency (all vendor claims) | Price | Gate |
|---|---|---|---|---|---|
| Trading Economics API, WebSocket `calendar` channel | Global calendar incl. all US releases above; fields actual, forecast, previous, revised | Persistent WebSocket (`wss://stream.tradingeconomics.com`, per third-party AsyncAPI listing), live calendar releases pushed (https://docs.tradingeconomics.com/economic_calendar/streaming) | Calendar called "near real-time" (https://tradingeconomics.com/api/calendar.aspx); no figure | Not shown on the pricing pages today; a search-engine snippet of tradingeconomics.com/api/markets.aspx says the API plan "starts at $2999 per quarter" (not visible on the page when read) | Site terms grant a "limited, personal, nontransferable, revocable license to analyse data" (https://tradingeconomics.com/terms.aspx); API-specific terms and trading use not stated |
| FXStreet Economic Calendar API | 2,000+ events incl. US releases | REST plus webhooks for calendar updates, OAuth2 (https://docs.fxstreet.com/api/calendar); an older Acuity guide mentions a WebSocket stream | No figure | Not published | Licensed via FXStreet partnerships (third-party report) |
| Econoday API | 350+ events, actual/consensus/prior | XML/JSON API (https://econoday.com/enterprise/api-catalog) | "Updated in real time by economists" (vendor claim) | Not published; sales only | Enterprise |
| Bloomberg Terminal (ECO, Desktop API) and Event-Driven Feeds "Economic Releases" | All releases above, actuals and consensus | Terminal; EDF is machine-readable for black-box use, client connection at Equinix Secaucus | EDF said to be 8-11 ms faster than earlier products on average (Bloomberg tech blog, vendor claim) | Terminal about $31,980 per year for a single seat (third-party guides, Bloomberg does not publish prices); EDF on request | Company contract in practice; EDF is enterprise |
| LSEG Machine Readable News / Headlines Direct; Reuters real-time economic series | Reuters economic stories; "1,500 real-time economic data series" | Streaming, JSON, API (https://lseg.com/en/data-analytics/financial-news-service/machine-readable-news) | "Fastest, lowest-latency" headlines feed (vendor claim) | On request | Enterprise |
| AlphaFlash (MNI) | US, Canada, Europe macro releases | Low-latency feed in co-location; CME partner page lists Aurora, IL | "Fastest currently available datafeed" (vendor claim) | On request | Institutional. MNI including AlphaFlash was sold by Deutsche Börse to Hale Global in 2016 (Oaklins deal note https://www.oaklins.com/us/en/deals/102261/; Deutsche Börse press note) |
| Haawks G4A | JOLTS, NFP, CPI, PPI, PCE, GDP, FOMC decision/statement/SEP/dots, EIA, USDA, Canada, ECB (https://haawks.squarespace.com/machine-readable-feeds) | API in Chicago/Aurora, NY4, LD4 (CH1 also named in blog); C, C++, .NET, Java, Python clients | "Hundreds of milliseconds ahead of competing feeds", "occasionally extending to several seconds" (vendor claim); timestamps only on request by email | Not published | "Qualified institutional clients"; trial for qualified institutions only |
| Nasdaq Event-Driven Analytics (ex-RapiData) | Jobs, inflation, Treasury auctions | Carteret co-location, 10G/40G | Low latency (vendor claim) | On request | Co-located firms; coverage found is from 2012, current status not verified |
| Dow Jones Elementized News Feed | Economic indicators in XML fields | Low-latency feed | "Ultra-low latency" (vendor claim, 2007-2011 coverage) | On request | Enterprise; current status not verified |
| Newsquawk enterprise API | Headlines and research via API | API | Not stated | On request | Enterprise |

## 5. What the licences say about trading on a prediction market

None of the pages read mentions prediction markets. Retail subscriptions (Trading Economics web, Benzinga Pro,
Newsquawk, LiveSquawk) are personal licences that forbid redistribution; trading one's own account on their
information is not prohibited in anything read, but automated extraction from their web terminals is not a licensed
route. API products (Trading Economics, FXStreet, Econoday, Benzinga, Newsquawk enterprise, all institutional feeds)
are sold under individual contracts whose text is not public; their permitted-use clauses for a Polymarket bot are
**unknown** and would have to be asked. IB news requires non-professional/professional classification under IB's
market-data rules; whether a Polymarket strategy changes that status was not checked.

## 6. Verdict for the race

- Sub-second delivery exists only in the institutional tier (AlphaFlash, Bloomberg EDF, LSEG, Haawks, Nasdaq EDA):
  co-location in Aurora/Secaucus/NY4/Carteret, a company contract, unpublished prices, and "qualified institution"
  gates. Not available to the lab or the owner as an individual.
- Every route an individual can buy (X filtered stream, IB Benzinga news, MT5 calendar, TradingView webhooks, FMP
  polling) has either a vendor-stated or independently observed delay of roughly 3-5 s or more, before adding the
  Polymarket order path. That lands the order around match +4..+8 s: at the start of, or inside, the main wave (block
  +6..+9 s means matches at about +3..+8 s), not at +1 s. Evidence for the retail routes is thin (single forum
  posts, one third-party webhook test, one vendor P99), so this is an estimate, not a measurement.
- Since 2020 all vendors read the same public bls.gov/bea.gov/federalreserve.gov pages; a licensed retail feed adds
  hops and cannot beat a legitimate direct machine route from the agency. If the race survives, it survives on a
  public route (another agent's scope), not on a purchased one.
- If the owner wants a cheap check of a purchased route on 4 or 10 Dec, the least costly is the X filtered stream
  (cents per release, but needs a developer account) or IB's $35 Benzinga news add-on (needs a live IB account).
  Both need the owner's sign-up decision; neither was set up here.
