param([switch]$UseExisting)
$ErrorActionPreference="Stop"
$root=Split-Path $PSScriptRoot
$code=Join-Path (Split-Path $root) "z_Code"
$py=Join-Path $code ".venv/Scripts/python.exe"
function Invoke-Python {
    & $py @args
    if ($LASTEXITCODE) {throw "Python step failed"}
}
if (!(Test-Path $py)) {
    python -m venv "$code/.venv"
    if ($LASTEXITCODE) {throw "Python 3.10+ required"}
}
Invoke-Python -m pip install -r "$root/requirements.txt"
if ($UseExisting) {
    Invoke-Python "$code/scripts/install_tools.py" --check-running
} else {
    Invoke-Python "$code/scripts/install_tools.py"
    & "$code/database/start.ps1" -SkipQwen
}
if (!(Test-Path "$root/.runtime/postgres")) {
    & "$PSScriptRoot/services.ps1" init
}
. "$PSScriptRoot/demo.ps1"
Invoke-Python "$PSScriptRoot/demo.py" create
Invoke-Python "$root/tests/check.py" demo
