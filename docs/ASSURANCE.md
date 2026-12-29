# Security assurance case

This document argues why HORUS meets its security requirements, and says where it does not. Every claim links
to the code or configuration that backs it, so it can be checked. It covers `main` as of 2026-12-10; report
problems through [SECURITY.md](../SECURITY.md).

## 1. What HORUS is, and its security requirements

HORUS is a read-only dashboard. A Python ETL ([`etl/`](../etl/)) pulls free public data (SEC EDGAR, UN Comtrade,
GDELT, NIST NVD, CISA KEV, Wikidata, Yahoo Finance, PatentsView, OpenDART, Federal Register), writes one JSON
payload per `(industry, dataset)` into Postgres, and copies it into Redis. A Next.js 16 app ([`src/`](../src/))
renders those payloads. No user accounts, no write path from the browser, no file uploads. An optional shared
access gate (HTTP Basic or a bearer token, [`access.ts`](../src/lib/access.ts)) can be switched on for network use.

Requirements:

- **R1 Integrity of the dashboard:** data from feeds or the URL must not run code in a viewer's browser or
  change the database.
- **R2 Confidentiality of secrets:** API keys and database credentials never reach git, the browser or logs.
- **R3 Containment:** Postgres, Redis and the ETL scheduler are not reachable from the network by default.
- **R4 Availability under feed failure:** a broken or hostile feed degrades one dataset, not the app.
- **R5 Supply chain:** dependencies and CI actions are pinned and monitored; changes are reviewed by CI.

## 2. Threat model

### Assets

| Asset | Where |
|---|---|
| Dataset payloads (the dashboard's content) | Postgres `industry_dataset` ([migration](../etl/migrations/)), Redis `scr:{industry}:{dataset}` |
| Optional API keys (`PATENTSVIEW_API_KEY`, `DART_API_KEY`), `POSTGRES_PASSWORD`, `REDIS_PASSWORD`, `DATABASE_URL`, `REDIS_URL`, optional `HORUS_BASIC_AUTH` / `HORUS_ACCESS_TOKEN` | `.env` / `.env.local` (git-ignored), read by [`docker-compose.yml`](../docker-compose.yml), [`etl/config.py`](../etl/config.py), [`src/lib/env.ts`](../src/lib/env.ts) and [`src/lib/access.ts`](../src/lib/access.ts) |
| Raw response cache | `etl/cache/` (git-ignored), written by [`etl/sources/base.py`](../etl/sources/base.py) |
| Source code, CI and the release history | this repository and [`.github/workflows/`](../.github/workflows/) |

### Actors

- **Viewer**: anyone who can reach the web app. Untrusted: controls URLs, query strings and request headers.
  When the access gate is on, only viewers holding the shared credential get past [`proxy.ts`](../src/proxy.ts).
- **Upstream feed**: each public API. Semi-trusted: reached over HTTPS, but its content is third-party text
  (news headlines, filing titles, company names) and may be wrong or malicious.
- **Local user on the host**: trusted; runs `make ingest` and owns `.env`.
- **Contributor**: untrusted until their pull request passes CI and is merged by the maintainer
  ([GOVERNANCE.md](../GOVERNANCE.md)).
- **Dependency publisher**: npm, PyPI and GitHub Actions authors (supply-chain risk).

### Trust boundaries and entry points

| # | Boundary | Entry point | Untrusted input |
|---|---|---|---|
| B0 | Network → Next.js | [`proxy.ts`](../src/proxy.ts) (every path: pages, `/api`, RSC/prefetch, assets) | `Authorization` and `Host` headers |
| B1 | Browser → Next.js | Page routes under [`src/app/[industry]/`](../src/app/) | `industry` and company `id` path segments |
| B2 | Browser → Next.js | [`GET /api/search`](../src/app/api/search/route.ts) | `industry`, `q` query parameters |
| B3 | Internet → ETL | `get_json` in [`base.py`](../etl/sources/base.py); `get` in the same file for the rest, such as [`opendart.py`](../etl/sources/opendart.py) | JSON bodies; one ZIP containing XML (OpenDART corp codes) |
| B4 | ETL → Postgres/Redis | [`real_loader.py`](../etl/real_loader.py), [`seed_loader.py`](../etl/seed_loader.py), [`warm.py`](../etl/warm.py) | feed-derived payloads |
| B5 | Postgres/Redis → Next.js | [`readDataset`](../src/lib/db.ts) | stored payloads, rendered by React |
| B6 | Browser → third parties | logo images in [`CompanyLogo.tsx`](../src/components/ui/CompanyLogo.tsx) | none in; company domains go out |
| B7 | Contributor → `main` | pull requests, [CI](../.github/workflows/ci.yml) | code and lockfiles |

**LLM traffic:** none. The "AI summary" in [`etl/ai/summary.py`](../etl/ai/summary.py) is a deterministic
template over computed scores; no model is called and no prompt is built from feed text.

## 3. Secure design principles applied (Saltzer and Schroeder)

| Principle | How it is applied |
|---|---|
| **Economy of mechanism** | One storage shape (`industry`, `dataset`, `jsonb payload`) and one read function, [`readDataset`](../src/lib/db.ts). The browser has one dynamic endpoint, [`/api/search`](../src/app/api/search/route.ts), which only filters data already loaded. |
| **Fail-safe defaults** | No credential has a default: compose, the ETL and the web app refuse to run without `POSTGRES_PASSWORD` / `REDIS_PASSWORD` / `DATABASE_URL` / `REDIS_URL` ([`docker-compose.yml`](../docker-compose.yml), [`config.py`](../etl/config.py), [`env.ts`](../src/lib/env.ts)). A malformed access-gate setting denies every request instead of leaving the app open ([`access.ts`](../src/lib/access.ts)). The ETL test harness aborts rather than fall back to the dev database it would truncate ([`conftest.py`](../etl/tests/conftest.py)). Unknown industries return `notFound()` in [`[industry]/layout.tsx`](../src/app/[industry]/layout.tsx) and an empty result in the search route. Missing API keys make a source raise and keep the seeded fixture ([`patentsview.py`](../etl/sources/patentsview.py), [`opendart.py`](../etl/sources/opendart.py)). |
| **Complete mediation** | When the access gate is on, [`proxy.ts`](../src/proxy.ts) checks every request: its matcher is `/:path*` with no header exemptions (the old prefetch exemption would have been a bypass). Every database read goes through the parameterised query in `readDataset`; every ETL write goes through the parameterised upserts in `real_loader.py` / `seed_loader.py`. |
| **Open design** | The code, schema and this document are public; nothing depends on secrecy beyond the optional API keys. |
| **Separation of privilege** | Merges to `main` need both CI jobs green and signed commits (branch rule), in addition to the maintainer's decision. |
| **Least privilege** | CI runs with `permissions: contents: read` ([`ci.yml`](../.github/workflows/ci.yml)); Scorecard is `read-all` and grants only the job-level write scopes it needs to upload results ([`scorecard.yml`](../.github/workflows/scorecard.yml)). Database modules import `server-only` ([`db.ts`](../src/lib/db.ts), [`provider.ts`](../src/lib/provider.ts)), so a client bundle that pulled them in would fail the build. Services bind to `127.0.0.1` ([`docker-compose.yml`](../docker-compose.yml)), and so does the web app unless `HORUS_HOST` says otherwise ([`package.json`](../package.json)). |
| **Least common mechanism** | The ETL and the web app share only the database tables and Redis keys; the web app has no write path. |
| **Psychological acceptability** | All keys are optional; `make ingest` works with none, so there is no reason to paste keys into code. |

## 4. How common weaknesses are countered

| Weakness (OWASP 2021 / CWE) | Counter-measure | Evidence |
|---|---|---|
| Injection: SQL (A03, CWE-89) | All queries use bound parameters (`$1`, `%s`); identifiers are never built from input. The only f-string SQL is the test-database name in the test harness, derived from the local `DATABASE_URL`. | [`db.ts`](../src/lib/db.ts), [`real_loader.py`](../etl/real_loader.py), [`seed_loader.py`](../etl/seed_loader.py), [`entities.py`](../etl/entities.py), [`tests/conftest.py`](../etl/tests/conftest.py) |
| Injection: XSS (A03, CWE-79) | Feed text is rendered as React text children, which are escaped. No `dangerouslySetInnerHTML`, `eval` or `new Function` in `src/`. Link targets in payloads are built by the ETL from fixed bases (relative app routes, `https://www.sec.gov/Archives/...`, the OpenDART viewer URL), and the app re-checks them: `safeHref` renders only single-slash app paths and `https:` URLs without credentials, so a `javascript:`, `data:`, `http:` or protocol-relative link from a bad payload is dropped. | [`sec.py` `_sec_doc_url`](../etl/sources/sec.py), [`opendart.py`](../etl/sources/opendart.py), [`safe-href.ts`](../src/lib/safe-href.ts) + [`safe-href.test.ts`](../src/lib/safe-href.test.ts), `grep -rn dangerouslySetInnerHTML src` returns nothing |
| Injection: OS command (CWE-78) | The one subprocess call uses a fixed argument list and no shell. | [`flows.py`](../etl/flows.py) (`["npm", "run", "dump:fixtures"]`) |
| Unsafe deserialisation (A08, CWE-502) | YAML is read with `yaml.safe_load`; no `pickle`. Payloads are JSON. | [`entities.py`](../etl/entities.py) |
| Broken access control (A01, CWE-284) | The app is read-only over public data, with no per-user permissions. The web app, Postgres and Redis listen on loopback by default. For network use an optional gate (`HORUS_BASIC_AUTH` / `HORUS_ACCESS_TOKEN`) covers every path; a warning is logged when the app is open and bound to, or reached through, a non-loopback address. | [`access.ts`](../src/lib/access.ts) + [`access.test.ts`](../src/lib/access.test.ts), [`proxy.ts`](../src/proxy.ts), [`instrumentation.ts`](../src/instrumentation.ts), [`docker-compose.yml`](../docker-compose.yml) |
| Authentication weaknesses (A07, CWE-208, CWE-1392, CWE-798) | Gate secrets are zero-padded to a fixed 256 bytes and compared with `crypto.timingSafeEqual`, then by length, so neither content nor secret length leaks; secrets over 256 bytes are rejected as a misconfiguration, and the user name and password are both compared before combining. Tokens shorter than 16 characters are rejected as a misconfiguration. No default credential anywhere: Postgres and Redis passwords are required from `.env` and `.env.example` holds `CHANGE_ME`. | [`access.ts`](../src/lib/access.ts), [`docker-compose.yml`](../docker-compose.yml), [`.env.example`](../.env.example) |
| Security misconfiguration (A05) | Postgres 5433 and Redis 6380 are published on `127.0.0.1` only and both need a password; `npm run dev` / `npm start` bind `127.0.0.1`; `make serve` points Prefect at `127.0.0.1:4200`. | [`docker-compose.yml`](../docker-compose.yml), [`package.json`](../package.json), [`Makefile`](../Makefile) |
| Secrets exposure (A02/A07, CWE-798, CWE-200) | Keys come from the environment only; `.env*` is git-ignored except `.env.example`; secret scanning with push protection is on. Server modules are guarded by `server-only`. | [`.gitignore`](../.gitignore), [`config.py`](../etl/config.py), [`db.ts`](../src/lib/db.ts) |
| Vulnerable components (A06, CWE-1104) | `package-lock.json` and the sha256-pinned [`etl/requirements.txt`](../etl/requirements.txt) (installed with `--require-hashes`); `npm audit --audit-level=high` in CI; Dependabot for npm, pip, docker-compose and actions. | [`ci.yml`](../.github/workflows/ci.yml), [`dependabot.yml`](../.github/dependabot.yml) |
| Software/data integrity (A08, CWE-829) | Every action is pinned to a full commit SHA; `main` requires signed commits and the `web` and `etl` checks; CodeQL and Scorecard run. | [`.github/workflows/`](../.github/workflows/) |
| Uncontrolled resource use (CWE-400) | Every request has a timeout (30 s default, 60 s for the DART ZIP; Yahoo goes through `yfinance`, which manages its own); answers over 20 MB, counted after decompression, are refused, and the DART ZIP may not unpack to more than 200 MB; responses are cached so a refetch does not hammer an API; GDELT calls are throttled. | [`base.py`](../etl/sources/base.py), [`gdelt.py`](../etl/sources/gdelt.py) |
| XML external entities (A05, CWE-611) | The one XML document (OpenDART corp codes) is parsed with the standard library, which does not resolve external entities, and the bundled expat limits entity amplification. | [`opendart.py`](../etl/sources/opendart.py) |
| Browser-side hardening: XSS second layer, clickjacking (A05, CWE-79, CWE-1021) | Every page gets a per-request nonce CSP from [`proxy.ts`](../src/proxy.ts): scripts only by nonce + `'strict-dynamic'` (no `'unsafe-inline'`/`'unsafe-eval'` in production), `script-src-attr 'none'`, `object-src 'none'`, `base-uri`/`form-action 'self'`, `frame-ancestors 'none'`, and `upgrade-insecure-requests` on HTTPS requests; images only from self and the two logo services. `style-src` keeps `'unsafe-inline'` because React style props and the 3D map's libraries inject styles without a nonce; CSS cannot run script. API responses get `default-src 'none'`. All responses send HSTS, `nosniff`, `strict-origin-when-cross-origin`, a deny-all `Permissions-Policy`, `Cross-Origin-Opener-Policy: same-origin` and `X-Frame-Options: DENY`; `X-Powered-By` is off. Checked in a headless browser: no violations on the dashboards, and an injected non-nonce script is blocked. | [`csp.ts`](../src/lib/csp.ts) + [`csp.test.ts`](../src/lib/csp.test.ts), [`proxy.ts`](../src/proxy.ts), [`next.config.ts`](../next.config.ts) |
| Improper input validation (CWE-20, CWE-400) | `industry` is checked against the `INDUSTRIES` allow-list in the layout and the search route. `/api/search` answers 400 (before loading any data) for an unknown industry or a `q` longer than 64 characters; the search box has the same `maxLength`. `q` is only used as a lower-cased substring for in-memory filtering, never as a pattern or in a query. Property tests feed arbitrary strings to the parser. | [`search.ts`](../src/lib/search.ts) + [`search.test.ts`](../src/lib/search.test.ts), [`route.ts`](../src/app/api/search/route.ts) + [`route.test.ts`](../src/app/api/search/route.test.ts) |

## 5. Assurance activities

- **CI on every pull request:** `npm audit`, ESLint, the node:test + fast-check property tests, the production
  build, and the ETL pytest suite against real Postgres 17 and Redis 7 services ([`ci.yml`](../.github/workflows/ci.yml)).
- **Coverage:** CI prints statement coverage for both suites (c8 for `src/`, pytest-cov for `etl/`, see
  [`etl/.coveragerc`](../etl/.coveragerc)). Measured in CI on 2026-12-10: ETL 48%; web 27% of all of `src/`
  (was 1.06%), 96% of `src/lib/` (was 4.31%). The `src/lib` figure includes the fixture data files, which are
  covered just by being loaded; over the logic modules alone (excluding `data*.ts`, `types.ts`,
  `company-domains.ts`, `world-land-path.ts`) it is 95%. React components are not unit-tested. No threshold yet.
- **Static analysis:** CodeQL with the extended query suite; OpenSSF Scorecard ([`scorecard.yml`](../.github/workflows/scorecard.yml)).
- **Secret and dependency scanning:** GitHub secret scanning with push protection; Dependabot alerts.

## 6. Known gaps and residual risks

1. **Shared-secret access only, no rate limiting.** The optional gate is one shared credential, not user
   accounts: no per-user audit, no lockout, no logout (browsers cache Basic credentials until closed), and
   Basic is only safe over HTTPS. It is off by default; then anyone who can reach port 4444 sees everything, which
   is why the app binds `127.0.0.1` by default. With the gate off, a local app is still reachable through DNS
   rebinding (the `Host` check only logs a warning). Nothing limits the request rate of `/api/search` (each call
   loads six datasets); a public deployment needs a rate-limiting proxy.
2. **Feed payloads are not schema-validated.** The ETL writes what normalisers produce, and the app casts
   payloads to TypeScript types without runtime checks (`JSON.parse(cached) as T` in
   [`db.ts`](../src/lib/db.ts)). A malformed feed can break a page (R4 is met by try/except in the ETL, not by
   validation). Link fields are now checked at render time ([`safe-href.ts`](../src/lib/safe-href.ts)), but the
   rest of each payload is still trusted as typed.
3. **Local credentials.** Postgres and Redis passwords are now required (no defaults), but they sit in plain
   text in `.env`, in the containers' environment (`docker inspect`) and, for Redis, in the server's command line
   inside the container. Existing volumes keep whatever password they were created with until it is rotated
   (README, "Upgrading"). The Postgres superuser is also the application user.
4. **Yahoo downloads have no size cap of ours.** Every other HTTP response is limited to 20 MB and the unpacked DART
   ZIP to 200 MB (section 4), but Yahoo data goes through `yfinance`, which reads its own responses.
5. **Trusted on-disk cache.** `get_json` serves `etl/cache/*.json` without integrity checks; anyone who can
   write that folder controls the next ingest. Same trust level as the source code, so accepted.
6. **Third-party logo requests.** Browsers fetch logos from `cdn.simpleicons.org` and Google's favicon service,
   which tells those services which companies a viewer is looking at.
7. **Process gaps.** Pull requests are project policy but not required by the branch rule, which also does not
   apply to admins. There is one maintainer (bus factor 1, see [GOVERNANCE.md](../GOVERNANCE.md)), so changes
   are not reviewed by a second person.
8. **React components are untested.** `src/lib`, the proxy and the search route have unit tests (with in-memory
   Redis/Postgres fakes), but the ~60 components under `src/components/` are exercised only by the build, so total
   web coverage is 27%. There is no browser or end-to-end test in CI.
9. **If an LLM is wired into `etl/ai/summary.py` later**, news headlines would flow into prompts. That would
   add prompt-injection and data-egress risks and must update this document.
10. **CSP residuals.** `style-src` allows `'unsafe-inline'` (React style props; 3d-force-graph and
    three-render-objects inject `<style>` tags without a nonce), so injected markup could still restyle a page,
    though not run script. HSTS only takes effect over HTTPS (browsers ignore it on plain http), and
    `upgrade-insecure-requests` is sent only when the request arrived over HTTPS (directly or with
    `X-Forwarded-Proto: https`), because on plain http from a non-localhost host it would break the page.
    `'strict-dynamic'` trusts scripts that nonce'd scripts create, so a DOM-based XSS inside the app's own
    JavaScript is not stopped by the CSP.
