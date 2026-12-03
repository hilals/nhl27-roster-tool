# Spike: AHL sync data source — candidate feeds and terms-of-service review

Issue #18 (plan item 18). This document only; no code changes (AGENTS.md §6).
All ToS/robots checks below were verified **live** on 2026-11-08 via direct
fetches (theahl.com was Cloudflare-gated for raw curl, so its pages were read
through the Wayback Machine's raw snapshot `id_` URLs; everything else fetched
directly). Verdicts that cannot be settled from public documents are marked
**UNRESOLVED** and routed to the maintainer — per ROADMAP.md §5, the legal
verdict must be approved by the maintainer before issue #19 ships a fetcher.

## 1. Candidates at a glance

| | (a) HockeyTech / "LeagueStat" feed (theahl.com) | (b) NHL api-web prospects | (c) StatsCrew (current static source) | (d) DailyFaceoff |
|---|---|---|---|---|
| URL pattern | `https://lscluster.hockeytech.com/feed/index.php?feed=statviewfeed&view=roster&key=<appKey>&client_code=ahl&site_id=0&league_id=4&lang=en&season_id=<S>&team_id=<T>` | `https://api-web.nhle.com/v1/prospects/<TRI>` | no API — human-readable HTML site, scraped manually one-off | no AHL coverage at all (NHL only) |
| Auth | public `<appKey>` embedded in the site's own JS bundles (never committed; placeholder only); `client_code=ahl` | none | none | none |
| Roster fields | name, position, shoots/catches, jersey, height, weight, **ISO birthdate**, birthplace, player_id | first/last, sweater, positionCode, shootsCatches, height/weight, **ISO birthDate**, birthCity/country | whatever the manual scrape recorded: name, pos, DOB | — |
| Lines / injuries / stats | **none** in the roster feed | none | none | — |
| Update frequency | live (roster = site's current state; the site app itself only caches bootstrap ~60 s); separate daily report exists but has standings/leaders only, no rosters | per-NHL-club curated pool, updated whenever the NHL updates it (seasonal-ish) | static, as of the 2026-10-20 scrape | n/a |
| Scope for AHL | **full league**: 32 clubs, all players | **not a roster source**: pools are small curated per-NHL-club prospect lists with **no AHL-affiliation/assignment field** → supplement only | full league (manual) | — |

Candidate (b) is therefore not a viable primary source: `api-web.nhle.com/v1/prospects/<TRI>`
returns a handful of curated prospects per NHL club and has no field saying
which (if any) of them is assigned to the AHL farm team. It can complement a
roster source (e.g. birthdate for a player missing from the farm feed), which
is how the repo already uses that API for the NHL side (`tool/nhlapi.py`,
`/v1/roster/<TRI>/current`). Candidate (d) is listed for completeness only —
the DFO source in `tool/sources/dailyfaceoff.py` is NHL-only.

### (a) How the HockeyTech feed works (reverse-engineered from the site's own JS)

- theahl.com's stats app is the HockeyTech "statview" 1.4.1 platform
  (HockeyTech is now operated as FloSports, Inc.); AngularJS app on
  WordPress/WP Engine, bundles served from `https://lscluster.hockeytech.com/statview-1.4.1/js/`
  — these bundles are **not** behind Cloudflare, so the endpoint details below
  were read directly from the site's `base.r3.js` config and
  `ht-controller.js` (`RosterCtrl.getData`).
- `view=bootstrap` returns the current league id (4 = AHL), the current
  season id (94 = 2026-27 Regular Season at time of writing), all 32 team
  ids/codes, and the division structure (Atlantic 15, North 16, Central 24,
  Pacific 25). A fetcher should call bootstrap first and never hard-code
  season/team ids.
- `view=roster` is **JSONP-capable but works with a plain request**: the
  response is paren-wrapped JSON (`( {...} )`) when no `callback` parameter is
  sent — strip the first/last character and `json.loads`.
- Per-team call (`team_id=<T>`): 32 calls for the full league. Each response
  carries `teamName` at the top level, so club attribution is unambiguous.
- Verified one-call variant (`team_id=-1`): returns **all 32 clubs in a
  single response** (checked: 812 F/D/G player rows across the league) but
  `teamName` is `null` and **no row carries a team field** — it cannot
  attribute players to clubs, so a per-club consumer must use the 32 per-team
  calls (or join via bootstrap + per-team rosters).
- Club rosters are grouped in sections `Forwards / Defenders / Goalies /
  Team Personnel`; position codes are club-dependent — most clubs send
  `LW`/`C`/`RW` but several send a generic `F`, and goalies have `catches`
  instead of `shoots`. `Team Personnel` rows (coaches/staff) carry
  name + role only.

## 2. Terms of service / robots.txt — live findings and verdicts

Short quotes below are kept verbatim (they are short); everything else is
paraphrased. Full pages: follow the links.

### (a) AHL / theahl.com — the feed

- `theahl.com/robots.txt`: allows crawling; only `Disallow: /wp-admin/`,
  `Crawl-delay: 10`. **robots.txt is not a license** — it does not authorize
  anything the ToS forbids.
- `theahl.com/terms-of-use` (AHL terms of use) **explicitly bans automated
  access**: no "deep-link", "page-scrape", "robot", "spider" "or other
  automatic device, program, algorithm or methodology" may be used to access
  site content "through any means not purposely made available through the
  Site", and it bans **redistribution** of content (including use "for any
  commercial enterprise") without express written consent.
- The feed hosts (`lscluster.hockeytech.com`, `admin.leaguestat.com`) have no
  robots.txt (HTTP 404 — no signal). The underlying company (FloSports,
  Inc., formerly HockeyTech) publishes a ToS at flosports.tv that is a
  JS-rendered Webflow shell unreadable via static fetch — moot, because the
  AHL's own terms govern content served on theahl.com's behalf.

**Verdict:** automated fetching of the feed and shipping a fetcher that
redistributes the data in this repo both fall squarely inside the AHL's
prohibited "page-scrape / automatic device" and redistribution clauses.
**UNRESOLVED — maintainer must confirm** which of:
1. seek permission from the AHL (email the league's web/data contact, ask for
   written consent for a personal, non-commercial local tool and for the
   fetcher code shipping in the open repo), or
2. accept the risk of a **local-only** fetcher (never committed, fetched on
   the maintainer's machine, data treated like the local `data/ahl_rosters.txt`
   file — i.e. never committed), or
3. decline the feed and keep the static file source.

### (b) NHL api-web.nhle.com

- `nhl.com/info/terms-of-service` (NHL entities): prohibits "unauthorized
  spidering, scraping, or harvesting" and limits use of the Services to
  "non-commercial, informational, personal use".
- The repo **already depends on this API** for NHL-side rosters
  (`tool/nhlapi.py`, no key, plain GET), and `data/README.md` classifies the
  NHL API outputs as "Regenerable from public API".

**Verdict:** personal, non-commercial use is permitted by the ToS, and the
repo's existing precedent covers it. Shipping a fetcher that hits the API in
an open repo is a grey area (public, keyless, low volume) but is already
accepted practice in this project. **No maintainer action needed** for the
prospect-pool use described in §4.

### (c) StatsCrew (current static source, `data/ahl_rosters.txt`)

- `statscrew.com/termsofservice/` (current as of the page's own
  2026-11-07 update note): full-text check found **no clauses** addressing
  scraping, automated access, redistribution, commercial use or sublicensing
  — the ToS covers arbitration and liability only. It also grants **no
  explicit license** for the data.
- Note the conflict: `data/README.md` records "restrictive terms" for
  statscrew.com. The live ToS does not contain such terms as of 2026-11-08.
  Either the README note is stale or refers to something the ToS page no
  longer covers — **flagged for maintainer correction** (README update is a
  one-liner, out of scope for this doc).

**Verdict:** a one-off *manual* scrape for personal use (what
`data/ahl_rosters.txt` already is, kept local and uncommitted) is consistent
with the ToS as written. Shipping an **automated** StatsCrew fetcher in the
repo is not covered by any clause — **UNRESOLVED**, but moot if the maintainer
picks option (a-2) or (a-1) above, since the static-file fallback is the
default either way.

### (d) DailyFaceoff

- No ToS page found: the footer links a privacy policy only, and
  `dailyfaceoff.com/terms-of-service` returns 404. robots.txt allows public
  pages. Site operator: The Nation Network Ltd.
- The DFO source is **already shipped** in `tool/sources/dailyfaceoff.py`
  (NHL only), so the repo's precedent covers it.

**Verdict:** allowed on the same footing as the existing shipped source.
Irrelevant to AHL anyway — DFO carries no AHL coverage.

## 3. Verified sample response shape (structure only)

Captured live on 2026-11-08 for three clubs (Charlotte Checkers team_id 384,
Grand Rapids Griffins 328, Hartford Wolf Pack 307; `league_id=4`,
`season_id=94`). Values below are **placeholders showing the format, not
player data**; raw responses were kept outside the repository.

```json
( {
  "teamName": "<Club Name>",
  "teamLogo": "https://lscluster.hockeytech.com/download.php?file_path=img/logos/<T>_94.jpg&liaf=1&client_code=ahl",
  "seasonName": "2026-27 Regular Season",
  "divisionName": "<Atlantic|North|Central|Pacific>",
  "roster": [ {
    "sections": [
      {
        "title": "Forwards",            // then Defenders, Goalies, Team Personnel
        "headers": {
          "tp_jersey_number": "…", "name": "Name", "position": "Position",
          "shoots": "Shoots/Catches", "height_hyphenated": "Height",
          "w": "Weight", "birthdate": "Born", "birthplace": "Birthplace",
          "player_id": "…"
        },
        "data": [
          {
            "row": {
              "name": "Lastname, Firstname",
              "position": "C",              // or LW/RW, or generic "F" (club-dependent); "D"; "G"
              "shoots": "L",                // "catches" for goalies instead of "shoots"
              "birthdate": "1998-07-31",     // ISO — feeds AhlMatcher's DOB tie-break directly
              "birthplace": "City, Country",
              "height_hyphenated": "6-1",
              "w": "210",
              "tp_jersey_number": "12",
              "player_id": "12345"
            },
            "prop": { "name": "{'playerLink': '12345', 'seoName': '<slug>'}" }
          }
        ]
      }
    ]
  } ]
} )
```

Structural notes:

- response is paren-wrapped (JSONP-style) even without a `callback` parameter;
  strip the wrapping parens before `json.loads`.
- `roster` is a **list of blocks**, each block holding `sections`.
- `Team Personnel` rows contain only `name` (+ role text) and their `prop` is
  a **list**, not a dict — parser must not assume the player shape.
- no lines, no injuries, no stats, no depth charts anywhere in the feed.
- one-call `team_id=-1` variant: same section layout, all clubs concatenated,
  `teamName: null`, no per-row team field (see §1).

## 4. Recommendation and fallback

**Recommended (default, shippable without new permission): keep the static
file source** — `tool/sources/ahl.py` already wraps `data/ahl_rosters.txt`
(local-only, uncommitted, manually refreshed). This keeps #19 unblocked: the
matcher and change-set machinery are source-agnostic, and a better source can
be swapped in later.

**Preferred live source if the maintainer clears the legal question: the
HockeyTech feed** (candidate a) — it is the only source that serves full,
current, league-wide AHL rosters with birthdates (the one field
`AhlMatcher` needs for its DOB tie-break) in machine-readable JSON. It is
exactly the feed theahl.com itself ships. Per the §2 verdict this requires
either written AHL consent (a-1) or an explicit maintainer risk acceptance
for a local-only fetcher (a-2).

**Not viable as primary:** NHL prospects API (no AHL-assignment field, curated
subsets); StatsCrew automated fetcher (no ToS basis); DailyFaceoff (no AHL).

### What issue #19 needs from the winning source

Per-AHL-club rosters, i.e. for each of the 32 clubs a `SrcTeam` with a
`SrcPlayer` per player carrying:

| SrcPlayer field | feed field | note |
|---|---|---|
| `name` | `row.name` | "Lastname, Firstname" — #19 must normalize to first/last for matching |
| `pos` | `row.position` | `LW/C/RW/D/G` **or generic `F`** (club-dependent) — needs the same pos-group handling `dfo_match` uses; goalies are `G` with `catches` |
| `dob` | `row.birthdate` | ISO date — feeds `AhlMatcher.find`'s birth-year tie-break directly; **the critical field** |
| `shoots` | `row.shoots` / `row.catches` | optional extra, not used by the matcher |
| `extra` | `tp_jersey_number`, `player_id` | optional; useful for diagnostics/dedup |

Plus: club identity (`teamName` from the per-team feed, or bootstrap team
codes) mapped to the repo's team keys — note the feed now says
**"Hamilton Hammers"** (HAML, team_id 457; Coachella Valley 445 is new)
whereas `tool/ahl_match.py` still carries the `GAME_NAME = {'Bridgeport':
'Hamilton'}` bridge, so the name mapping must be revisited in #19. Lines and
injuries are unavailable in **every** candidate, so #19's optional
lines/injuries capabilities stay unimplemented for AHL.

## 5. Open questions for the maintainer

**Maintainer verdict (2026-11-08):** the static CSV source (`tool/sources/ahl.py`
over `data/ahl_rosters.txt`) is the source for issue #19 — it avoids the ToS
issues of the live feed, is clean and reproducible, and works with the
existing `AhlMatcher`. If a live feed is ever consented (a-1) or accepted
local-only (a-2), it can slot in behind the same `Source` interface.
The stale `data/README.md` "restrictive terms" note was corrected on 2026-11-08.

1. ~~**AHL feed verdict (gates everything):**~~ answered — see verdict above.
2. ~~If a-1: who contacts the AHL, and do we ask for (a) personal-use fetch
   permission only, or (b) permission to ship the fetcher in the open repo?~~
   Moot — the static CSV was chosen, so no AHL consent is needed.
3. ~~DATA_POLICY.md / README: the `data/README.md` note calling StatsCrew
   "restrictive terms" contradicts the live ToS (no such clauses found on
   2026-11-08) — update the README note, or point to what the restriction
   actually was?~~ Done — `data/README.md` corrected on 2026-11-08.
4. ~~If the feed is accepted for local use: should the (never-committed) fetch
   helper live in `user/` or a local script outside the repo, and should
   `DATA_POLICY.md` gain an explicit line like "AHL feed data: local only"?~~
   Moot — the live feed was not accepted.

## 6. Per-league source reviews (issue #22)

All checks below were done **live on 2026-11-09** (direct fetches; where a
domain did not resolve or a page is a JavaScript app shell, that is noted —
it is a "could not verify" verdict, not a clean bill of health). As in §2,
robots.txt is treated as no signal on its own: it is not a license for
anything the site's terms or the platform's terms forbid.

**Outcome:** no league had an acceptable automated feed the maintainer has
signed off, so every league below ships as **manual CSV import** (issue #22
code: `tool/sources/manual_csv.py` — one offline source per league, file
`data/manual_rosters_<league>.txt` in the `data/ahl_rosters.txt` format,
starting from the committed `data/manual_rosters_template.txt`). A live
fetcher for any of them can slot in behind the same `Source` interface once
the maintainer clears the question, exactly as agreed for the AHL in §5.

| League | Official site checked | robots.txt | Terms / platform findings | Verdict |
|---|---|---|---|---|
| ECHL | echl.com | 404 (no signal) | WordPress site ("Built by Patchboard"); stats served by the **LeagueStat cluster** (`cluster.leaguestat.com`, `client_code=echl`) — the same HockeyTech platform as theahl.com. Terms (`/terms`) **strictly prohibit reproduction, copying or redistribution** of site materials without express written consent (§§1–2) and actions that load the site's infrastructure (§10). No explicit "scraping/robots" clause, but the redistribution ban covers a shipped fetcher the same way the AHL's did in §2(a). | manual CSV import |
| OHL | ohl.hockey (DNS failed 2026-11-09); league section at chl.ca/ohl | chl.ca: crawl allowed, `Crawl-delay: 20`, `/wp-json/` disallowed | chl.ca (WordPress) has a **privacy policy but no terms-of-use page**; the `/stats` page shows no identifiable stats platform or JSON endpoint in a static fetch. No machine-readable feed could be verified and no document licenses the data. | UNRESOLVED — manual CSV import |
| WHL | whl.hockey (parked domain, listed for sale); league section at chl.ca/whl | see OHL (chl.ca) | same site/platform as the OHL section | UNRESOLVED — manual CSV import |
| QMJHL (LHJMQ) | q.hockey (DNS failed 2026-11-09); league section at chl.ca/lhjmq | see OHL (chl.ca) | same site/platform as the OHL section | UNRESOLVED — manual CSV import |
| SHL (Sweden) | shl.se (hockeyligan.se 301-redirects there) | 404 error page (no signal) | site "Powered by Sportality" (sportality.se); terms page (`/Villkor-och-integritetspolicy`) covers account terms + GDPR privacy only — no scraping clause and **no data license**. Sportality's data products are not documented as a public API. | UNRESOLVED — manual CSV import |
| Liiga (Finland) | liiga.fi | blank file (no signal) | JS app shell (no roster content in static HTML; sitemap lists `/en/players`, `/en/teams`); the sitemap contains competition/disciplinary rules but **no website terms page** to check. | UNRESOLVED — manual CSV import |
| DEL (Germany) | deutsche-eishockey-liga.de (now 301-redirects to fubasport.com, a football portal — the league domain appears abandoned/squatted; del.de fails TLS) | n/a | the league's current official site could not be located or verified at all | UNRESOLVED — manual CSV import |
| Swiss NL | nationalleague.ch (note: swissleague.ch is a *paragliding* league — a common mix-up) | allows everything except `/api`, `/umbraco`, `/App_Plugins`, `/sb` | JS app (Umbraco): every page, including the legal ones, is a 4.6 KB shell in a static fetch, so **the terms could not be read at all**; the `/api` disallow is no signal in either direction. | UNRESOLVED — manual CSV import |
| Czech league | extraliga.cz (TLS cert mismatch — a `*.centrum.cz` cert served for the host; the site is not verifiable) and hockeyarena.cz (DNS failed 2026-11-09) | n/a | neither candidate site could be checked at all | UNRESOLVED — manual CSV import |

### How a league moves from "manual CSV" to a live source

For any league above, the path is the same as the AHL's (issue #18 → #19):
(1) the maintainer settles the legal question (consent, local-only risk
acceptance, or decline); (2) a fetcher is written behind the
`Source` interface and replaces the manual source's key in
`tool/sources/__init__.py` (the manual league source for that key is simply
removed from `manual_csv.MANUAL_LEAGUES`). Until then the user keeps
`data/manual_rosters_<league>.txt` current by hand — the Sync page's
preview/apply/undo/links machinery is identical across all sources.
