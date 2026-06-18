<#
.SYNOPSIS
    Backup manual de la BD de BovApp (Railway Postgres) usando pg_dump.

.DESCRIPTION
    Corre `pg_dump` contra la DATABASE_URL configurada y guarda un dump
    comprimido en `scripts/backups/` con timestamp. Lo corres a mano cuando
    quieras: `.\scripts\backup_db.ps1`.

    Para restaurar uno de los dumps en otra BD:
        pg_restore --clean --if-exists -d "<destination_url>" <archivo.dump>

.PREREQUISITOS
    1. PostgreSQL client tools instalados (pg_dump).
       - Opción A (Scoop):       scoop install postgresql
       - Opción B (Chocolatey):  choco install postgresql --params '/Password:x'
       - Opción C (oficial):     https://www.postgresql.org/download/windows/
                                 (basta con marcar "Command Line Tools" en el wizard)
       Verifica que está bien:   pg_dump --version

    2. Una de estas dos:
       a) Variable de entorno DATABASE_URL seteada, o
       b) Archivo `scripts\.env.backup` con la línea:
              DATABASE_URL=postgresql://user:pass@host:port/dbname

       La URL la sacas de Railway → tu proyecto → Postgres → Connect →
       "Postgres Connection URL".

    El archivo `.env.backup` está en .gitignore — NO se commitea.

.NOTES
    - Formato custom (-F c) → backup compacto + permite restore selectivo.
    - Compresión 9 → reduce tamaño ~5x respecto a SQL plano.
    - Los dumps se guardan en `scripts/backups/` (también gitignored).
#>

[CmdletBinding()]
param(
    # Opcional: pasar la URL como argumento sobrescribe el .env y la env var.
    [string]$DatabaseUrl,
    # Cuántos backups recientes mantener. Los más viejos se borran.
    [int]$KeepLast = 14
)

$ErrorActionPreference = "Stop"

# ─── 1. Resolver la DATABASE_URL ──────────────────────────────────────

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$EnvFile = Join-Path $ScriptDir ".env.backup"

if (-not $DatabaseUrl) {
    if ($env:DATABASE_URL) {
        $DatabaseUrl = $env:DATABASE_URL
    }
    elseif (Test-Path $EnvFile) {
        Get-Content $EnvFile | ForEach-Object {
            $line = $_.Trim()
            if ($line -and -not $line.StartsWith("#")) {
                $parts = $line -split "=", 2
                if ($parts.Length -eq 2 -and $parts[0].Trim() -eq "DATABASE_URL") {
                    $DatabaseUrl = $parts[1].Trim().Trim('"').Trim("'")
                }
            }
        }
    }
}

if (-not $DatabaseUrl) {
    Write-Host "ERROR: no encontré DATABASE_URL." -ForegroundColor Red
    Write-Host "Opciones:" -ForegroundColor Yellow
    Write-Host "  1) Setea la env: `$env:DATABASE_URL = 'postgresql://...'"
    Write-Host "  2) Crea $EnvFile con: DATABASE_URL=postgresql://..."
    Write-Host "  3) Pasala como argumento: .\backup_db.ps1 -DatabaseUrl 'postgresql://...'"
    exit 1
}

# ─── 2. Verificar pg_dump ─────────────────────────────────────────────
#
# Prioridad:
#   1. pg_dump en el PATH (lo más simple).
#   2. Auto-detección en C:\Program Files\PostgreSQL\<version>\bin\
#      cuando el user instaló con el wizard oficial pero no agregó al PATH
#      — tomamos la versión más alta disponible.

$pgDumpPath = $null
$cmd = Get-Command pg_dump -ErrorAction SilentlyContinue
if ($cmd) {
    $pgDumpPath = $cmd.Source
}
else {
    $candidates = @(
        "C:\Program Files\PostgreSQL",
        "C:\Program Files (x86)\PostgreSQL"
    )
    foreach ($base in $candidates) {
        if (Test-Path $base) {
            $found = Get-ChildItem -Path $base -Directory -ErrorAction SilentlyContinue |
                Sort-Object Name -Descending |
                ForEach-Object {
                    $exe = Join-Path $_.FullName "bin\pg_dump.exe"
                    if (Test-Path $exe) { $exe }
                } |
                Select-Object -First 1
            if ($found) {
                $pgDumpPath = $found
                break
            }
        }
    }
}

if (-not $pgDumpPath) {
    Write-Host "ERROR: no encontré pg_dump.exe." -ForegroundColor Red
    Write-Host "Buscado en el PATH y en:" -ForegroundColor Yellow
    Write-Host "  C:\Program Files\PostgreSQL\<version>\bin\"
    Write-Host "Si tienes Postgres en otra ruta, agrega esa carpeta al PATH" -ForegroundColor Yellow
    Write-Host "o reinstala marcando 'Command Line Tools' en el wizard." -ForegroundColor Yellow
    exit 1
}

Write-Host "Usando pg_dump: $pgDumpPath" -ForegroundColor DarkGray

# ─── 3. Crear directorio de backups ───────────────────────────────────

$BackupDir = Join-Path $ScriptDir "backups"
if (-not (Test-Path $BackupDir)) {
    New-Item -ItemType Directory -Path $BackupDir | Out-Null
}

# ─── 4. Correr pg_dump ────────────────────────────────────────────────

$Timestamp = Get-Date -Format "yyyy-MM-dd_HH-mm-ss"
$OutFile = Join-Path $BackupDir "bovapp_$Timestamp.dump"

Write-Host "Backup de BovApp Postgres" -ForegroundColor Cyan
Write-Host "  → destino: $OutFile"
Write-Host ""

$start = Get-Date
try {
    # -F c → custom format (binario compacto)
    # -Z 9 → compresión máxima
    # --no-owner / --no-acl → portable a otras BDs sin chocar con users
    & $pgDumpPath $DatabaseUrl `
        -F c `
        -Z 9 `
        --no-owner `
        --no-acl `
        -f $OutFile

    if ($LASTEXITCODE -ne 0) {
        throw "pg_dump devolvió exit code $LASTEXITCODE"
    }
}
catch {
    Write-Host "ERROR al hacer el dump:" -ForegroundColor Red
    Write-Host "  $($_.Exception.Message)" -ForegroundColor Red
    if (Test-Path $OutFile) { Remove-Item $OutFile -Force }
    exit 1
}

$elapsed = ((Get-Date) - $start).TotalSeconds
$sizeMb = [math]::Round((Get-Item $OutFile).Length / 1MB, 2)

Write-Host "Backup OK" -ForegroundColor Green
Write-Host "  tamaño: $sizeMb MB"
Write-Host "  duración: $([math]::Round($elapsed, 1))s"
Write-Host ""

# ─── 5. Limpiar dumps viejos (mantener KeepLast más recientes) ────────

$all = Get-ChildItem -Path $BackupDir -Filter "bovapp_*.dump" |
    Sort-Object LastWriteTime -Descending

if ($all.Count -gt $KeepLast) {
    $toDelete = $all | Select-Object -Skip $KeepLast
    Write-Host "Limpiando $($toDelete.Count) dumps viejos (mantengo los $KeepLast más recientes)..." -ForegroundColor DarkGray
    foreach ($f in $toDelete) {
        Remove-Item $f.FullName -Force
        Write-Host "  borrado: $($f.Name)" -ForegroundColor DarkGray
    }
}

Write-Host "Listo." -ForegroundColor Green
