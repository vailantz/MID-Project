# Virtual Data Integration System for Accommodation and Local Discovery in Lisbon — Project P1

This repository contains the work developed for the **Data Modelling and Integration (DMI)** course (Master's in Informatics Engineering, UALG), focused on the design, implementation, population, and quality assessment of autonomous heterogeneous local data sources in Lisbon, preparing the foundation for virtual data integration.

The core goal is to model and query complementary urban tourism subtopics across four distinct storage paradigms while preserving source autonomy, provenance, and declarative integrity:

- **Source B1 — Restaurants & Local Activity (PostgreSQL 16):** Relational catalogue of 5,261 Lisbon dining establishments and 12,167 cuisine/venue-type label associations (Tripadvisor snapshot), paired with a deterministic activity scenario (12 group representatives, 19 reservations, and 28 visits) enforced by natural composite candidate keys and declarative `CHECK` / `FOREIGN KEY` constraints.
- **Source B2 — Cultural Heritage (BaseX 12.4 Native XML):** Hierarchical XML catalogue of 130 municipal cultural records (67 museums and 63 monuments from Câmara Municipal de Lisboa), validated against `catalogue.xsd` (`xs:key` / `xs:keyref`, `xsi:nil`) and queried via XPath and XQuery.
- **Source A1 — Guest reviews and moderation (Elasticsearch):** Inverted lexical (BM25) and optional vector (`int8_hnsw`, 1,024-dim Qwen3-Embedding-4B) index over 1,950,076 logical guest reviews (1,964,992 observations) and 1,754,187 reviewer profiles from Inside Airbnb.
- **Source A2 — Booking and pricing (MongoDB):** Document database storing 25,020 accommodation listings, 9,484 host/owner profiles with billing and tax validation, 4,995 guests, calendar histories, bookings, simulated payments and 23,661 price-quote families (24,861 monetary observations), with `2dsphere` geospatial indexing and JSON Schema validators.

---

## Report

The formal academic report for **Project P1** is available in [`report/`](report/):

- **[English Report (PDF)](report/Report_P1.pdf)** — Compiled Project P1 report
- Complete LaTeX source files (`main.tex`, `sections/`), four source-specific sets of conceptual, logical and physical models, and bibliography are maintained in [`report/`](report/).

---

## Repository Structure

| Directory / File | Description |
| :--- | :--- |
| [`report/`](report/) | Compiled Project P1 report ([`Report_P1.pdf`](report/Report_P1.pdf)), four source-specific sets of conceptual, logical and physical models, and complete LaTeX source files ([`main.tex`](report/main.tex), [`sections/`](report/sections/)). |
| [`Dev/`](Dev/) | Implementation of **Sources B1 (PostgreSQL 16)** and **B2 (BaseX 12.4 XML)**: schemas, profiling/loading/validation scripts, SQL & XQuery queries, synthetic activity fixtures, and validation reports. |
| [`Dev/run.cmd`](Dev/run.cmd) | Make-style shortcut runner (`run all`, `run pg`, `run sql`, `run psql`, `run xml`, `run xquery`, `run clean`) with automatic UTF-8 configuration. |
| [`Dev/data/`](Dev/data/) | Municipal cultural XML working copy (`cultural_catalogue.xml`), deterministic synthetic activity fixtures (`synthetic_activity.json`), and SHA-256 provenance manifest (`provenance.json`). |
| [`Dev/postgresql/`](Dev/postgresql/) | Relational schema (`01_schema.sql`), deterministic generated SQL (`generated/full_catalogue.sql`, `generated/synthetic_activity.sql`), quality checks (`04_quality.sql`), GAV views (`05_views_and_unfolding.sql`), and P1 activity queries (`06_p1_activity_queries.sql`). |
| [`Dev/xml_basex/`](Dev/xml_basex/) | XML Schema (`catalogue.xsd`) and XQuery scripts (`01_museums.xq` to `06_p1_quality.xq`) over the municipal cultural catalogue (`Dev/data/cultural_catalogue.xml`). |
| [`Dev/scripts/`](Dev/scripts/) | Automated Python and PowerShell preparation and verification scripts (`profile_source.py`, `prepare_full_catalogue.py`, `prepare_synthetic_activity.py`, `check_full_catalogue.py`, `check_basex_p1.py`, `basex_p1.ps1`). |
| [`Dev/results/`](Dev/results/) | Consolidated execution logs, SHA-256 provenance manifests, XML/XQuery outputs (`basex_p1/`), and JSON validation reports. |
| [`z_Code/`](z_Code/) | Sources A1 (Elasticsearch) and A2 (MongoDB): preparation, loading, local queries, tests and completed review embeddings. |
| [`z_Code/docs/entity_examples.pdf`](z_Code/docs/entity_examples.pdf) | Stored A1/A2 examples and calendar events. |
| [`Fontes/`](Fontes/) | Preserved original datasets and provenance metadata (`Tripadvisor_Kaggle/`, `Camara_Municipal/`, `InsideAirbnb/`). |
| [`Docs/`](Docs/) | Official course project brief ([`DMI_Projects_2026_2027.pdf`](Docs/DMI_Projects_2026_2027.pdf)) and project proposal ([`project_proposal.pdf`](Docs/project_proposal.pdf)). |

---

## Requirements

### Sources B1 & B2 (`Dev/`)
- **OS:** Windows x64
- **Python:** $\ge 3.11$ (with `lxml` for XSD validation)
- **PostgreSQL:** $\ge 16$ (`initdb`, `pg_ctl`, `psql`, `createdb` binaries)
- **Java & BaseX:** Java $\ge 17$ (uses the self-contained `Dev/tools/BaseX124.jar` included in the repository)

### Sources A1 & A2 (`z_Code/`)
- **OS:** Windows x64
- **Python:** $\ge 3.10$
- **Git LFS:** required for the original datasets and completed vectors.
- **Free disk space:** 100 GB for data, model files and full vector indexing.
- **Services:** MongoDB 8.x and Elasticsearch 8.19.x; `setup.ps1` can install portable versions or use already running services.
- **Semantic queries:** NVIDIA GPU and CUDA-enabled PyTorch; see [`z_Code/README.md`](z_Code/README.md).

---

## Reproducibility & Quickstart Guide

### Step 1: Clone the Repository
```powershell
git clone https://github.com/vailantz/MID-Project.git
cd MID-Project
git lfs install
git lfs pull
```

To test only A1/A2, go directly to Step 3.

### Step 2: Run & Validate Sources B1 (PostgreSQL) and B2 (BaseX XML)
From [`Dev/`](Dev/), use the [`run.cmd`](Dev/run.cmd) shortcut runner (works in both CMD and PowerShell with UTF-8 preconfigured):

```cmd
cd Dev

run           # Display all available shortcut commands
run all       # Run full pipeline (CSV profile + 39 PostgreSQL checks + 37 BaseX XML checks)
run profile   # Profile the original Lisbon CSV extract (5,261 establishments)
run pg        # Launch isolated PostgreSQL B1 (port 55441), run 39 checks, and keep open
run sql       # Execute P1 SQL queries (06_p1_activity_queries.sql) against open instance
run psql      # Open interactive PostgreSQL shell (tiago_p1=#) in UTF-8
run xml       # Validate XML against XSD and run all 37 BaseX B2 checks
run xquery    # Display the seven validated XQuery results
run xquery 07_parish_directory  # Santa Maria Maior monuments
run clean     # Clean temporary runtime folders (.runtime and __pycache__)
```

### Step 3: Run & Validate Sources A1 (Elasticsearch) and A2 (MongoDB)
See [the platform guide](z_Code/PLATFORM.md) for bookings, payments, availability, credential renewal and review moderation. Setup rebuilds the project stores. Preserve any live changes first.

From the repository root (A1/A2 only):

```powershell
cd z_Code
powershell -ExecutionPolicy Bypass -File .\setup.ps1

.\.venv\Scripts\python.exe scripts/ingest.py --quiet-count
.\.venv\Scripts\python.exe scripts/ingest.py --search quiet --since 2025-01-01 --page 1 --size 5
.\.venv\Scripts\python.exe scripts/platform_ops.py mdb shortlist '@examples/january.json'
.\.venv\Scripts\python.exe scripts/ingest.py --nif 210000007
.\.venv\Scripts\python.exe scripts/ingest.py --fiscal-issues
.\.venv\Scripts\python.exe scripts/ingest.py --quotes 6499 --quote-policy latest-valid
.\.venv\Scripts\python.exe scripts/ingest.py --search "quiet apartment"
.\.venv\Scripts\python.exe scripts/ingest.py --renewals --as-of 2026-11-13
.\.venv\Scripts\python.exe scripts/test_databases.py
```

[Validation evidence](z_Code/evidence/) includes the reduced and full database checks. See [reproduction steps](z_Code/README.md#reproducing-the-evidence). Run `python report/check_cases.py` from the repository root to verify the example boundaries, Lisbon labels and visit counts.

The report specifies four local examples (L01-L04) and twelve planned global queries (Q01-Q12). The September booking register is in `Dev/postgresql/07_booking_register.sql`.

Setup prepares the originals, loads MongoDB/Elasticsearch and imports the completed
embeddings supplied through Git LFS. No review embedding generation is needed.
The first Git LFS download includes approximately 8 GB of originals and vectors.
If compatible MongoDB and Elasticsearch services are already running, use
`setup.ps1 -UseExisting` instead. Setup replaces only the A1/A2 database and indices.

For later sessions, run `powershell -ExecutionPolicy Bypass -File .\database\start.ps1`
from `z_Code/` instead of rerunning setup. After GPU setup, this also loads Qwen once
and keeps it in GPU memory for repeated semantic queries. Use `start.ps1 -SkipQwen`
for MongoDB and BM25 only. If using your own services, start them normally and run
`scripts/query_encoder.py --start` with the GPU Python environment.
GPU setup and semantic-query commands are in [`z_Code/README.md`](z_Code/README.md).

---

## Individual Contributions

- **Tiago Vailant (`a79922`):** Dining, cultural heritage, and local activity subtopic (**Source B1** in PostgreSQL and **Source B2** in BaseX XML, `Dev/` directory) and specification of integrated queries **Q03, Q04, Q07, Q08, Q10, and Q12**.
- **Gonçalo Serafim (`a79189`):** Accommodation, guest reviews, owner documentation, and price quotes subtopic (**Source A1** in Elasticsearch and **Source A2** in MongoDB, `z_Code/` package) and specification of integrated queries **Q01, Q02, Q05, Q06, Q09, and Q11**.
- **Joint Work:** Shared domain glossary, heterogeneity and conflict resolution matrix for Phase P2, and consolidation of the final report.

---

## Credits

Generative AI assisted with code development, testing, diagrams, LaTeX and editing. The authors are responsible for the submitted work.

---

## Authors

**Tiago Vailant**
- **Student ID:** a79922
- **Institutional Email:** a79922@ualg.pt
- **Institution:** Universidade do Algarve

**Gonçalo Serafim**
- **Student ID:** a79189
- **Institutional Email:** a79189@ualg.pt
- **Institution:** Universidade do Algarve
