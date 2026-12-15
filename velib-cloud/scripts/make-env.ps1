<#
Génère le fichier .env avec des secrets aléatoires (équivalent Windows de make-env.sh).

    .\scripts\make-env.ps1 -Local                                  # essai local, sans Azure
    .\scripts\make-env.ps1 -ConnectionString "<chaîne de connexion>"  # lake Azure

Le fichier .env n'est jamais versionné (voir .gitignore).
#>
param(
    [string]$ConnectionString = "",
    [switch]$Local
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$envFile = Join-Path $root ".env"

if (Test-Path $envFile) { throw ".env existe déjà : supprimez-le d'abord si vous voulez le régénérer." }
if (-not $Local -and -not $ConnectionString) { throw "Indiquez -Local ou -ConnectionString `"...`"" }

function New-RandomBytes([int]$count) {
    $bytes = New-Object byte[] $count
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($bytes)
    return $bytes
}
# Mots de passe en hexadécimal : uniquement des caractères sûrs dans une URL.
function New-Hex([int]$count) { return -join (New-RandomBytes $count | ForEach-Object { $_.ToString("x2") }) }

$fernet = [Convert]::ToBase64String((New-RandomBytes 32)).Replace("+", "-").Replace("/", "_")
$backend = "azure"
if ($Local) { $backend = "local" }
$adminPassword = New-Hex 12

$lines = @(
    "POSTGRES_PASSWORD=$(New-Hex 24)",
    "AIRFLOW_DB_PASSWORD=$(New-Hex 24)",
    "VELIB_LOADER_PASSWORD=$(New-Hex 24)",
    "VELIB_WEB_PASSWORD=$(New-Hex 24)",
    "AIRFLOW_ADMIN_PASSWORD=$adminPassword",
    "AIRFLOW_FERNET_KEY=$fernet",
    "AIRFLOW_JWT_SECRET=$(New-Hex 24)",
    "LAKE_BACKEND=$backend",
    "DATALAKE_CONNECTION_STRING='$ConnectionString'",
    "DATALAKE_CONTAINER=velib-raw",
    "LOOKBACK_DAYS=7",
    "MAX_FILES_PER_RUN=200",
    "RETENTION_DAYS=45"
)
# Écriture en UTF-8 sans BOM et avec des fins de ligne LF (attendu par Docker Compose).
[System.IO.File]::WriteAllText($envFile, (($lines -join "`n") + "`n"))
New-Item -ItemType Directory -Force (Join-Path $root "local-lake") | Out-Null

Write-Host ".env créé. Mot de passe de l'interface Airflow (utilisateur admin) : $adminPassword"
