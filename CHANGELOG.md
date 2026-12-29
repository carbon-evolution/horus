# Changelog

All notable changes to HORUS. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## Unreleased

### Security

- **Downloads have a size limit** (#67). The ETL refuses an answer over 20 MB, and an OpenDART ZIP that unpacks to more
  than 200 MB, and keeps the last good data. Before, a broken or hostile feed could use up the machine's memory.

### Fixed

- **A missing price history is no longer stored as 0%** (#134). It showed listed companies as "Private". Screens now
  show "—" when there is no figure and 0.0% for a real zero, and the sector's average YTD leaves out private companies.
- **The Financials page opens when a company has no profit figure** (#137). It was blank for semiconductors. The company
  shows "—" and is left out of the combined profit and margin, with a note.
- **The check against government filings is clearer.** Its difference column is labelled "Yahoo vs filing" instead of "Δ",
  which read like growth, and it says when the two agree exactly.
- **Refreshing one source keeps the data that later stages add** (#135). `make ingest.yahoo`, `.derive`, `.comtrade`,
  `.gdelt`, `.sec`, `.sec_facts` and `.patentsview` also re-run those stages, and report any that fail.

## 0.2.0 - 2026-12-20

**Upgrading needs action:** set `POSTGRES_PASSWORD` and `REDIS_PASSWORD` first. See "Upgrade notes" below.

### Added

- **Links from filings.** Suppliers, customers and partners that companies name in SEC filings appear in the Supply
  Chain Network, the 3D map and the Suppliers page, with a link to each filing (#74, #76, #80). The hand-entered links
  are checked against annual reports (#110).
- **Financials from government filings:** up to 8 reported quarters per listed company, from SEC EDGAR, Korea OpenDART
  and others, and a computed health score (#84).
- **Deals and partnerships** from SEC 8-K, Korea DART and headlines (#86), and **news** for private companies and
  China and Hong Kong exchange announcements (#88).
- **Trade data:** US goods trade by country (#102), WITS import tariffs and company-stated patent counts (#100), WTO
  export restrictions per material (#104) and product regulations (#106).

### Removed

- **Invented figures are gone.** Generated or unsourced prices, spend, performance, risk and ESG values were replaced by
  real sources (World Bank, INFORM, NVD, UN Comtrade) or by "no data" (#82, #90, #92, #94, #96, #98, #112).

### Changed

- **Works on phones and by keyboard** (#130). Below 768 px the sidebar opens from a menu button instead of covering
  two thirds of the screen. Table rows and sort headers work with Tab, Enter and Space, and the sort order is
  announced. The sidebar's Data Sources list no longer shows green dots, which were the same whatever the sources'
  real state; it links to the Data Sources page.

### Fixed

- **Pages load when Redis is down** (#127). Redis errors, slow answers (over 0.5 s) and unreadable cached values
  fall back to Postgres instead of holding the page for over a minute and returning a 500. The web app reconnects
  by itself when Redis returns.

- **Data Sources shows which feeds really answered** (#129). The status comes from each feed's own requests in the
  latest ingest (new table `feed_sync`), not from dataset timestamps, which the sample data refreshes on every
  ingest. A feed that did not answer is `offline` with the time it last worked. The statuses are right after the
  first ingest with this version.
- **An error sent with HTTP 200 no longer replaces good data** (#129): OpenDART quota errors, Wikidata, World Bank
  and API-gateway errors fall back to the cached answer. WITS no longer saves a refused request as "no tariff" for
  30 days.

### Security

- **API keys stay out of ingest logs** (#129). Failed requests are reported without configured keys or key-like URL
  parameters, in the Prefect flow and in `make ingest.<source>`.
- **No default credentials** (#61). `docker-compose.yml` requires `POSTGRES_PASSWORD` and `REDIS_PASSWORD`
  from `.env` (it used to default the Postgres password to `scr`, and Redis had none). Redis now runs with
  `requirepass`. `.env.example` holds `CHANGE_ME` placeholders. The ETL (`etl/config.py`) and the web app
  (`src/lib/env.ts`) stop with a message naming the variable when `DATABASE_URL` or `REDIS_URL` is unset,
  instead of a `KeyError` or a silent fallback.
- **Optional access gate** (#62). `HORUS_BASIC_AUTH=user:password` or `HORUS_ACCESS_TOKEN` turns on a check in
  `src/proxy.ts` for every request, including `/api` and prefetch requests, using a constant-time compare. A
  malformed setting denies every request.
- `npm run dev` / `npm start` listen on `127.0.0.1` by default (`HORUS_HOST` to change it), and the server
  warns when it is open and bound to, or reached through, a non-loopback address.
- The ETL test harness no longer falls back to the dev database (which `fresh_db` truncates) when it cannot
  create `<db>_test`.

- **`/api/search` input limits** (#64). Unknown `industry` or a `q` over 64 characters is a 400 (empty
  `groups` plus `error`) before any data is loaded; the search box has the same `maxLength`. The logic moved to
  `src/lib/search.ts`.
- **Feed links are scheme-checked** (#64). `safeHref` renders only app paths and `https:` URLs for filing and
  alert links; anything else (`javascript:`, `data:`, `http:`, `//host`) is not rendered as a link.

### Tests

- Web unit tests for `src/lib` (provider over in-memory Redis/Postgres, dataset reader, fixtures integrity,
  maritime routing, nav/logo tables, search, safeHref, env, access gate), the proxy and the search route (#63).
  Web coverage in CI: 1.06% to 27% of `src/`, 4.31% to 96% of `src/lib`. `npm test` now runs with
  `--conditions=react-server` so modules that import `server-only` can be tested.

### Upgrade notes

**Action needed on an existing install.** After pulling, `docker compose` refuses to start until `.env` sets
`POSTGRES_PASSWORD` and `REDIS_PASSWORD`. Postgres ignores `POSTGRES_PASSWORD` on an existing volume, so either
set it to the password already in your `DATABASE_URL`, or rotate the password with `\password scr` in
`docker exec -it scr_postgres psql -U scr -d scr_radar` and then update `POSTGRES_PASSWORD` and `DATABASE_URL`.
Add `REDIS_PASSWORD` and put it in `REDIS_URL` (`redis://:<password>@127.0.0.1:6380`); update `.env.local` too if
it sets either URL. Then `docker compose up -d` (recreates the containers and keeps the data volume) and
`cd etl && ./.venv/bin/python warm.py`. Full steps: README, "Upgrading an existing install".

If you reached the dashboard from another device, start it with `HORUS_HOST=0.0.0.0` and set an access gate.
