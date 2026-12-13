# Lisbon · P2 virtual integration

Read [the report](report/Report_P2.pdf) or run the live presentation. All commands below start in the **P2** directory in Windows PowerShell. Keep the sibling Dev and z_Code folders alongside P2. The release includes the required parts of both.

## First run

Use 64-bit Windows, Python 3.10+ with venv and SQLite 3.30+, Java 17+ on PATH and PostgreSQL 16 binaries. Use a short local path and a trusted, single-user PC. The servers bind to loopback without authentication. Leave ports 55481, 27017, 9200 and 9300 free for the default installation. Allow several GB of disk space and internet access for the first install. No CUDA, LFS, private extracts or model weights are needed for the demo.

~~~powershell
$env:PG_BIN = 'C:\Program Files\PostgreSQL\16\bin'
powershell -ExecutionPolicy Bypass -File database/setup.ps1
~~~

If the PostgreSQL tools are on PATH, omit the first line. If your local MongoDB 8 and Elasticsearch 8.19 already run without authentication, append -UseExisting to the setup command. The alternative endpoints are MONGO_URI and ES_URL. Setup installs Python dependencies, starts the portable A engines unless using existing ones, creates the B stores, generates demo records and checks the answers. The first run assumes fresh demo names and a new P2 cluster.

## Run and present

~~~powershell
Set-ExecutionPolicy -Scope Process Bypass
. ./database/demo.ps1
$py = '..\z_Code\.venv\Scripts\python.exe'
& $py run.py Q01 --listing 6499
& $py run.py Q10 --limit 1
& $py run.py Q12 --limit 15
& $py run.py verify --review demo-6499-0
& $py run.py all --limit 1
& $py presentation.py
~~~

The presentation pauses between live questions. See [the speakers' guide](PRESENTATION.md). All returns all twelve counts and a sample per query. The limit controls displayed rows. Zero requests the complete answer and can use substantial memory for Q03. Q01 and Q02 use the supplied listing. Dates, radii and thresholds follow [the catalogue](queries/README.md).

## Tests and expected results

~~~powershell
& $py tests/check.py offline
& $py tests/check.py demo
~~~

The offline checks exercise the contracts against hand-calculated cases. The live checks compare counts and selected fields, simulate outages via temporary endpoint changes and exit nonzero on failure. They leave the databases running. Baselines are in queries/demo.json and queries/full.json.

## Stop, restart and reset

~~~powershell
./database/services.ps1 stop
../z_Code/database/stop.ps1
~~~

Skip the second command for existing servers. To restart in a fresh shell, set PG_BIN as above and run

~~~powershell
Set-ExecutionPolicy -Scope Process Bypass
../z_Code/database/start.ps1 -SkipQwen
./database/services.ps1 start
. ./database/demo.ps1
$py = '..\z_Code\.venv\Scripts\python.exe'
~~~

Skip start.ps1 for existing servers. BaseX runs as a local Java process per request. To **replace the demo data**, with the servers running, use

~~~powershell
& $py database/demo.py reset
& $py database/demo.py create
~~~

Reset drops only p2_demo_lisbon, p2-demo-people and p2-demo-reviews on the configured local servers. To rebuild both B stores, stop PostgreSQL, rename P2/.runtime to an unused backup name and run ./database/services.ps1 init. Recreate the demo after changing the B2 fixture. The P2 cluster uses its own port and data directory. No P1 database needs to be reset.

## Full P1 profile

For an authorised installation with P1 already loaded, use a fresh shell, start the P1 engines and the P2 B cluster and set PG_BIN as above. Omit demo.ps1. The source defaults are dmi_79189_v2, dmi-79189-v2-reviews and dmi-79189-v2-people. Override with MONGO_DATABASE, ES_REVIEW_INDEX and ES_PEOPLE_INDEX if necessary. Run the same queries and tests/check.py full using the same interpreter. The demo review IDs belong exclusively to the demonstration. The full baseline assumes the unchanged P1 snapshot. The standalone release supplies the demo. Full P1 installation instructions are in the private working tree under z_Code.

## Where to look

- run.py and src/mediator.py select sources and evaluate named queries in private memory.
- src/sources.py, src/geometry.py and src/verification.py read sources, compute distances and verify stays.
- models/ contains the executable global schema, source projections and value dictionary. The local schemas and mapping guide are in [models/README.md](models/README.md).
- [Data and licences](data/README.md) · [AI declaration](AI.md) · [Report source](report/Report_P2.tex). Compile the report with Tectonic from report/.
