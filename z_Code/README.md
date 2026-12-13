# Sources A1 and A2 — Gonçalo Serafim

Start with the [booking and moderation commands](PLATFORM.md) after setup. This revision requires a fresh load. Preserve local changes before resetting the stores.

Windows x64; Python 3.10 or newer. Run commands from this folder.

## First setup

From the repository root, download the Git LFS files first:

```powershell
git lfs install
git lfs pull
cd z_Code
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

Setup installs portable MongoDB/Elasticsearch, prepares the supplied originals,
loads both sources, imports the completed embeddings and runs the tests.
If MongoDB 8.x and Elasticsearch 8.19.x are already running on localhost ports
27017 and 9200, use `setup.ps1 -UseExisting` instead. Only database `dmi_79189_v2`
and indices `dmi-79189-v2-reviews` and `dmi-79189-v2-people` are replaced.
Allow 100 GB free space for installation, generated data and vector indexing.

## Later sessions and queries

After preparing the GPU environment below, start the portable services and Qwen:

```powershell
powershell -ExecutionPolicy Bypass -File .\database\start.ps1
.\.venv\Scripts\python.exe scripts/platform_ops.py mdb shortlist '@examples/january.json'
.\.venv\Scripts\python.exe scripts/ingest.py --quotes 6499
.\.venv\Scripts\python.exe scripts/ingest.py --search "quiet apartment"
.\.venv\Scripts\python.exe scripts/ingest.py --renewals --as-of 2026-11-13
.\.venv\Scripts\python.exe scripts/test_databases.py
```

Do not rerun setup to query existing sources: setup rebuilds them. The portable
services can be stopped with `powershell -ExecutionPolicy Bypass -File .\database\stop.ps1`.
Startup loads Qwen once; subsequent semantic queries reuse it. Shutdown releases
its GPU memory. Use `start.ps1 -SkipQwen` for MongoDB and BM25 sessions without Qwen.

To run a numbered query from the [anomalies sheet](docs/anomalies_and_handling.pdf):

```powershell
.\.venv\Scripts\python.exe scripts/query_examples.py --query 1
```

Choose a number from 1 to 21. The sheet’s appendix also gives direct commands for each query.

## Semantic search

For the first semantic query, prepare a separate GPU environment. This uses
the [official CUDA 12.8 PyTorch package](https://pytorch.org/get-started/previous-versions/)
and requires an NVIDIA GPU (the encoder was tested with 32 GB VRAM):

```powershell
.\.venv\Scripts\python.exe -m venv .venv-embeddings
.\.venv-embeddings\Scripts\python.exe -m pip install torch==2.9.1 --index-url https://download.pytorch.org/whl/cu128
.\.venv-embeddings\Scripts\python.exe -m pip install -r requirements-embeddings.txt
.\.venv-embeddings\Scripts\python.exe scripts/query_encoder.py --start
.\.venv-embeddings\Scripts\python.exe scripts/nlp.py --query "a peaceful place to sleep"
```

Qwen's pinned model is downloaded if it is not cached. The background encoder
keeps it in GPU memory and embeds each query; Elasticsearch searches the imported
review vectors. Later sessions load Qwen automatically through `database/start.ps1`.
With your own database services, run `scripts/query_encoder.py --start` after
starting Elasticsearch. The encoder exits when Elasticsearch remains unavailable
for three consecutive checks, five seconds apart. BM25 and MongoDB queries do
not need the model or a GPU.
The bundle contains 1,935,112 vectors; the other 14,964 reviews have no usable
text and remain unembedded.

## Files

- `data/original/`: unchanged supplied review CSV and property JSON.
- `data/embeddings/`: completed vectors in compressed parts, with counts,
  model configuration and SHA-256 checksums in `manifest.json`.
- `scripts/data.py`: reproducible contacts, scores, owner documents and controlled
  quality cases; produces `data/current/` and preparation evidence.
- `scripts/ingest.py`, `rules.py`, `owners.py`, `quotes.py`: loading, validation,
  reconciliation and local queries. These price policies apply only to imported evidence. Use the calendar to price a booking.
- platform_ops.py, stays.py and identity.py implement bookings, reviews and credentials.
- `scripts/embeddings.py`: resumable vector export/import, with source and text checks.
- `scripts/nlp.py`, `encoder.py`, `query_encoder.py`: model encoding, persistent
  query encoder on localhost port 8791, and kNN queries.
- `database/`: mappings, validators and portable service commands.
- `scripts/test_*.py`: unit and live database checks.
- `docs/scripts_and_execution.pdf`: a short description of each A1/A2 script.
- `docs/entity_examples.pdf`: stored entity examples.
- `docs/anomalies_and_handling.pdf`: anomalies, handling policies and worked examples.
- `scripts/query_examples.py --query N`: runs query N from that sheet.

Generated files, environments, database storage and execution reports are ignored
by Git. Originals and vector parts use Git LFS. The prepared sources contain
1,950,076 logical reviews, 25,020 properties and 9,484 owners. The opening assessment uses
13 November 2026; document queries accept `--as-of`, defaulting to today.

### Local profiles and owner checks

Run setup again when upgrading from the shared profiles. It rebuilds the project stores and reuses the supplied vectors. A1 resolves reviewer names and phones from reviews. A2 resolves host contacts from listings. An account can occur in both. MongoDB calculates activity from its listings and reservations. Both sources issue and renew synthetic documents independently after fixture creation.

Use `scripts/ingest.py --quiet-count` for the review count since 2025, `--nif 210000007` for an accepted synthetic tax number or `--fiscal-issues` for flagged owners. The original number stays in `fiscal.raw`. Only a valid, unambiguous number appears in `fiscal.nif`.

Original content: [Inside Airbnb, Lisbon](https://insideairbnb.com/get-the-data/),
19 September 2026 snapshot, supplied extracts acquired 14 October 2026, CC BY 4.0.
Contacts, individual review scores, identity documents and observation times are
synthetic exercise data.

## Reproducing the evidence

Run from `z_Code` with the base Python environment, originals and local services ready. These runs replace only the dedicated `p1_audit_50000` and `p1_audit_full` databases and corresponding `p1-audit-50000-*` and `p1-audit-full-*` indices. They use separate working directories under `.runtime` and leave the normal setup intact.

```powershell
powershell -ExecutionPolicy Bypass -File .\validate.ps1 -Trial
powershell -ExecutionPolicy Bypass -File .\validate.ps1
.\.venv\Scripts\python.exe scripts/verify_archive.py
```

The trial reads the first 50,000 reviews in file order. Both runs process all listings. Each tests local reads with the other connection unavailable. The final command verifies the supplied vector parts against the full input hashes, runs a nearest-neighbour check on the first vector of each part and removes its temporary index. It does not generate embeddings. The normal setup imports the whole archive.

The `evidence/` summaries contain counts, input checksums, versions and execution statistics. Timestamps and query plan counters can vary. `scripts/audit.py` can also run immediately after `scripts/test_databases.py` on a loaded installation. Run checks with Python assertions enabled.

For search and property lists, use `--page 1 --size 5`. A dated lexical search such as `--search quiet --since 2025-01-01` returns a total and highlighted hits. Elasticsearch pages cover up to 10,000 hits. Property ranking examines qualifying price histories and retains only the prefix through the requested page.

Original reviewer names and free text remain potentially identifying. Keep raw records, vectors and named examples within the authorised environment. Use the aggregate summaries for review and verify redistribution permission before sharing data.
