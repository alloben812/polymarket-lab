# Fixtures: public agency release pages for parser tests

Saved from the owner's Mac (Serbia, home connection) by the local Claude session on 2026-11-30, at the coordinator's
request (journal `20261130-1119Z-claude-claude-local-week-plan.md`, p. 5), under the owner's permission of 2026-11-30
(item 3: public agency pages may be saved as samples on a separate branch). One plain GET per page, User-Agent
`Mozilla/5.0 (research; release-timing probe)`. These are public documents of US federal agencies.

| file | source URL | fetched (UTC) | HTTP | bytes | sha256 | content |
|---|---|---|---|---|---|---|
| `fed-monetary20261028a.htm` | https://www.federalreserve.gov/newsevents/pressreleases/monetary20261028a.htm | 2026-11-30 11:28:22 | 200 | 83055 | `88ac4834cbbab70428b6351237e7f291c944a0baff65147f85d1314d16333706` | FOMC statement of 28 Oct 2026 (latest rate statement; target range 3-3/4 to 4 percent; one vote paragraph with a 1/4-point dissent) |

The latest statement was taken from the Fed monetary press-release feed
(https://www.federalreserve.gov/feeds/press_monetary.xml, item "Federal Reserve issues FOMC statement",
Wed, 28 Oct 2026 18:00:00 GMT). The URL pattern for statements is `/newsevents/pressreleases/monetary<YYYYMMDD>a.htm`.

## BLS pages: not saved (access refused to scripts)

`https://www.bls.gov/news.release/jolts.nr0.htm`, `empsit.nr0.htm` and `cpi.nr0.htm` answered **403 "Access Denied"**
(server AkamaiGHost, `cache-control: no-cache, no-store, must-revalidate`) to every scripted request from the Mac on
2026-11-30 11:23 UTC (3 requests per page, 2 s apart), the same as from the cloud sandbox on 2026-11-27. The refusal
page says: "Automated retrieval programs (commonly called "robots" or "bots") can cause delays and interfere with
other customers' timely access to information. Therefore, bot activity that doesn't conform to BLS usage policy is
prohibited." The BLS Terms of Use (https://www.bls.gov/bls/blsterms.htm) say robots that carry no information to
contact their owner may be blocked, and that multiple-per-second download attempts count as excessive. The sanctioned
automated path is the BLS Public Data API (https://www.bls.gov/developers/). The refusal was not circumvented (no
browser User-Agent was faked). If BLS samples are needed, a person can save the pages from a normal browser and add
them here with the same table row (URL, time, sha256).
