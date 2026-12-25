# Waits for the charger, then prepares the remaining pictures and trains the phone model.
Set-Location (Split-Path $PSScriptRoot)
$py = "engine\.venv\Scripts\python.exe"
while ((Get-CimInstance Win32_Battery).BatteryStatus -eq 1) { Start-Sleep 20 }
"charger connected $(Get-Date -Format HH:mm)"
$todo = Get-ChildItem bench\data -Filter *.parquet | Where-Object {
    $_.Name -notlike 'reddit_test*' -and -not (Test-Path ($_.FullName -replace 'parquet$', 'pkl')) }
foreach ($f in $todo) { & $py bench\prepare.py $f.FullName }
Set-Location bench
& "..\$py" -u train_phone.py --minutes 45 --batch 32
