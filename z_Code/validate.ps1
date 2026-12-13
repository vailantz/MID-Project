param(
    [switch]$Trial,
    [string]$PythonPath = "$PSScriptRoot\.venv\Scripts\python.exe",
    [int]$MongoPort = 27017,
    [int]$ElasticPort = 9200
)
$ErrorActionPreference = 'Stop'
$python = (Resolve-Path $PythonPath).Path
$size = if ($Trial) { '50000' } else { 'full' }
$run = Join-Path $PSScriptRoot ".runtime\audit-$size"
$env:MONGO_DATABASE = "p1_audit_$size"
$env:ES_REVIEW_INDEX = "p1-audit-$size-reviews"
$env:ES_PEOPLE_INDEX = "p1-audit-$size-people"
$env:MONGO_URI = "mongodb://127.0.0.1:$MongoPort"
$env:ES_URL = "http://127.0.0.1:$ElasticPort"
New-Item -ItemType Directory -Force "$run\data\original" | Out-Null
Copy-Item "$PSScriptRoot\data\original\79189_*" "$run\data\original" -Force
foreach ($dir in 'database', 'scripts') {
    Copy-Item "$PSScriptRoot\$dir" $run -Recurse -Force
}
function Invoke-CheckScript($scriptName) {
    & $python -B "$run\scripts\$scriptName.py" @args
    if ($LASTEXITCODE -ne 0) { throw "$scriptName failed" }
}
if ($Trial) { Invoke-CheckScript data --limit 50000 } else { Invoke-CheckScript data }
Invoke-CheckScript ingest --reset
Invoke-CheckScript platform_ops mdb install
Invoke-CheckScript test_databases
Invoke-CheckScript test_platform
Invoke-CheckScript audit
$es = $env:ES_URL
$mongo = $env:MONGO_URI
try {
    $env:MONGO_URI = 'mongodb://127.0.0.1:1'
    Invoke-CheckScript ingest --quiet-count
    $env:MONGO_URI = $mongo
    $env:ES_URL = 'http://127.0.0.1:1'
    Invoke-CheckScript platform_ops mdb shortlist "@$PSScriptRoot/examples/january.json"
} finally {
    $env:ES_URL = $es
    $env:MONGO_URI = $mongo
}
Copy-Item "$run\evidence\platform_*.json" "$PSScriptRoot\evidence" -Force
Copy-Item "$run\evidence\audit_*.json" "$PSScriptRoot\evidence" -Force
