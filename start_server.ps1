# Start TicketWave local server with automatic migrations and one-time idempotent demo seeding.
$ErrorActionPreference = 'Stop'

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Python = Join-Path $Root '.venv\Scripts\python.exe'
$DemoCredsFile = Join-Path $Root 'TicketWave_Demo.private.txt'

if (-not (Test-Path $Python)) {
    throw "Virtual environment Python not found at $Python"
}

Push-Location $Root
try {
    Write-Host 'Running database migrations...' -ForegroundColor Cyan
    & $Python manage.py migrate
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    Write-Host 'Checking demo seed data (runs once, idempotent)...' -ForegroundColor Cyan
    $seedOutput = & $Python manage.py seed_data 2>&1
    if ($LASTEXITCODE -ne 0) {
        $seedOutput | ForEach-Object { Write-Host $_ }
        exit $LASTEXITCODE
    }

    $seedText = ($seedOutput | Out-String)
    Write-Host $seedText.Trim()

    # Only save credentials on initial creation so existing logins are never overwritten.
    if ($seedText -match 'Created TicketWave demo data\.') {
        Set-Content -Path $DemoCredsFile -Value $seedText -Encoding UTF8
        Write-Host "Saved demo credentials to $DemoCredsFile (gitignored)." -ForegroundColor Green
    }

    Write-Host 'Starting server at http://127.0.0.1:8000/ (Swagger: /api/docs/, Admin: /admin/)...' -ForegroundColor Green
    & $Python manage.py runserver @args
}
finally {
    Pop-Location
}
