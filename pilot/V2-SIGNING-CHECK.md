# V2 signing check: does the pilot's client sign new-format (V2) and old-format (CTF) orders as documented?

Checked 2026-12-01, 05:41-05:50 UTC. Offline signing with a throwaway key, no order posted, no authenticated request.

## Verdict: PASS

For a live Polymarket Protocol V2 market and a live CTF (v1) market, the pilot's client (`polymarket-client 0.20.1`,
`SecureClient.create_limit_order`, the call `exp_rewards.RealEnv.sign` makes) built a post-only GTD BUY order of 5
shares and signed it. Each order has the documented 11-field `Order` structure. Each signature recovers to the
throwaway signer under exactly one domain, the one the documentation specifies for that market's format: version
`"3"` at `0xe3333700cA9d93003F00f0F71f8515005F6c00Aa` for V2, version `"2"` at the CTF exchange (`0xE111...`
standard, `0xe222...` neg-risk) for v1. The same held for neg-risk markets of both formats and for all three wallet
types tested (Deposit Wallet, EOA, Proxy).

Limits of this verdict: it shows that the client signs what the documentation specifies. It does not show that the
venue accepts the order. Only a live post can show that (see "Before a live session").

## Evidence

### What the documentation specifies

`data/pm_docs/trading_place-orders.md`, API tab, lines 217-316 ("Read the Market Context", "Create the Order Typed
Data"):

- The format is read from the order book: `GET /book?token_id=...` returns `version: "v2"` for Polymarket Protocol V2.
  CTF books leave `version` out, and for CTF the `neg_risk` flag picks the exchange (lines 296-298).
- Domain table (lines 300-304). The name is always `Polymarket CTF Exchange` and the chain id is always 137 (line 306).

  | Book | domain `version` | `verifyingContract` |
  | - | - | - |
  | `version: "v2"` | `"3"` | `0xe3333700cA9d93003F00f0F71f8515005F6c00Aa` |
  | CTF, `neg_risk: false` | `"2"` | `0xE111180000d2663C0091e4f400237545B87B996B` |
  | CTF, `neg_risk: true` | `"2"` | `0xe2222d279d744050d28e00520010520000310F59` |

- The `Order` struct is the same for both formats: `salt, maker, signer, tokenId, makerAmount, takerAmount, side,
  signatureType, timestamp, metadata, builder` (lines 382-394). For a V2 market, `tokenId` holds the Position ID
  (lines 415-416). A Deposit Wallet (`signatureType` 3) signs an ERC-7739 `TypedDataSign` wrapper whose message
  holds name `DepositWallet`, version `1`, `verifyingContract` = the wallet and salt 0 (lines 318-371). Its signature
  is `inner ‖ appDomainSeparator ‖ contentsHash ‖ ORDER_TYPE ‖ len` (lines 422-516).
- Public market data exposes the format in Gamma `version` (`v1`/`v2`), in `/book` `version`, and in the CLOB
  `/clob-markets/{condition}` field `v`. See `market-data_market-details.md` lines 160-188 and
  `market-data_prices-order-books.md` lines 20-75. For a V2 market the trading id is `positionIds`. Both
  `clobTokenIds` and `positionIds` can be set, so which one is present does not tell you the format (details lines
  184-186).
- Terminology trap: the April 2026 "CLOB V2" cutover (`changelog_predictions.md` lines 302-337) moved the domain version
  from `"1"` to `"2"`. "Polymarket Protocol V2" markets, which are the subject of this check, use domain version `"3"`.
  The changelog entry of Nov 12 (line 75) talks about the deprecated `py-clob-client-v2` on Amoy testnet. It does not
  describe the unified SDK the pilot uses.

### Where the SDK decides the format

Package `polymarket-client 0.20.1` in `pilot/.venv/lib/python3.13/site-packages/polymarket/`:

- `_internal/actions/orders/orders.py:119`: `protocol_version="3" if is_v2_position_id(draft.asset_id) else "2"`.
- `_internal/actions/orders/context.py:66-71`: `resolve_order_exchange_address` returns `exchange_v3` when
  `is_v2_position_id(asset_id)`. Otherwise it returns `neg_risk_exchange` or `standard_exchange`, chosen by `neg_risk`
  from `/clob-markets`.
- `_internal/protocol.py:12,23-29`: `is_v2_position_id` is true when bits 40-103 of the asset id are all zero. That is
  the Position ID layout. A CTF token id is a keccak hash, so those 64 bits are zero with probability about 2^-64.
- `environments.py:41,96-97`: `exchange_v3 = 0xe3333700...`, `standard_exchange = 0xE1111800...`,
  `neg_risk_exchange = 0xe2222d27...`, chain 137.
- `_internal/actions/orders/typed_data.py:9-137`: domain name `Polymarket CTF Exchange`, version taken from the
  order, the 11-field `Order`, and the `TypedDataSign` wrapper for signature type 3.
- Signing path: `clients/secure.py:2214` `create_limit_order` -> `2580` `_prepare_and_sign_limit_order` -> `limit.py:98-137`
  -> `secure.py:2634` `_sign_order`.

So the SDK decides the format from the asset id. It does not read the book's `version` field, which is what the
documentation tells raw-API users to read. It also ignores the `v` field of `/clob-markets`. On every market checked
here the two methods agree (see "Identifier check"). The pilot (`smoke.py`, `exp_bids.py`, `exp_rewards.py`) contains
no format logic of its own and does not need any: everything goes through `create_limit_order`. That is why a grep for
a V2 branch in `smoke.py` finds nothing.

### Markets used (public reads, 2026-12-01 05:43-05:46 UTC)

| Label | condition id | Gamma `version` | `/book` `version` | `/clob-markets` `v` | neg_risk | tick | best bid | ends |
| - | - | - | - | - | - | - | - | - |
| V2 standard | `0x016a8734bda73757cfd17847c04e39eaf5000000000000000000000000000000` (Will Binance delist WLFI by March 31, 2027?) | v2 | v2 | v2 | false | 0.01 | 0.08 | 2027-04-01 |
| V2 neg-risk | `0x02f2a9997a7230196c9c49f5838c532ed4000400000000000000000000000000` (VEI 4+ eruptions, "exactly 0") | v2 | v2 | v2 | true | 0.01 | 0.03 | 2028-01-01 |
| v1 standard | `0xa467b14d51f01b957109d9cbb1d6c124fab2a089d52ed8f471d23c2812e743b7` (Xi Jinping out before 2027?) | v1 | absent | v1 | false | 0.001 | 0.011 | 2027-01-01 |
| v1 neg-risk | `0x0f49db97f71c68b1e42a6d16e3de93d85dbf7d4148e3f018eb79e88554be9f75` (Newsom 2028 Dem nomination) | v1 | absent | v1 | true | 0.001 | 0.114 | 2028-11-08 |

None of these is a sports market, and all end more than 7 days from now. Orders were placed on the YES outcome (the
first entry of Gamma `clobTokenIds`), at 0.01 (0.001 on v1 standard), size 5 (the market `min_order_size`),
`post_only=True`, expiration now+1 h.

### How the signatures were checked

The orders were built by `smoke.offline_client(throwaway_key, wallet).create_limit_order(...)`, the same call that
`exp_rewards.RealEnv.sign` makes. The only difference from a pilot dry run is that the SDK's market-metadata cache was
pre-filled, using the SDK's own parser `_parse_market_info`, from the public `/clob-markets` records I fetched. The
token -> condition mapping came from Gamma. During the run every HTTP send was blocked and recorded: there were zero
attempts.

Independent verifier (my own EIP-712 code; only keccak and secp256k1 recovery come from libraries): it recomputes
`hashStruct(Order)` (and `hashStruct(TypedDataSign)` for Deposit Wallets) from the order's fields. It then builds the
digest `0x1901 ‖ domainSeparator ‖ structHash` for eight candidate domains: the three documented domains, the two
pre-April legacy version-"1" domains, and three cross combinations (version 2 with the V2 address, version 3 with each
CTF address). For each digest it recovers the signer and compares it with the throwaway address.

| Market | Deposit Wallet (type 3, pilot default) | EOA (type 0) | Proxy (type 1) |
| - | - | - | - |
| V2 standard | only `"3"` / `0xe333...` | only `"3"` / `0xe333...` | only `"3"` / `0xe333...` |
| V2 neg-risk | only `"3"` / `0xe333...` | only `"3"` / `0xe333...` | only `"3"` / `0xe333...` |
| v1 standard | only `"2"` / `0xE111...` | only `"2"` / `0xE111...` | only `"2"` / `0xE111...` |
| v1 neg-risk | only `"2"` / `0xe222...` | only `"2"` / `0xe222...` | only `"2"` / `0xe222...` |

For Deposit Wallet signatures (317 bytes) the trailer also checks out. `appDomainSeparator` equals the separator of the
documented domain for that market. `contentsHash` equals my `hashStruct(Order)`. `contentsType` is the documented
`ORDER_TYPE` string, followed by its length.

Order fields compared with the documentation, all 12 orders:
- Struct fields, in order: `salt, maker, signer, tokenId, makerAmount, takerAmount, side, signatureType, timestamp,
  metadata, builder`. These match lines 382-394.
- `side` BUY (0). `makerAmount` = price x size in 6-decimal USD: 50000 for 0.01 x 5, 5000 for 0.001 x 5.
  `takerAmount` = 5000000 (5 shares). These match lines 265-291.
- `metadata` and `builder` are zero. `timestamp` is Unix milliseconds, within 2 minutes of now. `salt` is random,
  at most 53 bits (safe for JSON numbers).
- maker/signer by wallet: Deposit Wallet has maker = signer = wallet. Proxy has maker = wallet, signer = account
  signer. EOA has maker = signer = EOA. This matches the table at lines 311-316.
- `tokenId`: on V2 markets it is the Position ID (Gamma `clobTokenIds` equals `positionIds`, in the V2 namespace). On
  v1 markets it is the CTF token id (not in the V2 namespace).
- The SDK's post body, built offline and not sent, has `order.{builder, expiration, maker, makerAmount, metadata,
  salt, side, signature, signatureType, signer, takerAmount, timestamp, tokenId}`, `orderType: "GTD"`,
  `postOnly: true`, `deferExec`, `owner`. These are the keys of the documented request body (lines 524-546).

### Identifier check (where the SDK and the documented rule could disagree)

- V2 markets: Gamma `clobTokenIds` equals `positionIds`. The CLOB reward record (`/rewards/markets/{cid}`, the source
  `exp_rewards.reward_info` uses) lists the same ids. All of them are in the V2 namespace, so the pilot's token
  source leads to V2 signing.
- v1 standard market (Xi Jinping): Gamma also carries `positionIds`, and those ids ARE in the V2 namespace, while
  `clobTokenIds` (and the reward record) hold the CTF ids. If any code passed `positionIds[i]` for a v1 market, the
  SDK would sign with the V2 domain against a CTF book. The pilot does not do this today: `RealEnv.market` uses
  `outcomes.*.token_id` (= `clobTokenIds`) and `reward_info` uses the reward record's token ids. This is the one
  place where a future edit could break the format choice.

## Before a live session, the operator must check

1. `python -c "from polymarket.version import __version__; print(__version__)"` in `pilot/.venv` prints `0.20.1`.
   `smoke.py` enforces this pin. Do not upgrade the SDK without repeating this check.
2. For each market the session will quote: `GET https://clob.polymarket.com/book?token_id=<the token the pilot will
   sign>` and confirm the expected pairing. `version: "v2"` must go with a token id that is the market's `positionIds`
   entry. No `version` must go with a `clobTokenIds` entry that differs from `positionIds`. Never feed Gamma
   `positionIds` of a v1 market to the pilot.
3. Confirm the wallet type the live client reports (`describe_identity`): `DEPOSIT_WALLET`/`OWNER`, `PROXY`, or `EOA`.
   If it reports `SESSION_KEY`, the key does not belong to `PM_WALLET`. That case was not covered here: its signature
   gets an extra session-signer wrapper.
4. The wallet must have trading approvals for the V2 exchange `0xe3333700...` (and for the Position Manager) as well as
   for the CTF exchanges. The SDK's `setup_trading_approvals` covers `exchange_v3`
   (`_internal/actions/relayer/approvals.py:280,324`). A V2 order can be correctly signed and still fail for lack of
   approval or pUSD balance.
5. The first live order is the only real proof that the venue accepts the signature. Read the post response: a 4xx
   that names the signature or the domain means stop the session.

## Reproduction

The script and the saved public responses are in the checker's scratch directory (not in the repository, may be
cleaned): `sign_check.py` (run with `pilot/.venv/bin/python -I -B`, network blocked) and `net/` (Gamma lists, books,
`/clob-markets`, reward records, `requests.log`). The key was generated in memory for the run and discarded. This
report gives no key, signature or wallet address. The throwaway address is referred to only as "throwaway address".

Requests made (all public GET, User-Agent `research-probe/1.0`, spaced at least 2 s per host):
gamma `/markets/keyset` x3 (one of them a 422 because of an invalid `order` parameter); clob `/book` x4,
`/clob-markets/{cid}` x4, `/rewards/markets/{cid}` x2.

## Independent verification

Verifier: a second agent, 2026-12-01 05:48-05:53 UTC, own code, own throwaway key, no order posted, no authenticated request.

### Verdict: PASS (agrees with the first agent)

For the two markets named above and one more new-format market I picked, the pilot's dry-run call builds the documented
11-field `Order` and signs it under the domain the documentation prescribes for that market's format, and under no other
of the nine candidate domains tried. Whether the venue accepts these orders cannot be verified offline. Only the first
live order can show it.

### What I did (independently of the first agent's script and data)

- Documentation. I read `data/pm_docs/trading_place-orders.md` lines 213-560 myself. Lines 296-306 give the domain table
  (v2 book -> version `"3"` at `0xe3333700...`; CTF book -> version `"2"` at `0xE1111800...` or, for neg-risk,
  `0xe2222d27...`; name `Polymarket CTF Exchange`, chain 137). Lines 311-316 give the wallet table. Lines 318-411 give the
  11-field `Order` and the Deposit Wallet `TypedDataSign` wrapper. Lines 446-516 give the ERC-7739 trailer. The first
  agent's summary of these lines is accurate. Also correct: `changelog_predictions.md` line ~337 (CLOB V2 cutover, domain
  `"1"` -> `"2"`) and line 75 (Nov 12, `py-clob-client-v2` on Amoy, chain 80002).
- SDK path, read by me. `exp_rewards.RealEnv` does not override `sign`, so it inherits `exp_bids.RealEnv.sign`
  (exp_bids.py:383-385), which calls `create_limit_order(..., side="BUY", post_only=True, expiration=...)`. In dry-run
  the client is `smoke.offline_client` (exp_rewards.py:1435). From there: `secure.py:2214` -> `2580` -> `limit.py`
  `_build_limit_order_draft` (exchange from `resolve_order_exchange_address`, `context.py:66-71`) -> `orders.py:38`
  (`protocol_version="3" if is_v2_position_id(...) else "2"`) -> `typed_data.py`. The first agent cites `orders.py:119`.
  That line does not exist (the file has 75 lines); the logic is at line 38. Minor citation slip; the content is right.
- Market format, labelled from the order book. I did not rely on Gamma alone. My own `GET /book` reads (05:49 UTC):
  `0x016a8734...` `version: "v2"`, `neg_risk: false`, tick 0.01; `0xa467b14d...` no `version`, `neg_risk: false`,
  tick 0.001; extra market `0x02b5d7fc35731cc25f63ca68d9dc3bd2cc000b00000000000000000000000000` ("Will the lowest
  temperature in Munich be -10°C or below on December 2?", Gamma `version` v2) `version: "v2"`, `neg_risk: true`,
  tick 0.01. Gamma `version` agrees for all three. No market is mislabelled in the first agent's report.
- Signing. With a key from `Account.create()` held in memory only, I built orders by calling the pilot's own method
  `exp_bids.RealEnv.sign` on a `smoke.offline_client` (Deposit Wallet derived from the key, the pilot default; and EOA
  with wallet = throwaway address): YES token, price = one tick, size 5, GTD, `post_only=True`, expiry now+1 h.
  6 orders (3 markets x 2 wallet types). Proxy was not repeated.
- Unlike the first agent, I did not pre-fill the SDK's market cache. I let the SDK make its own metadata reads through a
  guarded httpx transport. The guard allowed only GET to `clob.polymarket.com`/`gamma-api.polymarket.com` on
  `/markets-by-token/`, `/clob-markets/`, `/book`, `/tick-size`, `/neg-risk`, only without any `POLY_*` or
  `Authorization` header, at least 2.1 s apart, with User-Agent `research-probe/1.0`; async sends were blocked
  outright. Result: 12 GETs (`/markets-by-token/{token}` and `/clob-markets/{cid}` per order), none with a `POLY_*`
  header, nothing blocked, no POST. So the offline client's metadata step is the same public reads the live client
  makes. This closes the first agent's unknown about pre-filled metadata, for the metadata step only.
- Verification, my own EIP-712 code. Encoding written by hand (keccak from `eth_utils`, recovery from `eth_keys`;
  no SDK or `eth_abi` encoding used). Exchange addresses typed from the doc table, not imported from the SDK. For each
  order: `hashStruct(Order)`; for type 3 also `hashStruct(TypedDataSign{contents, "DepositWallet", "1", 137, wallet,
  0})` with typehash `TypedDataSign(...)Order(...)`. Then the digest `0x1901 || domainSeparator || structHash` for all 9
  domains (versions `"1"`, `"2"`, `"3"` x the three exchange addresses), recovery from the first 65 bytes, compared with
  the throwaway address.

| Market (book label) | Deposit Wallet (type 3) | EOA (type 0) |
| - | - | - |
| `0x016a8734...` v2, standard | only `"3"` @ `0xe333...` | only `"3"` @ `0xe333...` |
| `0x02b5d7fc...` v2, neg-risk (my extra) | only `"3"` @ `0xe333...` | only `"3"` @ `0xe333...` |
| `0xa467b14d...` CTF, standard | only `"2"` @ `0xE111...` | only `"2"` @ `0xE111...` |

All 6 orders: tokenId = the token passed in (V2 namespace for both v2 markets, not for the CTF one); maker/signer per
the doc table (Deposit Wallet: maker = signer = wallet; EOA: maker = signer = throwaway address); side 0;
makerAmount 50000 (0.01 x 5) on v2 and 5000 (0.001 x 5) on CTF; takerAmount 5000000; metadata and builder zero; salt at
most 53 bits; timestamp in ms; `order_type` GTD, `post_only` true, expiration equal to the requested one. Deposit Wallet
signatures are 317 bytes, and their trailer is as documented: appDomainSeparator equals the expected domain's
separator, contentsHash equals my `hashStruct(Order)`, contentsType is the documented `ORDER_TYPE` with its 2-byte
length. The SDK's offline post body (`build_post_order_request`, not sent) has `deferExec, order{13 keys}, orderType,
owner, postOnly`, matching doc lines 524-546 and 689-719.

### Points the first report should carry (additions, not corrections of the verdict)

1. Token source vs the documented rule. `market-data_market-details.md` lines 163-185 show a v2 Gamma example with
   `clobTokenIds: null` and say to use `positionIds` for v2. The pilot takes its tokens from the SDK's
   `Market.outcomes.*.token_id`, which is parsed from `clobTokenIds` (`models/gamma/market.py:529-570`). Today this is
   harmless: in my Gamma keyset read of 60 open v2 markets, 60 of 60 had `clobTokenIds` equal to `positionIds`. If a v2
   market ever came with `clobTokenIds` null, `exp_rewards` would refuse it ("market tokens unknown",
   exp_rewards.py:426-428). That is a safe failure, not a wrong signature.
2. The first agent's v1 hazard is real. The Xi Jinping (v1) market's Gamma `positionIds` are in the V2 namespace (my bit
   check). If such an id were signed, the SDK would pick domain `"3"`/`0xe333...` against a CTF book. The pilot does not
   use `positionIds`.
3. Not verified by me: the Proxy wallet type, a v1 neg-risk market, the SESSION_KEY signer path, wallet approvals and
   pUSD, and venue acceptance. Acceptance is not verifiable offline. The first agent's report says so correctly.

Reproduction (scratch, not in the repository, may be cleaned):
`/tmp/claude-0/-home-user/05556429-066d-541b-b886-b8da26bcc648/scratchpad/vv/verify.py`, run with
`pilot/.venv/bin/python -I -B verify.py net/tokens.txt net`; saved public responses and output in the same folder
(`net/`, `out.json`; no key, signature or address is saved). My public requests: gamma `/markets` x1,
`/markets/keyset` x1; clob `/book` x3; plus the SDK's 12 guarded GETs above (and 2 more from a first run that crashed
in my own code after the first market's metadata reads).
