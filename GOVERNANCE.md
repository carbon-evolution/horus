# Governance

HORUS is a small project with **one maintainer**. This page says plainly how it is run today, who can do
what, and what happens if the maintainer is unavailable.

## Maintainer

| Name | GitHub | Role |
|---|---|---|
| Arthur Lin | [`carbon-evolution`](https://github.com/carbon-evolution) | Maintainer (sole) |

## How decisions are made

- **Issues first.** Bugs, features, new data sources and design changes start as a
  [GitHub issue](https://github.com/carbon-evolution/horus/issues) that states the problem and what "done"
  means. Security problems go through the private channel in [SECURITY.md](SECURITY.md) instead.
- **Pull requests into `main` only.** Nobody pushes to `main` directly; every change, the maintainer's
  included, lands through a pull request that says which issue it fixes. (This is project policy; the branch
  rule does not yet require a pull request, and it does not apply to admins.)
- **CI must pass.** The branch rule on `main` requires the `web` job (audit, lint, tests with coverage, build)
  and the `etl` job (pytest against Postgres + Redis, with coverage). CodeQL and OpenSSF Scorecard also run.
- **Signed commits.** The branch rule requires signed commits on `main`, with linear history and no force
  pushes or deletion.
- **Final say.** The maintainer decides whether a change fits the project (see the free-and-open-sources rule in
  [CONTRIBUTING.md](CONTRIBUTING.md)) and explains a "no" in the issue or pull request. Larger direction is
  tracked in [docs/ROADMAP.md](docs/ROADMAP.md).

## Roles and responsibilities

**Maintainer**

- Triage issues and review pull requests.
- Merge changes, keep dependencies current (Dependabot pull requests are reviewed before merging) and keep CI
  green.
- Handle vulnerability reports within the times in [SECURITY.md](SECURITY.md), and conduct reports under the
  [code of conduct](CODE_OF_CONDUCT.md).
- Hold the repository's admin rights and its settings (branch rules, secrets, security features).

**Contributor** (anyone who opens an issue, a pull request or a review)

- Follow [CONTRIBUTING.md](CONTRIBUTING.md) and the [code of conduct](CODE_OF_CONDUCT.md).
- Include tests for changed behaviour and keep pull requests focused.
- Never commit secrets; report security issues privately.

## Becoming a maintainer

A contributor can be invited as a maintainer after a sustained record of good work, as a guide: several merged,
non-trivial pull requests and helpful reviews over a few months, and familiarity with both the web app and the
ETL. The current maintainer makes the invitation in a public issue; the new maintainer gets write access first,
and admin access once they have handled a security report with the maintainer. A maintainer who is inactive for a year
may be moved back to contributor.

## Access continuity

- **Single point of control.** The repository lives under the personal GitHub account `carbon-evolution`. That
  account holds every admin right and any repository secrets. Keeping that account behind two-factor
  authentication is the maintainer's responsibility; on a personal account the project cannot enforce it.
- **Bus factor: 1.** Today, if the maintainer were unavailable, nobody else could merge pull requests, change
  settings, rotate secrets or answer security reports. The code itself stays available: it is public and MIT
  licensed, so anyone can fork it and carry on.
- **What would change this:** a second maintainer with admin rights (see above), or moving the repository to a
  GitHub organisation with at least two owners, plus documented recovery codes kept by someone other than
  the maintainer. Either step would raise the bus factor to 2; neither has happened yet.

## Changing this document

Changes to governance follow the same process: an issue, then a pull request.
