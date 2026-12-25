$ErrorActionPreference = "Stop"
$backupDirectory = Join-Path $PSScriptRoot "..\backups"
New-Item -ItemType Directory -Force -Path $backupDirectory | Out-Null
$backupPath = Join-Path $backupDirectory ("agentwallet-{0}.dump" -f (Get-Date -Format "yyyyMMdd-HHmmss"))
docker compose exec -T db sh -c 'pg_dump -Fc -U "$POSTGRES_USER" "$POSTGRES_DB"' | Set-Content -AsByteStream -Path $backupPath
Write-Output $backupPath
