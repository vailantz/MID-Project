param([ValidateSet("start","stop","init")][string]$Action="start")
$ErrorActionPreference="Stop"
$root=Split-Path $PSScriptRoot
$state=Join-Path $root ".runtime"
$pg=Join-Path $state "postgres"
$dev=Join-Path (Split-Path $root) "Dev"
$port=55481
if ($env:PG_BIN) { $env:Path="$env:PG_BIN;$env:Path" }
function Invoke-Tool($name) {
    & $name @args
    if ($LASTEXITCODE) {throw "$name failed ($LASTEXITCODE)"}
}
if ($Action -eq "stop") {
    Invoke-Tool pg_ctl -D $pg -w stop
    exit
}
if ($Action -eq "init") {
    if (Test-Path $pg) {throw "Cluster exists. Use start or follow reset instructions."}
    New-Item -ItemType Directory -Force "$state/basex"|Out-Null
    $xml=(Resolve-Path "$dev/data/cultural_catalogue.xml").Path
    Invoke-Tool java "-Dorg.basex.path=$state/basex" -cp "$dev/tools/BaseX124.jar" org.basex.BaseX -c "CREATE DB lisbon $xml"
    Invoke-Tool initdb -D $pg -U dmi_p2 --auth=trust --encoding=UTF8 --no-locale
}
Invoke-Tool pg_ctl -D $pg -l "$state/postgres.log" -o "-h 127.0.0.1 -p $port -c timezone=Europe/Lisbon" -w start
if ($Action -eq "init") {
    foreach ($file in "full_catalogue","synthetic_activity") {
        Invoke-Tool psql -X -q -w -h 127.0.0.1 -p $port -U dmi_p2 -d postgres -v ON_ERROR_STOP=1 -f "$dev/postgresql/generated/$file.sql"
    }
}
