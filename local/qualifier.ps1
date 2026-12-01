<#
.SYNOPSIS
  Qualifier en una sola máquina: Supabase + grading-engine + ai-orchestrator + web, en Docker.

.DESCRIPTION
  .\qualifier.ps1 up        Levanta todo (la primera vez tarda: descarga imágenes y construye).
  .\qualifier.ps1 down      Detiene todo. Los datos se conservan.
  .\qualifier.ps1 status    Qué está corriendo y en qué direcciones.
  .\qualifier.ps1 logs      Registros de los servicios (o de uno: .\qualifier.ps1 logs web).
  .\qualifier.ps1 rebuild   Reconstruye y reinicia los servicios tras cambiar código (o uno: rebuild web).
  .\qualifier.ps1 accounts  Crea las cuentas de prueba del personal (pide una contraseña).
  .\qualifier.ps1 reset     Borra la base local y la vuelve a crear desde las migraciones y el seed.
  .\qualifier.ps1 test      Corre las pruebas de la base (pgTAP, las de CI). Cada una se deshace: no deja datos.

  Requisitos: Docker Desktop corriendo y Node.js. La primera ejecución descarga la CLI de
  Supabase (npx) y sus imágenes. Ver local/README.md.
#>
param(
  [Parameter(Position = 0)]
  [ValidateSet('up', 'down', 'status', 'logs', 'rebuild', 'accounts', 'reset', 'test')]
  [string]$Command = 'up',

  [Parameter(Position = 1)]
  [string]$Service
)

$ErrorActionPreference = 'Stop'

# The Supabase CLI, pinned: the last 2.x release (2026-11-02). 3.x is a major
# version from November 2026 and has not been tried here.
$SupabaseCli = 'supabase@2.122.1'

$Local = $PSScriptRoot
$Root = Split-Path -Parent $Local
$DbDir = Join-Path $Root 'db'
$Generated = Join-Path $Local '.env.generated'
$UserEnv = Join-Path $Local '.env'

function Write-Step([string]$Text) { Write-Host "`n==> $Text" -ForegroundColor Cyan }

function Assert-Docker {
  # A terminal opened before Docker Desktop was installed keeps the old PATH.
  $desktopBin = Join-Path $env:ProgramFiles 'Docker\Docker\resources\bin'
  if (-not (Get-Command docker -ErrorAction SilentlyContinue) -and (Test-Path (Join-Path $desktopBin 'docker.exe'))) {
    $env:Path = "$desktopBin;$env:Path"
  }
  if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "Docker no está instalado. Instala Docker Desktop (local/README.md) y vuelve a correr este comando."
  }
  & docker version --format '{{.Server.Version}}' | Out-Null
  if ($LASTEXITCODE -ne 0) {
    throw "Docker está instalado pero no responde. Abre Docker Desktop, espera a que diga 'Engine running' y vuelve a intentar."
  }
}

function Invoke-Supabase([string[]]$CliArgs) {
  Push-Location $DbDir
  try {
    & npx --yes $SupabaseCli @CliArgs
    if ($LASTEXITCODE -ne 0) { throw "supabase $($CliArgs -join ' ') falló (código $LASTEXITCODE)." }
  } finally {
    Pop-Location
  }
}

function Get-SupabaseEnv {
  Push-Location $DbDir
  try {
    $lines = & npx --yes $SupabaseCli status -o env
    if ($LASTEXITCODE -ne 0) { throw "No se pudo leer el estado de Supabase. ¿Está levantado? (.\qualifier.ps1 up)" }
  } finally {
    Pop-Location
  }
  $values = @{}
  foreach ($line in $lines) {
    if ($line -match '^([A-Z_]+)="?(.*?)"?$') { $values[$Matches[1]] = $Matches[2] }
  }
  foreach ($key in 'ANON_KEY', 'SERVICE_ROLE_KEY') {
    if (-not $values[$key]) { throw "supabase status no devolvió $key." }
  }
  return $values
}

function Read-EnvFile([string]$Path) {
  $values = @{}
  if (Test-Path $Path) {
    foreach ($line in Get-Content $Path) {
      if ($line -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$') { $values[$Matches[1]] = $Matches[2] }
    }
  }
  return $values
}

function New-Token {
  $bytes = New-Object byte[] 32
  [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
  return ($bytes | ForEach-Object { $_.ToString('x2') }) -join ''
}

# The keys compose reads. The service token is generated once and kept: all
# three services must hold the same one (CLAUDE.md), and changing it under a
# running stack makes every /score answer 401.
function Write-GeneratedEnv {
  $supabase = Get-SupabaseEnv
  $previous = Read-EnvFile $Generated
  $token = if ($previous['SERVICE_AUTH_TOKEN']) { $previous['SERVICE_AUTH_TOKEN'] } else { New-Token }
  $content = @(
    '# Escrito por qualifier.ps1. No lo edites ni lo subas a git: se reescribe en cada "up".',
    "SUPABASE_ANON_KEY=$($supabase['ANON_KEY'])",
    "SUPABASE_SERVICE_ROLE_KEY=$($supabase['SERVICE_ROLE_KEY'])",
    "SERVICE_AUTH_TOKEN=$token"
  )
  # UTF-8 without BOM: compose reads the first line as a variable otherwise.
  [System.IO.File]::WriteAllLines($Generated, $content, (New-Object System.Text.UTF8Encoding $false))
}

function Invoke-Compose([string[]]$ComposeArgs) {
  $files = @('--project-directory', $Local, '-f', (Join-Path $Local 'docker-compose.yml'), '--env-file', $Generated)
  if (Test-Path $UserEnv) { $files += @('--env-file', $UserEnv) }
  & docker compose @files @ComposeArgs
  if ($LASTEXITCODE -ne 0) { throw "docker compose $($ComposeArgs -join ' ') falló (código $LASTEXITCODE)." }
}

function Wait-Web {
  Write-Step 'Esperando a que la aplicación responda en http://localhost:3000'
  $deadline = (Get-Date).AddMinutes(3)
  while ((Get-Date) -lt $deadline) {
    try {
      $response = Invoke-WebRequest -Uri 'http://localhost:3000' -UseBasicParsing -MaximumRedirection 0 -TimeoutSec 5 -ErrorAction Stop
      if ($response.StatusCode -lt 500) { return $true }
    } catch {
      # A redirect to the sign-in page is a healthy answer.
      $status = $_.Exception.Response.StatusCode.value__
      if ($status -and $status -lt 500) { return $true }
    }
    Start-Sleep -Seconds 3
  }
  return $false
}

function Show-Addresses {
  Write-Host ''
  Write-Host 'Qualifier local:' -ForegroundColor Green
  Write-Host '  Aplicación        http://localhost:3000'
  Write-Host '  Supabase Studio   http://127.0.0.1:54323   (la base de datos, con interfaz)'
  Write-Host '  Correos de Auth   http://127.0.0.1:54324   (lo que Supabase Auth "envía")'
  Write-Host '  Orquestador       http://127.0.0.1:4002/health'
  Write-Host '  Motor de reglas   http://127.0.0.1:4001/health'
  if (-not (Test-Path $UserEnv) -or -not (Read-EnvFile $UserEnv)['ANTHROPIC_API_KEY']) {
    Write-Host ''
    Write-Host '  Falta ANTHROPIC_API_KEY en local\.env: sin ella no se leen documentos ni se puntúa.' -ForegroundColor Yellow
    Write-Host '  Copia local\env.example a local\.env, pon la clave y corre: .\qualifier.ps1 rebuild ai-orchestrator' -ForegroundColor Yellow
  }
}

switch ($Command) {
  'up' {
    Assert-Docker
    Write-Step 'Supabase: base de datos, Auth y Storage (la primera vez aplica todas las migraciones y el seed)'
    Invoke-Supabase @('start')
    Write-GeneratedEnv
    Write-Step 'Servicios: grading-engine, ai-orchestrator y web'
    Invoke-Compose @('up', '-d', '--build')
    if (Wait-Web) { Show-Addresses } else {
      Write-Host 'La aplicación no respondió en 3 minutos. Mira: .\qualifier.ps1 logs web' -ForegroundColor Yellow
    }
    Write-Host ''
    Write-Host 'Primera vez: crea las cuentas del personal con  .\qualifier.ps1 accounts' -ForegroundColor Green
  }
  'down' {
    Assert-Docker
    if (Test-Path $Generated) { Invoke-Compose @('down') }
    Invoke-Supabase @('stop')
    Write-Host 'Detenido. Los datos se conservan para el próximo "up".'
  }
  'status' {
    Assert-Docker
    if (Test-Path $Generated) { Invoke-Compose @('ps') }
    Invoke-Supabase @('status')
  }
  'logs' {
    Assert-Docker
    $logArgs = @('logs', '-f', '--tail', '200')
    if ($Service) { $logArgs += $Service }
    Invoke-Compose $logArgs
  }
  'rebuild' {
    Assert-Docker
    Write-GeneratedEnv
    $buildArgs = @('up', '-d', '--build')
    if ($Service) { $buildArgs += $Service }
    Invoke-Compose $buildArgs
    if (Wait-Web) { Show-Addresses }
  }
  'accounts' {
    Assert-Docker
    $supabase = Get-SupabaseEnv
    $webDir = Join-Path $Root 'web'
    if (-not (Test-Path (Join-Path $webDir 'node_modules\@supabase\supabase-js'))) {
      Write-Step 'Instalando las dependencias de web (una vez)'
      Push-Location $webDir
      try { & npm ci; if ($LASTEXITCODE -ne 0) { throw 'npm ci falló en web.' } } finally { Pop-Location }
    }
    # The same script the project uses for its test accounts, pointed at the
    # local Supabase. With the workspace's .env (git-ignored, the QA logins)
    # it takes TEST_ACCOUNTS_PASSWORD from there; without it, it asks.
    # Variables already set here win over the file's.
    $env:NEXT_PUBLIC_SUPABASE_URL = 'http://127.0.0.1:54321'
    $env:SUPABASE_SERVICE_ROLE_KEY = $supabase['SERVICE_ROLE_KEY']
    $nodeArgs = @()
    $qaEnv = Join-Path $Root '.env'
    if ((Test-Path $qaEnv) -and (Read-EnvFile $qaEnv)['TEST_ACCOUNTS_PASSWORD']) {
      Write-Step 'Contraseña de las cuentas: TEST_ACCOUNTS_PASSWORD del .env del workspace'
      $nodeArgs += "--env-file=$qaEnv"
    }
    $nodeArgs += (Join-Path $webDir 'scripts\create-test-accounts.mjs')
    try {
      & node @nodeArgs
    } finally {
      Remove-Item Env:\SUPABASE_SERVICE_ROLE_KEY -ErrorAction SilentlyContinue
      Remove-Item Env:\NEXT_PUBLIC_SUPABASE_URL -ErrorAction SilentlyContinue
    }
  }
  'reset' {
    Assert-Docker
    $answer = Read-Host 'Esto borra TODOS los datos locales (clientes, solicitudes, cuentas) y recrea la base. Escribe "borrar" para seguir'
    if ($answer -ne 'borrar') { Write-Host 'Cancelado.'; return }
    Invoke-Supabase @('db', 'reset')
    # pg-boss lived in the database just wiped: the orchestrator recreates it on start.
    if (Test-Path $Generated) { Invoke-Compose @('restart', 'ai-orchestrator') }
    Write-Host 'Base recreada. Crea de nuevo las cuentas: .\qualifier.ps1 accounts'
  }
  'test' {
    Assert-Docker
    # Every file in db/supabase/tests/database opens a transaction and rolls
    # it back, so the local data is left as it was.
    Invoke-Supabase @('test', 'db')
  }
}
