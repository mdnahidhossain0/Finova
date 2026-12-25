param([Parameter(Mandatory=$true)][string]$BackupPath)
$ErrorActionPreference = "Stop"
$resolvedBackup = (Resolve-Path -LiteralPath $BackupPath).Path
docker compose exec -T db sh -c 'dropdb --if-exists -U "$POSTGRES_USER" agentwallet_recovery; createdb -U "$POSTGRES_USER" agentwallet_recovery'
Get-Content -AsByteStream -Raw -LiteralPath $resolvedBackup | docker compose exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d agentwallet_recovery --no-owner'
Write-Output "Restored into agentwallet_recovery"
