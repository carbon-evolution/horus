# Contributing to HORUS

Thanks for helping. Bug reports, new data sources, fixes and documentation are all welcome.

Everyone taking part is expected to follow the [code of conduct](CODE_OF_CONDUCT.md). How decisions are made and
who holds which role is described in [GOVERNANCE.md](GOVERNANCE.md).

## Reporting bugs and requesting features

Open a [GitHub issue](https://github.com/carbon-evolution/horus/issues) with what you expected, what happened,
and how to reproduce it (page or route, data source, commit). Feature requests are issues too: describe the
problem first, then the idea.

**Security issues are different:** do not open a public issue. Report them privately as described in
[SECURITY.md](SECURITY.md).

## Getting set up

Follow the [Quick Start](README.md#-quick-start) in the README: Node.js 22, Docker (Postgres 17 + Redis, bound to
`127.0.0.1`) and Python ≥ 3.12 for the ETL in `etl/`. Copy `.env.example` to `.env.local`; every key in it is
optional, and none of them may ever be committed.

## Ground rules

- **Never commit secrets.** `.env*` files are git-ignored; read keys from the environment.
- **Free and open sources only.** A new ETL source must use a public, free data source, respect its terms of use
  and rate limits, and degrade gracefully (log and skip) when a key is missing or the source is down.
- **One source, one module.** ETL sources live in `etl/sources/` and follow the pattern in `etl/sources/base.py`.
- **Keep dependencies pinned.** npm uses `package-lock.json`; the ETL uses the hash-pinned
  `etl/requirements.txt`. Dependabot proposes updates weekly.

## Tests

Every change in behaviour comes with tests:

- ETL code gets a pytest test in `etl/tests/` (see `test_sources.py` and `test_seed_loader.py` for examples);
  a bug fix adds a test that fails without the fix.
- Frontend logic in `src/lib/` gets a unit test next to the code. `npm test` runs with
  `--conditions=react-server`, so modules that import `server-only` load in tests; see
  `src/lib/provider.test.ts` for in-memory Redis/Postgres fakes (no services needed).

Before opening a pull request, run what CI runs:

```bash
npm ci
npm audit --audit-level=high
npm run lint
npm run test:coverage                      # node:test + fast-check, prints statement coverage (c8)
npm run build
npm run dump:fixtures                      # seed fixtures for the ETL tests
cd etl && python -m pytest -q --cov --cov-report=term tests   # needs the compose Postgres + Redis
```

## Pull requests

- Branch from `main`, keep the PR focused, and say which issue it fixes (`Fixes #N`).
- Include tests for new behaviour (see [Tests](#tests)) and update the README when you add a source or a page.
- Commits to `main` must be signed, and CI (`web` and `etl`) must pass before a PR is merged.
- By contributing you agree that your work is released under the project's [MIT License](LICENSE).
