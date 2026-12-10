# Security policy

## Responsible use

HORUS reads free, public data sources (SEC filings, UN trade data, threat-intelligence feeds, patent data,
geopolitical indicators and market data). It does not scan, probe or log in to anyone's systems. Respect each
source's terms of use and rate limits, and keep any API keys (such as `PATENTSVIEW_API_KEY`) in `.env`, which git
ignores.

The dashboard has **no user accounts**. `npm run dev` / `npm start` listen on `127.0.0.1` only. Before exposing it on
a network, turn on the built-in access gate (`HORUS_BASIC_AUTH=user:password` for a browser login prompt, or
`HORUS_ACCESS_TOKEN` for `Authorization: Bearer`; see the README, "Access control") or put it behind a VPN or an
access proxy, and serve it over HTTPS there: Basic credentials are only base64-encoded on the wire. The server logs
a warning when it is open and bound to, or reached through, a non-loopback address. Pages send a nonce-based
Content-Security-Policy and HSTS (see [docs/ASSURANCE.md](docs/ASSURANCE.md)); have the proxy set
`X-Forwarded-Proto: https` so the policy also adds `upgrade-insecure-requests`.

## Reporting a vulnerability

Please **do not** report security issues in public issues, discussions or pull requests.

Report them privately through GitHub: **[Report a vulnerability](https://github.com/carbon-evolution/horus/security/advisories/new)**
(Security → Advisories → *Report a vulnerability*). Include:

- a description of the issue and its impact,
- steps to reproduce (page or API route, request, configuration),
- the commit you tested.

What to expect:

- acknowledgement within **3 business days**,
- an initial assessment within **7 days**,
- a fix or mitigation plan, coordinated disclosure, and credit in the advisory if you want it.

Supported versions: `main`.

## Assurance case

[docs/ASSURANCE.md](docs/ASSURANCE.md) holds the threat model, the design principles applied, how common
weaknesses are countered (with links to the code), and the known gaps.

## Hardening in place

- Postgres and Redis from `docker-compose.yml` are published on `127.0.0.1` only (ports 5433 and 6380), and
  both require a password from `.env`; there is no default credential, and compose refuses to start without one.
- The web app listens on `127.0.0.1` by default and has an optional access gate (constant-time compare) on every
  request, including `/api` and prefetches; a malformed gate setting denies everything.
- The ETL and web app stop with a message naming the missing variable if `DATABASE_URL` or `REDIS_URL` is unset.
- Secrets live only in `.env`; `.env.example` holds `CHANGE_ME` placeholders, not working values.
- CI runs `npm audit --audit-level=high`, lint, the production build and the ETL tests on every push and pull
  request; GitHub Actions are pinned to commit SHAs with a read-only token.
- CodeQL (extended queries), Dependabot, secret scanning with push protection and OpenSSF Scorecard run on the
  repository.
