<p align="center">
  <img src="public/horus-brand.png" alt="HORUS logo: a gold geometric falcon with outstretched wings above the word HORUS" width="460">
</p>

# HORUS — Supply-Chain Risk Intelligence

A **supply-chain risk intelligence platform** that fuses 20+ free and open data sources — SEC filings, UN trade flows, threat intelligence, patent data, geopolitical risk, and financial markets — into a single risk-scored dashboard for the semiconductor, AI, and battery industries.

![TypeScript](https://img.shields.io/badge/TypeScript-5-3178C6.svg)
![Next.js](https://img.shields.io/badge/Next.js-16-000000.svg)
![React](https://img.shields.io/badge/React-19-61DAFB.svg)
![Postgres](https://img.shields.io/badge/Postgres-17-336791.svg)
![Redis](https://img.shields.io/badge/Redis-8-DC382D.svg)
![License](https://img.shields.io/badge/license-MIT-green.svg)
[![CI](https://github.com/carbon-evolution/horus/actions/workflows/ci.yml/badge.svg)](https://github.com/carbon-evolution/horus/actions/workflows/ci.yml)
[![CodeQL](https://github.com/carbon-evolution/horus/actions/workflows/github-code-scanning/codeql/badge.svg)](https://github.com/carbon-evolution/horus/security/code-scanning)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/carbon-evolution/horus/badge)](https://scorecard.dev/viewer/?uri=github.com/carbon-evolution/horus)
[![OpenSSF Best Practices](https://www.bestpractices.dev/projects/17874/badge)](https://www.bestpractices.dev/projects/17874)

---

## 📖 Overview

HORUS transforms supply-chain risk analysis from static spreadsheets into an **interactive intelligence command center**. It ingests data from 20+ free/public APIs — SEC EDGAR, UN Comtrade, Yahoo Finance, GDELT, NIST NVD, Wikidata, and more — into a unified Postgres store, serves it through a Redis cache layer, and renders it on a multi-industry Next.js dashboard.

Built on **Next.js 16 (App Router)**, **React 19**, **Postgres 17**, and **Redis**, Horus covers three industries (semiconductor, AI, battery) with 20 tracked companies each, 1,000+ facilities, real-time news enrichment, and derived risk scores.

### What makes Horus different?

- **🔓 Keyless by default** — Most sources need no key; keyed ones (WTO, DART, PatentsView, GDELT Cloud) are free and the page says "no data" when a key is absent
- **🧾 No invented numbers** — Every value carries its source and date; a missing value shows "—", and hand-entered values are labelled *curated*
- **🏭 Multi-industry focus** — Semiconductor, AI, and Battery industries with per-industry data models, KPIs, and risk profiles
- **🧩 ETL-first architecture** — 35+ isolated Python source modules, each independently executable, feeding a single read-model table
- **⚡ Redis read-through** — All frontend data goes through a Redis cache layer with 24h TTL — sub-millisecond reads, zero DB pressure
- **🛡️ Fail-soft pipeline** — Every ETL source has independent error handling; a failing fetcher leaves the last-known-good data in place
- **🔍 Cross-panel focus** — Click any company to filter every dashboard panel simultaneously
- **🏗️ Seed-first design** — Curated fixture data loads before real fetchers run; UI is never blank

---

## 📸 Screenshots

### Command Dashboard

| Risk & Market Overview | Raw-Material Flow (Sankey) |
|---|---|
| ![Semiconductor dashboard: KPI tiles, 8-axis composite risk radar, Top-10 market snapshot, news feed, and global facility map](docs/screenshots/dashboard-overview.png) | ![Sankey of semiconductor raw-material flows from origin countries to Taiwan and China, with a photoresist dependency panel](docs/screenshots/supply-chain-map.png) |

*Left — the semiconductor dashboard: seven KPI tiles (companies, suppliers, facilities, materials, countries, policy updates, market-moving news), an 8-axis **composite risk radar** (Medium · 61/100), a **Top-10 market snapshot** (market cap, price, 24h/YTD %), a **market-impact news feed**, and the **global manufacturing footprint** map at the bottom. Right — the dashboard's **"Raw Materials Movement" Sankey**: origin countries → materials (photoresist, gallium, rare earths, neon gas…) → destinations, with a per-material dependency call-out (e.g. Japan controls 89% of tracked photoresist).*

### Multi-Industry Modelling

| AI Industry — Supply Flows | Battery Industry — Material Trade |
|---|---|
| ![AI-industry dashboard Sankey of HBM memory, CoWoS packaging, GPUs, ABF substrate and grid power, plus deals and R&D tables](docs/screenshots/company-profile.png) | ![Battery-industry material Sankey of lithium, cobalt, nickel, graphite and manganese to consuming countries](docs/screenshots/raw-materials.png) |

*The same models re-instantiated per industry. **AI** (left): HBM memory, CoWoS packaging, GPUs, ABF substrate, grid power — with recent deals, top suppliers by spend, and R&D/patent tables. **Battery** (right): lithium, cobalt, nickel, graphite, manganese flows with sourcing-concentration warnings (e.g. Indonesia controls 88% of tracked nickel).*

### Supply-Chain Analysis

| Raw-Materials Supply-Risk Matrix | 3D Dependency Graph |
|---|---|
| ![Raw Materials page: supply-risk matrix of sourcing concentration vs producer-country instability, compare table, and polysilicon detail with 2024 traded value and WTO export notices](docs/screenshots/materials-risk-matrix.png) | ![Interactive 3D force graph of semiconductor supplier-to-buyer dependencies: curated links coloured by risk, grey links stated in SEC filings between tracked companies](docs/screenshots/data-analytics-market.png) |

| Sourcing Flow — band thickness = 2024 traded value |
|---|
| ![Trade & Shipments page: producer country to material Sankey, band thickness proportional to 2024 import value in $M, dashed lines where no trade data exists](docs/screenshots/trade-sourcing-flow.png) |

| Supplier-Risk Matrix | Research & Patents (AI) |
|---|---|
| ![Suppliers & Vendors page: labelled supplier-risk matrix, compare table with "no tracked alternate" badges, and a supplier profile with political and disaster sub-scores](docs/screenshots/suppliers-risk-matrix.png) | ![Research & Patents page for the AI industry: R&D spend for every company from filings, stated patent holdings, and top R&D intensity](docs/screenshots/research-patents.png) |

*The **Raw Materials** page (top-left) plots each material on a supply-risk matrix — sourcing concentration × political instability of the producing countries (World Bank WGI, share-weighted), coloured by the computed supply-risk band — beside a sortable compare table and a detail panel with 2024 traded value per producer and WTO-notified export measures. The **Supply Chain Map** (top-right) is an interactive **3D dependency force-graph**: curated supplier→buyer links coloured by risk, plus SEC-filing links between tracked companies (grey). Filing mentions that only name a tracked conglomerate as a customer (a licensor, landlord or software vendor; any business line) are behind a toggle. Click a node to focus it. **Trade & Shipments** renders the producer country → material flow, each band sized by its 2024 import value (UN Comtrade); dashed lines mark producers with no trade record. **Suppliers & Vendors** labels every supplier on its risk matrix and marks inputs with no alternate in the curated list. **Research & Patents** plots R&D for every company from its filings and lists stated patent holdings, noting that bases differ.*

### Risk & Compliance

| Comparative Risk Radar | Geopolitical — Political Instability |
|---|---|
| ![Risk Radar page: 8-axis comparative risk profile for TSMC vs the sector benchmark, plus a per-company risk register](docs/screenshots/monitoring-alerts.png) | ![Geopolitical Risk map: producing countries scored by political-instability tension with cascade arcs to dependent materials](docs/screenshots/company-financials.png) |

| Maritime Chokepoints | Financial-Risk Ranking |
|---|---|
| ![Maritime chokepoints map with animated sea lanes through Hormuz, Malacca and the Taiwan Strait and exposure bars](docs/screenshots/sidebar-companies.png) | ![Financials page ranking companies by financial-risk score with a key-ratios table](docs/screenshots/risk-radar.png) |

*The **Risk Radar** (top-left) overlays any company's 8-axis profile on the sector benchmark, with a per-company **risk register** below. **Geopolitical Risk** offers two lenses: **political instability** (top-right) — producing countries scored by tension with cascade arcs to the materials and companies exposed — and **maritime chokepoints** (bottom-left) — animated sea lanes through Hormuz, Malacca, the Taiwan Strait and more, with per-chokepoint trade-exposure bars. The **Financials** page (bottom-right) ranks every tracked company by financial-risk score alongside a revenue/margin/R&D/capex key-ratios table.*

### Data & Analytics

| Market Intelligence |
|---|
| ![Market Intelligence page: sector snapshot with quote time, top movers where gainers list only names that rose, market-cap leaders, and days of inventory](docs/screenshots/market-intel.png) |

*Live Yahoo Finance quotes with their timestamp. Gainers and losers list only names that actually rose or fell, so an empty side says "No tracked name up". Panels with no free, citable source (lead times, utilisation) say so instead of showing numbers.*

---

## ✨ Features

### 🏢 Multi-Industry Dashboard

Three independently-modeled industries under `/semiconductor`, `/ai`, and `/battery`:
- **20 tracked companies each** — curated entity lists with CIK/QID identifiers
- **8-axis risk radar** — geopolitical, supplier concentration, financial, operational, regulatory, ESG, raw material, logistics
- **Industry-specific KPIs** and GDELT-derived alerting
- **Financial snapshots** — revenue, profit, R&D, and capex for all tracked companies

### 🗺️ Interactive Risk Map

Custom **inline-SVG world maps** (simplified Natural Earth landmasses on an equirectangular projection — no map-tile dependency) with:
- **1,000+ facilities** — fab/R&D/HQ/supplier locations with status and type markers
- **Supply-chain visualization** — an interactive 3D dependency graph (`react-force-graph-3d` / three.js) and custom SVG **Sankey** flow diagrams
- **Geospatial risk** — country-level tension scores and animated maritime chokepoints

### 📡 ETL Data Pipeline (20+ Sources)

| Source | Data Provided | Auth |
|--------|--------------|------|
| **Yahoo Finance** | Quotes, market caps, TTM financials (fallback when no filing) | ❌ |
| **SEC EDGAR** | 8-K/10-K/10-Q events, XBRL financials, deals, company-stated patent counts, full-text check of buyer–supplier links | ❌ |
| **Korea DART** | Korean filings and quarterly statements | free key |
| **Eastmoney** | China A-share / HK announcements → deals, company news | ❌ |
| **UN Comtrade** | Trade lanes; 2024 import value per producer (mirror data from 8 importers) | ❌ |
| **World Bank WITS (TRAINS)** | Applied MFN tariffs on trade routes | ❌ |
| **US Census Bureau** | Monthly US goods trade with each key country | ❌ |
| **WTO Quantitative Restrictions** | Export restrictions notified by each material's top producers | free key |
| **WTO ePing** | TBT product-regulation notices matching tracked HS codes | free key |
| **GDELT DOC / GDELT Cloud** | News per company; supplier/customer links stated in filings | ❌ / key |
| **NIST NVD + CISA KEV** | High-severity and exploited CVEs per vendor | ❌ |
| **US Federal Register** | Export-control / Entity-List / CHIPS rules | ❌ |
| **World Bank WGI** | Political stability per country | ❌ |
| **INFORM Risk Index** | Natural-hazard exposure per country | ❌ |
| **Wikidata** | Company metadata (CEO, HQ, founded) | ❌ |
| **USPTO PatentsView** | Patent grants per assignee | free key |

Derived modules (risk register, composite scores, KPIs, supplier / material / facility intelligence, research) run on top of the fetched data. Facility locations, buyer–supplier links, chokepoints, material prices and producer shares not covered by Comtrade are **curated** and labelled as such in the UI; each curated buyer–supplier link shows whether an SEC filing names it.

### 🧠 Derived Intelligence Layers

- **Company risk register** — severity, probability, financial impact, recommended actions
- **Composite scoring** — a weighted 0–100 blend of six real subscores (geopolitical, supplier dependency, cyber, financial, ESG, customer dependency) → A–F band + trend. Supplier *and* customer dependency are computed from the supplier graph; each subscore records the inputs it used
- **Live market snapshot** — sector market cap, 24h breadth, YTD average, cap concentration and top movers (gainers only names that rose, losers only names that fell), with the quote time (Market Intelligence)
- **Material supply risk** — mean of sourcing concentration and producer instability (World Bank WGI, weighted by producer share), one band higher under a documented export control; the method is shown under the matrix
- **Research** — R&D spend and intensity from the same filed financials as the Financials page; "—" when a company reports no R&D line
- **Executive summaries** — per-company briefs deterministically composed from the structured scores/risks (single `generate()` seam, ready to swap for an LLM call)
- **Derived KPIs** — real counts patched into seeded KPI cards
- **Compare radar** — per-axis risk profile for every tracked company

### 🔍 Supply Chain Analysis

- **Supplier network** — tier-1/2 edges with risk; "no tracked alternate" marks an input with one supplier in the curated list (not proof of sole sourcing)
- **Raw materials** — 18 tracked materials with concentration, producer instability, computed supply risk, WTO export restrictions and 2024 traded value per producer (with notes where an HS code is broader than the material)
- **Trade lanes** — origin/destination tracking with tariff and risk assessment
- **Facility intelligence** — per-site operational risk with logistics and disaster exposure
- **Sourcing flow (Sankey)** — producer country → material; band thickness = 2024 import value ($M, UN Comtrade). Producers or materials without trade data are drawn dashed
- **US trade & regulations** — monthly US goods trade per country (Census) and WTO ePing product-regulation notices

### 🎛️ Interactive Controls

- **Multi-industry selector** — switch industries preserving sub-path
- **Global search** — across companies, materials, trade lanes, chokepoints
- **Cross-panel focus** — click any company to filter all panels simultaneously
- **Watchlist** — pin companies (persisted to localStorage)
- **Data source health** — live per-source status in sidebar

---

## 🗄️ Architecture

### Network diagram

![Horus architecture: the browser reaches the Next.js app on port 4444, which reads Redis first and Postgres on a miss; the ETL pipeline fetches public sources, writes to Postgres and warms Redis, run daily by Prefect; an incident snapshot from THOTH is optional](docs/img/architecture.svg)

The Next.js app (port 4444) reads each dataset from Redis and falls back to Postgres. The Python ETL pipeline loads the
curated seed data first, then fetches the outside sources, writes to Postgres and warms Redis. Prefect runs it daily at
07:00 while `make prefect-server` and `make serve` are both running. Only Postgres and Redis run in Docker. Dashed lines
are the optional, manual import of cyber incidents from [THOTH](https://github.com/carbon-evolution/THOTH).

### Data Flow

![Horus data flow: curated seeds and then public sources are written to Postgres as JSONB, copied to Redis, and read by readDataset, which tries Redis first and Postgres on a miss, before the Next.js page shows them](docs/img/data-flow.svg)

In code: `etl/sources/*.py` → `real_loader.upsert_datasets()` → the `industry_dataset` table → `warm.py` → Redis →
`readDataset<T>` in `db.ts`, called by `provider.ts` → server components → client components. If one source fails, only
its datasets are skipped. After a miss, the app puts the dataset back into Redis.

### Backend (ETL)

```
etl/
├── config.py              # DB connections, env vars
├── migrate.py             # Idempotent SQL migrations
├── entities.py            # Seed YAML → company table sync
├── seed_loader.py         # Fixture JSON loader
├── real_loader.py         # upsert_datasets() — single write gate
├── warm.py                # Postgres → Redis cache copy
├── flows.py               # Prefect orchestration
├── run_source.py          # Single-source CLI runner
├── ai/summary.py          # deterministic exec summaries (LLM-swappable seam)
├── migrations/001_init.sql
├── seeds/                 # semiconductor.yaml, ai.yaml, battery.yaml
├── sources/               # 20+ data source modules
│   ├── yahoo.py · yahoo_facts.py  # Market data + financials
│   ├── sec.py · sec_facts.py      # EDGAR filings
│   ├── comtrade.py        # UN trade flows
│   ├── gdelt.py           # Global news
│   ├── nvd.py · cyber.py  # CVE + threat intel
│   ├── wikidata.py        # Company metadata
│   ├── opendart.py        # Korean disclosures
│   ├── fedreg.py          # Federal Register
│   ├── risks.py · scores.py · summary.py  # Derived layers
│   ├── derive.py          # derived datasets: KPIs, compare radar, market snapshot, material flows
│   ├── supplier_intel.py · materials_intel.py · facility_intel.py
│   └── ...                # holdings, news_enrich, etc.
└── cache/                 # API response cache (gitignored)
```

### Frontend (Next.js 16)

```
src/
├── app/
│   ├── layout.tsx              # Root layout
│   ├── [industry]/             # Dynamic industry routes
│   │   ├── layout.tsx          # Industry validation + AppShell
│   │   ├── page.tsx            # Dashboard
│   │   ├── companies/{id,financials,news,deals,patents,explorer}
│   │   ├── supply-chain/{suppliers,materials,facilities,map,trade}
│   │   ├── risk/{radar,policies,esg,geopolitical}
│   │   ├── analytics/{market,reports,sources}
│   │   └── monitoring/{alerts,watchlist}
│   └── api/search/route.ts     # Global search
├── components/
│   ├── layout/   (AppShell, Sidebar, TopBar)
│   ├── dashboard/(KpiRow, MarketSnapshot, RiskRadar, NewsFeed, …)
│   ├── companies/(CompanyProfile,CompanyExplorer,Financials, …)
│   ├── supply/   (SupplyChainMap, FacilitiesView, TradeView, …)
│   ├── risk/     (GeoRiskView, EsgView, RiskRadarCompare, …)
│   ├── analytics/(MarketIntelView, SourcesView, ReportsView)
│   ├── monitoring/(AlertsView, WatchlistView)
│   └── ui/       (Panel, DataTable, RiskBadge, StatTile)
└── lib/
    ├── db.ts             # Redis read-through (readDataset<T>)
    ├── provider.ts       # 39 typed data accessors
    ├── data*.ts          # data.ts, data-supply.ts, data-risk.ts, data-analytics.ts (domain accessors)
    ├── types.ts          # All TypeScript types
    ├── store.ts          # Zustand (focusCompany, watchlist)
    ├── focus.ts          # Cross-panel focus helper
    ├── nav.ts            # Sidebar navigation tree
    └── industry-context.tsx  # React Context
```

### Database Schema

```sql
-- Entity resolution
create table company (
  id text primary key, industry text not null,
  name text not null, ticker text,
  cik text, wikidata_qid text
);

-- Single read-model table
create table industry_dataset (
  industry text not null, dataset text not null,
  payload jsonb not null,
  updated_at timestamptz not null default now(),
  primary key (industry, dataset)
);
```

---

## 🚀 Quick Start

### Prerequisites

**Node.js ≥ 20 · Docker · Python ≥ 3.12**

```bash
# 1. Clone
git clone https://github.com/carbon-evolution/horus.git
cd horus

# 2. Install frontend deps
npm install

# 3. Configure: copy, then replace every CHANGE_ME (no credential has a default)
cp .env.example .env
openssl rand -hex 24         # run twice: one value for POSTGRES_PASSWORD, one for REDIS_PASSWORD
#   put them in .env, and the same values in DATABASE_URL and REDIS_URL

# 4. Start Postgres + Redis (refuses to start until both passwords are set)
docker compose up -d

# 5. Set up ETL
cd etl && python3 -m venv .venv && source .venv/bin/activate
pip install --require-hashes -r requirements.txt   # hash-pinned lock (see etl/README.md)

# 6. Ingest seed data
make ingest

# 7. Launch dashboard (listens on 127.0.0.1 only)
cd .. && npm run dev
# → http://localhost:4444 → /semiconductor
```

### Upgrading an existing install (credentials, issue #61)

`docker-compose.yml` no longer has a default Postgres password (it used to be `scr`) and Redis now requires one.
Compose refuses to start until `POSTGRES_PASSWORD` and `REDIS_PASSWORD` are set in `.env`. Postgres reads
`POSTGRES_PASSWORD` **only when it creates an empty volume**, so on an existing volume the database keeps its
current password whatever `.env` says; the steps below keep the two in step. Your data stays in the volume.

```bash
# 0. Optional backup
docker exec scr_postgres pg_dump -U scr -d scr_radar -Fc -f /tmp/scr_radar.dump
docker cp scr_postgres:/tmp/scr_radar.dump ./scr_radar.dump

# 1. New passwords (hex, so no URL-encoding is needed)
openssl rand -hex 24
openssl rand -hex 24

# 2. Set the new database password inside the running container (prompts twice; then \q)
docker exec -it scr_postgres psql -U scr -d scr_radar
#    scr_radar=# \password scr

# 3. Edit .env (and .env.local, if it sets DATABASE_URL or REDIS_URL; Next.js prefers it):
#    POSTGRES_PASSWORD=<first value>
#    DATABASE_URL=postgresql://scr:<first value>@127.0.0.1:5433/scr_radar
#    REDIS_PASSWORD=<second value>
#    REDIS_URL=redis://:<second value>@127.0.0.1:6380

# 4. Recreate the containers with the new config (the volume is kept), then refill the Redis cache
docker compose up -d
docker compose ps
cd etl && ./.venv/bin/python warm.py && cd ..

# 5. Restart the web app and any `make serve` / `make prefect-server` so they read the new .env
npm run dev
```

To keep the current database password instead of rotating it, skip step 2 and set `POSTGRES_PASSWORD` to the
password already in your `DATABASE_URL`. If that password is `scr`, rotate it: it is the old public default.

### Access control (optional)

HORUS has no user accounts. By default `npm run dev` / `npm start` listen on `127.0.0.1`, so only this machine can
reach the dashboard. To open it to a network, put it behind HTTPS and set an access gate (checked by
[`src/proxy.ts`](src/proxy.ts) on every page, `/api` route and asset):

```bash
HORUS_BASIC_AUTH='analyst:<long random password>' HORUS_HOST=0.0.0.0 npm start   # browser login prompt
HORUS_ACCESS_TOKEN='<32+ random chars>' HORUS_HOST=0.0.0.0 npm start              # Authorization: Bearer
```

`HORUS_BASIC_AUTH` and `HORUS_ACCESS_TOKEN` can also live in `.env`; `HORUS_HOST` must be set in the shell
because npm expands it before Next.js reads `.env`. A malformed value denies every request rather than
leaving the app open. Without a gate, the server logs a warning when it listens on, or is reached through, a
non-loopback address. See [SECURITY.md](SECURITY.md).

### Per-Source Refresh

```bash
make ingest.yahoo      # Yahoo Finance
make ingest.comtrade   # UN trade flows
make ingest.gdelt      # GDELT news
make ingest.nvd        # CVE feed
make ingest.derive     # Recompute KPIs/radar/sankey

# or any module directly
cd etl && .venv/bin/python run_source.py <source> <industry>   # e.g. wto_qr battery
```

---

## 💻 Configuration

| Variable | Default | Unlocks |
|----------|---------|---------|
| `POSTGRES_PASSWORD` | **required**, none | Password docker compose gives a new Postgres volume |
| `REDIS_PASSWORD` | **required**, none | Redis `requirepass` |
| `DATABASE_URL` | **required**, none | Postgres connection, e.g. `postgresql://scr:<password>@127.0.0.1:5433/scr_radar` |
| `REDIS_URL` | **required**, none | Redis cache, e.g. `redis://:<password>@127.0.0.1:6380` |
| `POSTGRES_USER` / `POSTGRES_DB` | `scr` / `scr_radar` | Names compose uses for a new volume |
| `CACHE_TTL` | `86400` | Cache TTL (seconds) |
| `HORUS_BASIC_AUTH` | — (open) | Optional access gate, `user:password` (browser prompt) |
| `HORUS_ACCESS_TOKEN` | — (open) | Optional access gate, bearer token (16+ chars) |
| `HORUS_HOST` | `127.0.0.1` | Address `npm run dev` / `npm start` listen on (shell only) |
| `PATENTSVIEW_API_KEY` | — | US patent filings (free) |
| `DART_API_KEY` | — | Korea DART filings (free) |
| `WTO_API_KEY` | — | WTO Quantitative Restrictions + ePing (free, apiportal.wto.org) |
| `GDELT_CLOUD_API_KEY` | — | Supplier/customer links stated in filings |

---

## 🔬 ETL Pipeline

```
fixtures → migrate → seed_loader → entity sync → sources → derive → warm
```

Each source runs independently via `run(industry) → dict`. The pipeline is sequential by design — dependency order is explicit (wikidata reads companies from yahoo, risks reads cyber/policies). Seeds load first; real data overwrites on conflict. A failing source never blocks the rest.

---

## 🎨 Visual Design

- **Dark analytical theme** — Low-luminance background with accent-colored KPI cards
- **CSS variable system** — Consistent theming through custom properties
- **Icon-driven UI** — 40+ Lucide icons for navigation and data visualization
- **Interactive charts** — Recharts, react-force-graph-3d, sankey diagrams
- **Panel grid** — Priority-ordered layout: risk first, map mid-page, financials last

---

## 🛡️ Data Sources

| Source | Type | Free | Cadence |
|--------|------|------|---------|
| Yahoo Finance | Market data | ✅ | Daily |
| SEC EDGAR | US filings, XBRL, full-text search | ✅ | Daily |
| Korea DART | KR filings | ✅* | Daily |
| Eastmoney | CN/HK announcements | ✅ | Daily |
| UN Comtrade | Trade flows and values | ✅ | Monthly |
| World Bank WITS | Tariffs | ✅ | Monthly |
| US Census Bureau | US goods trade by country | ✅ | Weekly |
| WTO QR / ePing | Export restrictions / product regulations | ✅* | Weekly / Daily |
| GDELT 2.0 | Global news | ✅ | Daily |
| NIST NVD + CISA KEV | CVEs | ✅ | Daily |
| Federal Register | Regulations | ✅ | Daily |
| World Bank WGI / INFORM | Country stability / hazard | ✅ | Monthly |
| Wikidata | Entity metadata | ✅ | Weekly |
| PatentsView | US patents | ✅* | Weekly |
| Curated reference | Facilities, supplier links, prices, producer shares not in Comtrade (labelled in the UI) | — | Manual |

*\* Requires free API key*

---

## OpenSSF Best Practices

[![OpenSSF Best Practices](https://www.bestpractices.dev/projects/17874/badge)](https://www.bestpractices.dev/projects/17874)

This project **meets the passing level** of the
[OpenSSF Best Practices Badge](https://www.bestpractices.dev/projects/17874) (awarded 2026-12-09): all passing criteria are answered with evidence
from this repository. In short: an OSI-approved license, public version control, documented build and tests run
in CI on every pull request, a test policy, a private vulnerability-reporting process ([SECURITY.md](SECURITY.md)),
CodeQL static analysis, dependency and secret scanning with no open alerts, and dynamic analysis
(fast-check property tests in CI).

Project documents: [code of conduct](CODE_OF_CONDUCT.md) · [governance](GOVERNANCE.md) ·
[contributing](CONTRIBUTING.md) · [security policy](SECURITY.md) · [assurance case](docs/ASSURANCE.md).

<details>
<summary><b>Silver and gold: what they require and where this project stands</b></summary>

The next levels build on passing. Full criteria: [silver](https://www.bestpractices.dev/projects/17874/silver) · [gold](https://www.bestpractices.dev/projects/17874/gold).

**Silver**

| Requirement | Status |
|---|---|
| Governance document, roles and responsibilities, access continuity ([GOVERNANCE.md](GOVERNANCE.md)) | ✅ In place |
| Code of conduct ([CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)) | ✅ In place |
| DCO (or similar) for contributions | ⬜ To do |
| Bus factor of 2 or more (more than one person able to carry on the project) | ⬜ To do |
| Documentation: quick start | ✅ In place |
| Documentation: architecture | ✅ In place |
| Documentation: roadmap for the next year | ✅ In place |
| Documentation: security requirements and an assurance case (threat model and why it holds) ([docs/ASSURANCE.md](docs/ASSURANCE.md)) | ✅ In place |
| Coding standards documented and enforced by tools in CI | 🟡 Partly |
| Dependencies listed, monitored (Dependabot) and easy to update | ✅ In place |
| Private vulnerability reporting; credit for reporters; documented response process | 🟡 Partly |
| Automated integration tests in CI; tests added for new features | ✅ In place |
| Statement coverage measured in CI (pytest-cov for the ETL, c8 for the web app) | ✅ In place |
| Statement coverage of 80% or more | ⬜ To do (measured: ETL 48%; web 27% overall, 96% of `src/lib`; components untested) |
| Signed releases | ⬜ To do |
| Input validation of untrusted input; hardening (e.g. security headers) | 🟡 Partly (search input bounded, feed links scheme-checked, security headers, nonce CSP, optional access gate, no default credentials; feed payloads not yet schema-validated) |

**Gold**

| Requirement | Status |
|---|---|
| Two or more unassociated significant contributors; bus factor of 2 or more | ⬜ To do |
| Every change reviewed by a second person, with documented review standards | ⬜ To do |
| Copyright and SPDX license notice in every source file | ⬜ To do |
| Reproducible builds | ⬜ To do |
| Statement coverage of 90% and branch coverage of 80% | ⬜ To do |
| Independent security review in the last 5 years | ⬜ To do |
| Two-factor authentication required for maintainers | 🟡 Partly |
| Continuous integration and dynamic analysis with assertions | ✅ In place |
| Hardened project site (HTTPS, security headers) | ✅ In place (GitHub) |

</details>

## 📄 License

MIT — see [LICENSE](LICENSE).

Built on free and open data. No proprietary APIs required.
