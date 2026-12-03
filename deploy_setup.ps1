# Bootstrap the production database (Neon) for CertChain.
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File .\deploy_setup.ps1
#
# It will ask for:
#   - the Neon DATABASE_URL (Neon dashboard -> Connect -> copy the connection string)
#   - the admin email
#   - the admin password (prompted securely by Django)
#
# It runs `migrate` (creates all tables) and then creates the administrator
# account. It does NOT run seed_demo, so no shared demo password is created.

param(
    [string]$DatabaseUrl,
    [string]$AdminEmail,
    [string]$AdminName = "Administrator"
)

$ErrorActionPreference = "Stop"

if (-not $DatabaseUrl) {
    $DatabaseUrl = Read-Host "Paste your Neon DATABASE_URL (postgresql://...)"
}
if (-not $AdminEmail) {
    $AdminEmail = Read-Host "Admin email"
}

$DatabaseUrl = $DatabaseUrl.Trim().Trim('"').Trim("'")
$AdminEmail = $AdminEmail.Trim().ToLower()

if (-not $DatabaseUrl) { throw "DATABASE_URL is required." }
if (-not $AdminEmail) { throw "Admin email is required." }

# Force production settings so the database connection requires SSL like Vercel.
$env:DATABASE_URL = $DatabaseUrl
$env:DJANGO_DEBUG = "0"
$env:DJANGO_SECRET_KEY = "bootstrap-only-" + [guid]::NewGuid().ToString("N")
if (-not $env:DJANGO_ALLOWED_HOSTS) { $env:DJANGO_ALLOWED_HOSTS = "localhost" }

Write-Host "Applying migrations to the production database..." -ForegroundColor Cyan
python manage.py migrate --noinput
if ($LASTEXITCODE -ne 0) { throw "migrate failed. Check the DATABASE_URL and try again." }

Write-Host "Creating administrator..." -ForegroundColor Cyan
python manage.py create_admin --email $AdminEmail --name $AdminName
if ($LASTEXITCODE -ne 0) { throw "create_admin failed." }

Write-Host ""
Write-Host "Done. Log in at https://oshafu.vercel.app/admin/ with $AdminEmail" -ForegroundColor Green
