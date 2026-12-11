#Requires -Version 5.1
<#
.SYNOPSIS
  昨日仓 PostgreSQL 原子备份模板（Windows 任务计划程序每日调用，兼容 PowerShell 5.1 / 7）。

.EXAMPLE
  pwsh -NoProfile -File scripts/db/backup-postgres.ps1 -BackupDir "D:\backup" -Keep 30 -WhatIf

.EXAMPLE
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "C:\Work\Waste-Recycling\scripts\db\backup-postgres.ps1" -BackupDir "D:\backup" -Keep 30
#>
[CmdletBinding(SupportsShouldProcess = $true, ConfirmImpact = 'Low')]
param(
  [string]$PgBinDir = 'C:\Program Files\PostgreSQL\16\bin',
  [string]$BackupDir = 'D:\backup',
  [ValidateRange(1, 3650)][int]$Keep = 30,
  [string]$EnvFile = '',
  [string]$Database = 'waste_recycling',
  [string]$DbHost = '127.0.0.1',
  [ValidateRange(1, 65535)][int]$Port = 5432,
  [string]$Username = 'waste',
  [string]$Password = ''
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

if ([string]::IsNullOrEmpty($EnvFile)) {
  $EnvFile = Join-Path $PSScriptRoot '..\..\.env'
}

function Write-Log([string]$Message) {
  Write-Output ("[{0}] {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Message)
}

function Resolve-PgDump {
  $candidates = @(
    (Join-Path $PgBinDir 'pg_dump.exe'),
    'C:\Work\application\PostgreSQL\16\bin\pg_dump.exe'
  )
  $cmd = Get-Command 'pg_dump.exe' -ErrorAction SilentlyContinue
  if ($null -ne $cmd) { $candidates += $cmd.Source }
  foreach ($path in $candidates) {
    if (Test-Path -LiteralPath $path -PathType Leaf) {
      return (Resolve-Path -LiteralPath $path).Path
    }
  }
  throw "未找到 pg_dump.exe，请通过 -PgBinDir 指定 PostgreSQL 16 bin 目录（已尝试: $($candidates -join '; ')）"
}

function Read-DotEnvValue([string]$Path, [string]$Key) {
  if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $null }
  foreach ($rawLine in (Get-Content -LiteralPath $Path -Encoding UTF8)) {
    $line = $rawLine.Trim()
    if ($line.Length -eq 0 -or $line.StartsWith('#')) { continue }
    $eq = $line.IndexOf('=')
    if ($eq -le 0) { continue }
    if ($line.Substring(0, $eq).Trim() -ne $Key) { continue }
    $value = $line.Substring($eq + 1).Trim()
    if ($value.Length -ge 2 -and (
      ($value.StartsWith('"') -and $value.EndsWith('"')) -or
      ($value.StartsWith("'") -and $value.EndsWith("'"))
    )) {
      $value = $value.Substring(1, $value.Length - 2)
    }
    return $value
  }
  return $null
}

function Test-CustomDumpHeader([string]$Path) {
  if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $false }
  $stream = [System.IO.File]::OpenRead($Path)
  try {
    if ($stream.Length -le 5) { return $false }
    $buf = New-Object byte[] 5
    $read = $stream.Read($buf, 0, 5)
    return ($read -eq 5 -and [System.Text.Encoding]::ASCII.GetString($buf) -ceq 'PGDMP')
  } finally {
    $stream.Dispose()
  }
}

$originalPgPassword = [System.Environment]::GetEnvironmentVariable('PGPASSWORD', 'Process')
try {
  $pgDump = Resolve-PgDump
  $url = Read-DotEnvValue -Path $EnvFile -Key 'DATABASE_URL'

  # 逐字段优先级：显式参数 > .env DATABASE_URL > 默认参数；密码为 显式参数 > 进程 PGPASSWORD > URL 密码
  if (-not [string]::IsNullOrWhiteSpace($url)) {
    $m = [regex]::Match($url, '^postgres(?:ql)?(?:\+[a-z0-9_]+)?://(?:([^:/@]+)(?::([^@]*))?@)?(\[[^\]]+\]|[^:/]+)(?::(\d+))?/([^?]+)')
    if (-not $m.Success) {
      throw ".env 中 DATABASE_URL 格式无法解析（已中止备份，绝不静默回退到默认实例）"
    }
    if (-not $PSBoundParameters.ContainsKey('Database')) { $Database = [System.Uri]::UnescapeDataString($m.Groups[5].Value) }
    if (-not $PSBoundParameters.ContainsKey('DbHost')) { $DbHost = $m.Groups[3].Value.Trim('[', ']') }
    if (-not $PSBoundParameters.ContainsKey('Port') -and $m.Groups[4].Success) { $Port = [int]$m.Groups[4].Value }
    if (-not $PSBoundParameters.ContainsKey('Username') -and $m.Groups[1].Success) { $Username = [System.Uri]::UnescapeDataString($m.Groups[1].Value) }
    if (-not $PSBoundParameters.ContainsKey('Password') -and [string]::IsNullOrEmpty($originalPgPassword) -and $m.Groups[2].Success) {
      $Password = [System.Uri]::UnescapeDataString($m.Groups[2].Value)
    }
  }

  if ([string]::IsNullOrEmpty($Password) -and -not [string]::IsNullOrEmpty($originalPgPassword)) {
    $Password = $originalPgPassword
  }
  if (-not [string]::IsNullOrEmpty($Password)) {
    $env:PGPASSWORD = $Password
  }

  $safeDb = $Database -replace '[^A-Za-z0-9_]', '_'
  # 精确匹配本脚本生成的时间戳文件名，避免 waste_*.dump 误配 waste_recycling_*.dump / waste_archive_*.dump
  $namePattern = '^{0}_\d{{8}}_\d{{6}}(?:_\d+)?\.dump$' -f ([regex]::Escape($safeDb))
  $resolvedBackup = $BackupDir
  if (Test-Path -LiteralPath $BackupDir -PathType Container) {
    $resolvedBackup = (Resolve-Path -LiteralPath $BackupDir).Path.TrimEnd('\')
  }

  if (-not $PSCmdlet.ShouldProcess("$resolvedBackup\$safeDb`_<timestamp>.dump", "pg_dump ($DbHost`:$Port/$Database)")) {
    Write-Log "WhatIf 预览：pg_dump=$pgDump host=$DbHost port=$Port db=$Database user=$Username dir=$resolvedBackup keep=$Keep（未执行备份或清理）"
    return
  }

  New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null
  $resolvedBackup = (Resolve-Path -LiteralPath $BackupDir).Path.TrimEnd('\')

  # 每次运行独占临时文件（含 PID），发布用 [IO.File]::Move 拒绝覆盖已有归档，杜绝同秒并发互相覆盖
  $finalPath = $null
  $tmpPath = $null
  $published = $false
  for ($attempt = 0; $attempt -lt 5 -and -not $published; $attempt++) {
    $stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
    $suffix = if ($attempt -eq 0) { '' } else { "_$attempt" }
    $candidate = Join-Path $resolvedBackup ("{0}_{1}{2}.dump" -f $safeDb, $stamp, $suffix)
    $candidateTmp = "$candidate.$PID.tmp"
    if ((Test-Path -LiteralPath $candidate) -or (Test-Path -LiteralPath $candidateTmp)) { continue }

    Write-Log "开始备份 $Database ($DbHost`:$Port) -> $candidate"
    try {
      & $pgDump --no-password -h $DbHost -p $Port -U $Username -F c -f $candidateTmp $Database
      $dumpRc = $LASTEXITCODE
      if ($dumpRc -ne 0) {
        throw "pg_dump 退出码 $dumpRc（若是密码错误请检查 .env DATABASE_URL、-Password、PGPASSWORD 或 pgpass.conf）"
      }
      if (-not (Test-CustomDumpHeader $candidateTmp)) {
        throw "备份产物校验失败：文件不存在、为空或缺少 PGDMP 魔数（可能是截断或错误页）"
      }
      try {
        [System.IO.File]::Move($candidateTmp, $candidate)
        $finalPath = $candidate
        $published = $true
      } catch [System.IO.IOException] {
        Write-Log "目标归档已存在（同秒并发），重试新文件名"
      }
    } finally {
      Remove-Item -LiteralPath $candidateTmp -Force -ErrorAction SilentlyContinue
    }
  }
  if (-not $published) {
    throw "连续多次文件名冲突，未能发布备份归档"
  }

  $sizeMb = [math]::Round((Get-Item -LiteralPath $finalPath).Length / 1MB, 2)
  Write-Log ("备份完成：{0} ({1} MB)" -f $finalPath, $sizeMb)

  # 保留策略：仅清理 $BackupDir 直接子文件中精确匹配本库时间戳命名的超期归档，绝不触碰其他库或无关文件/子目录
  $expired = @(
    Get-ChildItem -LiteralPath $resolvedBackup -File |
      Where-Object { $_.Name -match $namePattern } |
      Sort-Object -Property LastWriteTime -Descending |
      Select-Object -Skip $Keep
  )
  $deleted = 0
  foreach ($item in $expired) {
    if ($item.DirectoryName.TrimEnd('\') -ieq $resolvedBackup -and $item.Name -match $namePattern) {
      if ($PSCmdlet.ShouldProcess($item.FullName, 'Delete expired backup')) {
        Remove-Item -LiteralPath $item.FullName -Force
        $deleted++
        Write-Log "已清理超期备份：$($item.Name)"
      }
    }
  }
  Write-Log "备份任务成功（保留最近 $Keep 份，本次清理 $deleted 份）"
} catch {
  Write-Error ("备份失败：{0}" -f $_.Exception.Message)
  exit 1
} finally {
  [System.Environment]::SetEnvironmentVariable('PGPASSWORD', $originalPgPassword, 'Process')
}
