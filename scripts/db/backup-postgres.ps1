#Requires -Version 5.1
<#
.SYNOPSIS
  仓笑 PostgreSQL 原子备份模板（Windows 任务计划程序每日调用，兼容 PowerShell 5.1 / 7）。

.EXAMPLE
  pwsh -NoProfile -File scripts/db/backup-postgres.ps1 -BackupDir "C:\Work\backups\waste-recycling" -Keep 30 -DeploymentId development -WhatIf

.EXAMPLE
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "C:\Work\Waste-Recycling\scripts\db\backup-postgres.ps1" -BackupDir "C:\Work\backups\waste-recycling" -Keep 30 -DeploymentId development
#>
[CmdletBinding(SupportsShouldProcess = $true, ConfirmImpact = 'Low')]
param(
  [string]$PgBinDir = 'C:\Program Files\PostgreSQL\16\bin',
  [string]$BackupDir = 'C:\Work\backups\waste-recycling',
  [ValidateRange(1, 3650)][int]$Keep = 30,
  [string]$EnvFile = '',
  [string]$Database = 'waste_recycling',
  [string]$DeploymentId = 'development',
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

function Get-StableHash([string]$Text) {
  $algorithm = [System.Security.Cryptography.SHA256]::Create()
  try {
    $bytes = [System.Text.Encoding]::UTF8.GetBytes($Text)
    $hash = $algorithm.ComputeHash($bytes)
    return ([System.BitConverter]::ToString($hash).Replace('-', '').Substring(0, 16).ToLowerInvariant())
  } finally {
    $algorithm.Dispose()
  }
}

function Enter-BackupLock([string]$Path) {
  $deadline = [DateTime]::UtcNow.AddMinutes(20)
  while ($true) {
    try {
      return [System.IO.File]::Open($Path, [System.IO.FileMode]::OpenOrCreate, [System.IO.FileAccess]::ReadWrite, [System.IO.FileShare]::None)
    } catch [System.IO.IOException] {
      if (($_.Exception.HResult -band 0xFFFF) -ne 32) { throw }
      if ([DateTime]::UtcNow -ge $deadline) {
        throw "等待同一部署/数据库的备份锁超过 20 分钟：$Path"
      }
      Start-Sleep -Milliseconds 250
    }
  }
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

function Test-Sha256Match([string]$Actual, [string]$Expected) {
  return ($Actual -ieq $Expected)
}

function Get-OpenStreamSha256([System.IO.Stream]$Stream) {
  $Stream.Position = 0
  $sha = [System.Security.Cryptography.SHA256]::Create()
  try { return ([System.BitConverter]::ToString($sha.ComputeHash($Stream))).Replace('-', '') } finally { $sha.Dispose() }
}

function Test-VerifiedDumpArtifact([string]$Path, [long]$ExpectedLength, [string]$ExpectedSha256) {
  try {
    if (-not (Test-CustomDumpHeader $Path)) { return $false }
    if ((Get-Item -LiteralPath $Path -Force -ErrorAction Stop).Length -ne $ExpectedLength) { return $false }
    $actualHash = (Get-FileHash -LiteralPath $Path -Algorithm SHA256 -ErrorAction Stop).Hash
    return (Test-Sha256Match -Actual $actualHash -Expected $ExpectedSha256)
  } catch {
    return $false
  }
}

# 隔离坏档到唯一 GUID 非覆盖路径：不删除证据、不匹配正式轮换名；前缀截断防 PS 5.1 Move-Item 超 260 字符 MAX_PATH。
function Move-BackupToQuarantine([string]$TargetPath, [string]$SafeDb) {
  $shortDbPrefix = $SafeDb.Substring(0, [Math]::Min(20, $SafeDb.Length))
  $quarantinePath = Join-Path (Split-Path -Parent $TargetPath) ("{0}.dump.{1}.quarantine" -f $shortDbPrefix, [guid]::NewGuid().ToString('N'))
  Move-Item -LiteralPath $TargetPath -Destination $quarantinePath -ErrorAction Stop -WhatIf:$false
  return $quarantinePath
}

function Write-QuarantinePendingMarker([string]$TargetPath) {
  # 隔离 Move 被外部 FileShare.None 锁阻断时落持久标记：后续轮次在移走坏档前拒绝淘汰历史，保护旧档配额。
  [System.IO.File]::WriteAllText("$TargetPath.quarantine-pending", $TargetPath, [System.Text.UTF8Encoding]::new($false))
}

function Read-SharedOutput([string]$Path) {
  $stream = [System.IO.FileStream]::new(
    $Path, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read,
    ([System.IO.FileShare]::ReadWrite -bor [System.IO.FileShare]::Delete)
  )
  try {
    # Freeze the initial length: a descendant still writing cannot extend this read.
    $initialLength = $stream.Length
    $readLength = [int][Math]::Min($initialLength, 1MB)
    $buffer = New-Object byte[] $readLength
    $offset = 0
    while ($offset -lt $readLength) {
      $read = $stream.Read($buffer, $offset, $readLength - $offset)
      if ($read -le 0) { break }
      $offset += $read
    }
    $text = [System.Text.Encoding]::UTF8.GetString($buffer, 0, $offset)
    if ($initialLength -gt 1MB) { $text += "`n[诊断输出已截断：仅保留初始内容的前 1 MiB]" }
    return $text
  } finally {
    $stream.Dispose()
  }
}

function Invoke-NativeProcessWithTimeout {
  param(
    [Parameter(Mandatory = $true)][string]$FilePath,
    [Parameter(Mandatory = $true)][string[]]$ArgumentList,
    [Parameter(Mandatory = $true)][int]$TimeoutSeconds
  )
  # Files have no pipe EOF wait, even if a descendant inherits the output handles.
  $stdoutPath = $null
  $stderrPath = $null
  $nativeProcess = $null
  $started = $false
  $timedOut = $false
  $operationError = $null
  $localCleanupError = $null
  try {
    $stdoutPath = [System.IO.Path]::GetTempFileName()
    $stderrPath = [System.IO.Path]::GetTempFileName()
    try {
      $outerWhatIf = $WhatIfPreference
      try {
        $WhatIfPreference = $false
        $nativeProcess = Start-Process -FilePath $FilePath -ArgumentList $ArgumentList `
          -RedirectStandardOutput $stdoutPath -RedirectStandardError $stderrPath `
          -PassThru -WindowStyle Hidden
      } finally {
        $WhatIfPreference = $outerWhatIf
      }
      $started = $true
      # Open the handle while running: Windows PowerShell 5.1 otherwise loses ExitCode.
      $processHandle = $nativeProcess.Handle
      if (-not $nativeProcess.WaitForExit($TimeoutSeconds * 1000)) {
        $timedOut = $true
        Stop-Process -Id $nativeProcess.Id -Force -ErrorAction Stop -WhatIf:$false
        if (-not $nativeProcess.WaitForExit(10000)) {
          throw "外部进程超时且强制结束后仍未退出：$FilePath"
        }
      }
      $exitCode = $nativeProcess.ExitCode
      $stdout = Read-SharedOutput $stdoutPath
      $stderr = Read-SharedOutput $stderrPath
      if ($timedOut) {
        throw "外部进程超过 $TimeoutSeconds 秒总期限，已强制回收：$FilePath；stderr=$stderr"
      }
      return [pscustomobject]@{
        ExitCode = $exitCode
        Stdout = $stdout
        Stderr = $stderr
        StdoutLines = @($stdout -split "\r?\n" | Where-Object { -not [string]::IsNullOrWhiteSpace($_) })
      }
    } catch {
      $operationError = $_.Exception.Message
      if (-not $operationError.Contains($FilePath)) {
        $operationError = "外部进程 $FilePath 失败：$operationError"
      }
      throw $operationError
    }
  } finally {
    if ($started -and -not $nativeProcess.HasExited) {
      try {
        Stop-Process -Id $nativeProcess.Id -Force -ErrorAction Stop -WhatIf:$false
        if (-not $nativeProcess.WaitForExit(10000)) {
          throw '本地进程在强制结束后仍未退出'
        }
      } catch {
        $localCleanupError = $_.Exception.Message
      }
    }
    if ($null -ne $nativeProcess) { $nativeProcess.Dispose() }
    foreach ($path in @($stdoutPath, $stderrPath)) {
      if ([string]::IsNullOrEmpty($path)) { continue }
      try {
        Remove-Item -LiteralPath $path -Force -ErrorAction Stop -WhatIf:$false
      } catch {
        $deleteError = "临时输出文件删除失败 ${path}: $($_.Exception.Message)"
        $localCleanupError = if ([string]::IsNullOrEmpty($localCleanupError)) { $deleteError } else { "$localCleanupError；$deleteError" }
      }
    }
    if (-not [string]::IsNullOrEmpty($localCleanupError)) {
      throw "外部进程失败：$operationError；本地回收失败：$localCleanupError"
    }
  }
}

$originalPgPassword = [System.Environment]::GetEnvironmentVariable('PGPASSWORD', 'Process')
$isolatedEnvNames = @('PGHOSTADDR', 'PGSERVICE', 'PGSERVICEFILE', 'PGCONNECT_TIMEOUT', 'PGOPTIONS', 'PGAPPNAME')
$snapshotProcess = $null
$snapshotApplicationName = ''
$systemIdentifier = ''
$snapshotBackendPid = 0
$serverAddress = ''
$serverPort = 0
$backupLock = $null
$snapshotTempFiles = @()
$primaryError = $null
$cleanupError = $null
$artifactCleanupError = $null
$snapshotFileCleanupError = $null
$deleted = 0
$finalPath = $null
$stagingPath = $null
$candidateStaged = $false
$dryRun = $false
$finalStream = $null
$finalLength = 0
$finalSha256 = ''
$originalConnectionEnv = @{}
foreach ($name in $isolatedEnvNames) {
  $originalConnectionEnv[$name] = [System.Environment]::GetEnvironmentVariable($name, 'Process')
}
try {
  # 显式命令行连接字段之外，清除可重定向目标或会话参数的继承环境。
  foreach ($name in $isolatedEnvNames) {
    [System.Environment]::SetEnvironmentVariable($name, $null, 'Process')
    Remove-Item -LiteralPath ("Env:\{0}" -f $name) -Force -ErrorAction SilentlyContinue -WhatIf:$false
  }
  $env:PGCONNECT_TIMEOUT = '10'
  $env:PGOPTIONS = '-c statement_timeout=30000 -c lock_timeout=10000'
  $pgDump = Resolve-PgDump
  $pgRestore = Join-Path (Split-Path -Parent $pgDump) 'pg_restore.exe'
  if (-not (Test-Path -LiteralPath $pgRestore -PathType Leaf)) { throw "未找到与 pg_dump 同目录的 pg_restore.exe：$pgRestore" }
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

  # positional dbname also accepts libpq conninfo/URIs; only a plain database name is allowed.
  if ($Database -notmatch '^[A-Za-z0-9_.$][A-Za-z0-9_.$-]*$') {
    throw "invalid_database_name：数据库名格式无效，禁止连接字符串、URI、空白或引号"
  }

  if ([string]::IsNullOrEmpty($Password) -and -not [string]::IsNullOrEmpty($originalPgPassword)) {
    $Password = $originalPgPassword
  }
  if (-not [string]::IsNullOrEmpty($Password)) {
    $env:PGPASSWORD = $Password
  }

  $psql = Join-Path (Split-Path -Path $pgDump -Parent) 'psql.exe'
  if (-not (Test-Path -LiteralPath $psql -PathType Leaf)) {
    throw "未找到与 pg_dump 同目录的 psql.exe，无法核验实际 PostgreSQL 实例身份"
  }
  # 同一备份根、部署标识和数据库共享保留域；从快照取得到保留清理全程串行。
  # WhatIf 仍需真实锁与只读快照，才能预演并验证完整清理路径。
  $outerLockWhatIf = $WhatIfPreference
  try {
    $WhatIfPreference = $false
    New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null
    $resolvedBackupRoot = (Resolve-Path -LiteralPath $BackupDir).Path.TrimEnd('\')
    $lockKey = "deployment:$DeploymentId|database:$Database"
    $lockPath = Join-Path $resolvedBackupRoot (".backup-{0}.lock" -f (Get-StableHash -Text $lockKey))
    $backupLock = Enter-BackupLock -Path $lockPath
  } finally {
    $WhatIfPreference = $outerLockWhatIf
  }

  # Keep a read-only exported snapshot alive until pg_dump finishes. The snapshot can
  # only be imported by the same database cluster, binding archive identity to the dump.
  $snapshotSql = [System.IO.Path]::GetTempFileName()
  $snapshotTempFiles += $snapshotSql
  $snapshotOut = [System.IO.Path]::GetTempFileName()
  $snapshotTempFiles += $snapshotOut
  $snapshotErr = [System.IO.Path]::GetTempFileName()
  $snapshotTempFiles += $snapshotErr
  [System.IO.File]::WriteAllText(
    $snapshotSql,
    "BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;`nSELECT system_identifier,pg_backend_pid(),inet_server_addr(),inet_server_port(),pg_export_snapshot() FROM pg_control_system();`nSELECT pg_sleep(86400);`nROLLBACK;`n",
    [System.Text.Encoding]::ASCII
  )
  $quoteArg = { param([string]$Value) '"' + $Value.Replace('"', '\"') + '"' }
  $snapshotArgs = @(
    '--no-password', '-X', '-h', (& $quoteArg $DbHost), '-p', "$Port",
    '-U', (& $quoteArg $Username), '-d', (& $quoteArg $Database), '-At',
    '-f', (& $quoteArg $snapshotSql)
  )
  $dumpOptions = $env:PGOPTIONS
  $outerWhatIf = $WhatIfPreference
  $snapshotApplicationName = 'waste-recycling-backup-' + [guid]::NewGuid().ToString('N')
  try {
    # Server-side timeout is a finite fallback; finally explicitly cancels and verifies this backend.
    # 快照服务端兜底期限须大于 pg_dump(900s) + pg_restore(900s) + 哈希/排队余量，避免两者各自成功但快照先超时。
    $env:PGOPTIONS = '-c statement_timeout=3600000 -c lock_timeout=10000 -c idle_in_transaction_session_timeout=3600000'
    $env:PGAPPNAME = $snapshotApplicationName
    # PS 5.1 Start-Process has no -WhatIf parameter; isolate preference only for this read-only session.
    $WhatIfPreference = $false
    $snapshotProcess = Start-Process -FilePath $psql -ArgumentList $snapshotArgs `
      -RedirectStandardOutput $snapshotOut -RedirectStandardError $snapshotErr -PassThru -WindowStyle Hidden
  } finally {
    $env:PGOPTIONS = $dumpOptions
    Remove-Item -LiteralPath 'Env:\PGAPPNAME' -Force -ErrorAction SilentlyContinue -WhatIf:$false
    $WhatIfPreference = $outerWhatIf
  }
  $identityRow = $null
  $identityDeadline = [DateTime]::UtcNow.AddSeconds(15)
  do {
    if ($snapshotProcess.HasExited) {
      throw "psql 快照身份会话提前退出（代码 $($snapshotProcess.ExitCode)），已中止备份与清理"
    }
    $identityRows = @(
      (Read-SharedOutput $snapshotOut) -split "\r?\n" |
        Where-Object { $_ -match '^(\d+)\|(\d+)\|([0-9A-Fa-f:.]+)\|(\d+)\|([0-9A-Fa-f]+(?:-[0-9A-Fa-f]+)+)$' }
    )
    if ($identityRows.Count -gt 1) {
      throw 'psql 快照身份会话返回多条有效身份，已中止备份与清理'
    }
    if ($identityRows.Count -eq 1) {
      $identityRow = $identityRows[0]
      break
    }
    if ([DateTime]::UtcNow -ge $identityDeadline) {
      $stdoutDiagnostic = ((Read-SharedOutput $snapshotOut) -split "\r?\n") -join ' | '
      $stderrDiagnostic = ((Read-SharedOutput $snapshotErr) -split "\r?\n") -join ' | '
      throw "psql 快照身份会话 15 秒内未返回唯一 system_identifier/snapshot（PID $($snapshotProcess.Id)），已中止备份与清理；stdout=$stdoutDiagnostic；stderr=$stderrDiagnostic"
    }
    Start-Sleep -Milliseconds 100
  } while ($true)
  if ($identityRow -notmatch '^(\d+)\|(\d+)\|([0-9A-Fa-f:.]+)\|(\d+)\|([0-9A-Fa-f]+(?:-[0-9A-Fa-f]+)+)$') {
    throw 'psql 快照身份格式无效，已中止备份与清理'
  }
  $systemIdentifier = $Matches[1]
  $snapshotBackendPid = [int]$Matches[2]
  $serverAddress = $Matches[3]
  $serverPort = [int]$Matches[4]
  $snapshotId = $Matches[5]
  $parsedAddress = $null
  if (-not [System.Net.IPAddress]::TryParse($serverAddress, [ref]$parsedAddress)) {
    throw "快照会话未返回数字服务器地址：$serverAddress"
  }

  # 部署标识隔离物理克隆的相同 system_identifier；实际集群标识与库名摘要仍保留。
  $safeDeployment = $DeploymentId -replace '[^A-Za-z0-9_.-]', '_'
  $deploymentHash = Get-StableHash -Text ("deployment:" + $DeploymentId)
  $archiveDir = Join-Path $BackupDir ("pg_{0}_{1}_{2}" -f $systemIdentifier, $safeDeployment, $deploymentHash)
  $safeDbBase = $Database -replace '[^A-Za-z0-9_]', '_'
  $dbHash = Get-StableHash -Text ("database:" + $Database)
  $safeDb = "{0}_{1}" -f $safeDbBase, $dbHash
  $namePattern = '^{0}_\d{{8}}_\d{{6}}(?:_\d+)?\.dump$' -f ([regex]::Escape($safeDb))
  $resolvedBackup = $archiveDir
  if (Test-Path -LiteralPath $archiveDir -PathType Container) {
    $resolvedBackup = (Resolve-Path -LiteralPath $archiveDir).Path.TrimEnd('\')
  }

  if (-not $PSCmdlet.ShouldProcess("$resolvedBackup\$safeDb`_<timestamp>.dump", "pg_dump ($DbHost`:$Port/$Database)")) {
    $dryRun = $true
    Write-Log "WhatIf 预览：pg_dump=$pgDump host=$DbHost port=$Port db=$Database user=$Username instance=$systemIdentifier deployment=$DeploymentId dir=$resolvedBackup keep=$Keep（未执行备份或轮换）"
    return
  }

  New-Item -ItemType Directory -Force -Path $archiveDir | Out-Null
  $resolvedBackup = (Resolve-Path -LiteralPath $archiveDir).Path.TrimEnd('\')

  if (-not $dryRun) {
    # 锁内先清账上一轮隔离失败的坏档：仍被外部独占锁锁住则中止本轮，绝不进入历史淘汰挤掉旧档。
    foreach ($pendingMarker in @(Get-ChildItem -LiteralPath $resolvedBackup -Filter '*.dump.quarantine-pending' -File)) {
      $pendingBadPath = $pendingMarker.FullName.Substring(0, $pendingMarker.FullName.Length - '.quarantine-pending'.Length)
      $pendingLeaf = Split-Path -Leaf $pendingBadPath
      $pendingParent = Split-Path -Parent $pendingBadPath
      if ($pendingParent.TrimEnd('\') -ine $resolvedBackup -or $pendingLeaf -notmatch $namePattern) {
        throw "quarantine_pending_marker_invalid：隔离待处理标记指向路径非法，拒绝本轮备份轮换：$($pendingMarker.FullName)"
      }
      if (Test-Path -LiteralPath $pendingBadPath -PathType Leaf) {
        try {
          $null = Move-BackupToQuarantine -TargetPath $pendingBadPath -SafeDb $safeDb
        } catch {
          throw "quarantine_pending_still_locked：上一轮隔离失败的坏档仍被锁定无法移出正式命名，拒绝淘汰历史归档：$pendingBadPath（$($_.Exception.Message)）"
        }
      }
      Remove-Item -LiteralPath $pendingMarker.FullName -Force -ErrorAction Stop -WhatIf:$false
    }
  }

  # 候选档先写入 .candidate 暂存命名空间；通过完整解码与快照清理全部成功前绝不进入正式 .dump 轮换集合。
  for ($attempt = 0; $attempt -lt 5 -and -not $candidateStaged; $attempt++) {
    $stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
    $suffix = if ($attempt -eq 0) { '' } else { "_$attempt" }
    $candidate = Join-Path $resolvedBackup ("{0}_{1}{2}.dump" -f $safeDb, $stamp, $suffix)
    $stagingCandidate = "$candidate.candidate"
    $candidateTmp = "$candidate.$PID.tmp"
    if ((Test-Path -LiteralPath $candidate) -or (Test-Path -LiteralPath $candidateTmp) -or (Test-Path -LiteralPath $stagingCandidate)) { continue }

    Write-Log "开始备份 $Database ($serverAddress`:$serverPort) -> $candidate"
    try {
      $dumpArgs = @(
        '--no-password', '-h', (& $quoteArg $serverAddress), '-p', "$serverPort",
        '-U', (& $quoteArg $Username), '--snapshot', $snapshotId,
        '-F', 'c', '-f', (& $quoteArg $candidateTmp), ("--dbname={0}" -f (& $quoteArg $Database))
      )
      $dumpResult = Invoke-NativeProcessWithTimeout -FilePath $pgDump -ArgumentList $dumpArgs -TimeoutSeconds 900
      if ($dumpResult.ExitCode -ne 0) {
        throw "pg_dump 退出码 $($dumpResult.ExitCode)（若是密码错误请检查 .env DATABASE_URL、-Password、PGPASSWORD 或 pgpass.conf）；stderr=$($dumpResult.Stderr)"
      }
      if (-not (Test-CustomDumpHeader $candidateTmp)) {
        throw "备份产物校验失败：文件不存在、为空或缺少 PGDMP 魔数（可能是截断或错误页）"
      }
      # 持禁止写入/删除的共享读句柄贯穿全解码与前后两次哈希，确保解码与冻结的是同一份不可变内容。
      $hashStream = [System.IO.File]::Open($candidateTmp, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read, [System.IO.FileShare]::Read)
      try {
        $finalLength = $hashStream.Length
        $finalSha256 = Get-OpenStreamSha256 -Stream $hashStream
        $restoreResult = Invoke-NativeProcessWithTimeout -FilePath $pgRestore -ArgumentList @('-f', 'NUL', (& $quoteArg $candidateTmp)) -TimeoutSeconds 900
        if ($restoreResult.ExitCode -ne 0) {
          throw "备份产物校验失败：pg_restore 完整解码验证失败（退出码 $($restoreResult.ExitCode)）；stderr=$($restoreResult.Stderr)"
        }
        $postDecodeSha256 = Get-OpenStreamSha256 -Stream $hashStream
        if ($hashStream.Length -ne $finalLength -or -not (Test-Sha256Match -Actual $postDecodeSha256 -Expected $finalSha256)) {
          throw "备份产物校验失败：解码前后文件长度或 SHA-256 不一致，拒绝冻结变动窗口内的候选档"
        }
      } finally {
        $hashStream.Dispose()
      }
      try {
        [System.IO.File]::Move($candidateTmp, $stagingCandidate)
        $stagingPath = $stagingCandidate
        $finalPath = $candidate
        $candidateStaged = $true
      } catch [System.IO.IOException] {
        Write-Log "目标归档已存在（同秒并发），重试新文件名"
      }
    } finally {
      if (Test-Path -LiteralPath $candidateTmp) {
        try {
          Remove-Item -LiteralPath $candidateTmp -Force -ErrorAction Stop
        } catch {
          $deleteError = "失败 dump 临时文件删除失败 ${candidateTmp}: $($_.Exception.Message)"
          $artifactCleanupError = if ([string]::IsNullOrEmpty($artifactCleanupError)) { $deleteError } else { "$artifactCleanupError；$deleteError" }
        }
      }
    }
  }
  if (-not $candidateStaged) {
    throw "连续多次文件名冲突，未能暂存备份归档"
  }

  $sizeMb = [math]::Round((Get-Item -LiteralPath $stagingPath).Length / 1MB, 2)
  Write-Log ("候选备份已暂存并通过完整解码：{0} ({1} MB)" -f $stagingPath, $sizeMb)

  Write-Log '正在核验 PostgreSQL 快照后端已退出；全部清理核验与完整性复核通过后才原子发布到正式轮换目录'
} catch {
  $primaryError = $_.Exception.Message
} finally {
  try {
    if ($null -ne $snapshotProcess) {
      $serverCleanupError = $null
      $localCleanupError = $null
      $controlArgs = @()
      try {
        if ([string]::IsNullOrEmpty($snapshotApplicationName) -or $snapshotBackendPid -le 0 -or [string]::IsNullOrEmpty($serverAddress)) {
          throw '缺少唯一 application_name、backend PID 或冻结端点，无法证明快照后端身份'
        }
        $controlArgs = @(
          '--no-password', '-X', '-h', (& $quoteArg $serverAddress), '-p', "$serverPort",
          '-U', (& $quoteArg $Username), '-d', (& $quoteArg $Database), '-At'
        )
        $cancelSql = "SELECT system_identifier,pg_cancel_backend(pid) FROM pg_control_system(),pg_stat_activity WHERE system_identifier='$systemIdentifier' AND host(inet_server_addr())='$serverAddress' AND inet_server_port()=$serverPort AND pid=$snapshotBackendPid AND application_name='$snapshotApplicationName'"
        $cancelResult = Invoke-NativeProcessWithTimeout -FilePath $psql -ArgumentList ($controlArgs + @('-c', (& $quoteArg $cancelSql))) -TimeoutSeconds 20
        if ($cancelResult.ExitCode -ne 0) {
          throw "pg_cancel_backend 调用失败（代码 $($cancelResult.ExitCode)）；stderr=$($cancelResult.Stderr)"
        }
        $cancelRows = @($cancelResult.StdoutLines | ForEach-Object { $_.Trim() } | Where-Object { $_ })
        if ($cancelRows.Count -ne 1 -or $cancelRows[0] -cne "$systemIdentifier|t") {
          throw "cancel_receipt_unconfirmed：快照后端取消回执不是原实例/原 PID 的唯一 t：$($cancelRows -join ',')"
        }
      } catch {
        $serverCleanupError = $_.Exception.Message
      }

      # 服务端取消失败不得跳过本地客户端回收；两类错误分别保留。
      try {
        if (-not $snapshotProcess.WaitForExit(10000)) {
          Stop-Process -Id $snapshotProcess.Id -Force -ErrorAction Stop -WhatIf:$false
        }
        if (-not $snapshotProcess.WaitForExit(10000)) {
          throw '本地 psql 客户端在服务端取消和强制结束后仍未退出'
        }
      } catch {
        $localCleanupError = $_.Exception.Message
      } finally {
        $snapshotProcess.Dispose()
      }

      try {
        if ($controlArgs.Count -eq 0) {
          throw '缺少冻结端点，无法执行快照后端消失核验'
        }
        $backendGone = $false
        $backendDeadline = [DateTime]::UtcNow.AddSeconds(15)
        $backendSql = "SELECT system_identifier,(SELECT count(*) FROM pg_stat_activity WHERE pid=$snapshotBackendPid AND application_name='$snapshotApplicationName') FROM pg_control_system() WHERE system_identifier='$systemIdentifier' AND host(inet_server_addr())='$serverAddress' AND inet_server_port()=$serverPort"
        do {
          $backendResult = Invoke-NativeProcessWithTimeout -FilePath $psql -ArgumentList ($controlArgs + @('-c', (& $quoteArg $backendSql))) -TimeoutSeconds 20
          if ($backendResult.ExitCode -ne 0) {
            throw "快照后端存在性核验失败（代码 $($backendResult.ExitCode)）；stderr=$($backendResult.Stderr)"
          }
          $backendRows = @($backendResult.StdoutLines | ForEach-Object { $_.Trim() } | Where-Object { $_ })
          if ($backendRows.Count -eq 1 -and $backendRows[0] -ceq "$systemIdentifier|0") {
            $backendGone = $true
            break
          }
          if ($backendRows.Count -ne 1 -or $backendRows[0] -cne "$systemIdentifier|1") {
            throw "backend_gone_receipt_unconfirmed：快照后端消失回执不是原实例的 0/1：$($backendRows -join ',')"
          }
          Start-Sleep -Milliseconds 100
        } while ([DateTime]::UtcNow -lt $backendDeadline)
        if (-not $backendGone) {
          throw "PostgreSQL 原实例 $systemIdentifier 的快照后端 PID $snapshotBackendPid 在 15 秒后仍存在，或实例身份已变化"
        }
      } catch {
        $goneError = $_.Exception.Message
        $serverCleanupError = if ([string]::IsNullOrEmpty($serverCleanupError)) { $goneError } else { "$serverCleanupError；$goneError" }
      }
      if (-not [string]::IsNullOrEmpty($serverCleanupError) -or -not [string]::IsNullOrEmpty($localCleanupError)) {
        $cleanupError = "快照清理失败：server=$serverCleanupError；local=$localCleanupError"
      }
    }
  } finally {
    foreach ($path in $snapshotTempFiles) {
      if (Test-Path -LiteralPath $path) {
        try {
          Remove-Item -LiteralPath $path -Force -ErrorAction Stop -WhatIf:$false
        } catch {
          $deleteError = "snapshot_temp_file_delete_failed：快照临时文件删除失败 ${path}: $($_.Exception.Message)"
          $snapshotFileCleanupError = if ([string]::IsNullOrEmpty($snapshotFileCleanupError)) { $deleteError } else { "$snapshotFileCleanupError；$deleteError" }
        }
      }
    }
    foreach ($name in $isolatedEnvNames) {
      if ($null -eq $originalConnectionEnv[$name]) {
        Remove-Item -LiteralPath ("Env:\{0}" -f $name) -Force -ErrorAction SilentlyContinue -WhatIf:$false
      } else {
        Set-Item -LiteralPath ("Env:\{0}" -f $name) -Value $originalConnectionEnv[$name] -WhatIf:$false
      }
    }
    [System.Environment]::SetEnvironmentVariable('PGPASSWORD', $originalPgPassword, 'Process')
    $hasErrors = -not [string]::IsNullOrEmpty($primaryError) -or -not [string]::IsNullOrEmpty($cleanupError) -or -not [string]::IsNullOrEmpty($artifactCleanupError) -or -not [string]::IsNullOrEmpty($snapshotFileCleanupError)
    $publishedFinal = $false
    $retentionError = ''
    $publishPrimaryError = $null
    try {
      if ($hasErrors) {
        throw "备份失败：primary=$primaryError；cleanup=$cleanupError；artifact=$artifactCleanupError；snapshot_files=$snapshotFileCleanupError"
      }
      if (-not $dryRun) {
        # 只有快照清理全部成功、且候选档长度+SHA-256+PGDMP 复核通过的归档才原子发布到正式 .dump 命名空间。
        if (-not $candidateStaged -or -not (Test-VerifiedDumpArtifact -Path $stagingPath -ExpectedLength $finalLength -ExpectedSha256 $finalSha256)) {
          throw "final_artifact_invalid_before_retention：历史淘汰前本轮候选备份不存在、长度变化或 SHA-256 不符，未进入正式轮换：$stagingPath"
        }
        Move-Item -LiteralPath $stagingPath -Destination $finalPath -ErrorAction Stop -WhatIf:$false
        $publishedFinal = $true
        # 发布后立刻持禁止写入/删除的句柄：删历史前先从句柄复核长度+SHA-256，历史淘汰全程持有并在终检后释放，
        # 杜绝 Keep=1 下新档在发布后被截断、旧档已删导致零恢复点的窗口。
        # Move 到首次复核（含 File.Open）失败时：坏档绝不留在正式轮换占位（防 Keep=2 下下一轮挤掉好旧档），隔离后报错且不删旧档。
        try {
          $finalStream = [System.IO.File]::Open($finalPath, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read, [System.IO.FileShare]::Read)
          $preRetSha = Get-OpenStreamSha256 -Stream $finalStream
          if ($finalStream.Length -ne $finalLength -or -not (Test-Sha256Match -Actual $preRetSha -Expected $finalSha256)) {
            throw "发布后历史删除前正式档长度或 SHA-256 不符：$finalPath"
          }
        } catch {
          $preRetError = $_.Exception.Message
          if ($null -ne $finalStream) {
            $finalStream.Dispose()
            $finalStream = $null
          }
          $preQuarantinePath = $null
          try {
            $preQuarantinePath = Move-BackupToQuarantine -TargetPath $finalPath -SafeDb $safeDb
          } catch {
            Write-QuarantinePendingMarker -TargetPath $finalPath
            $preQuarantinePath = "隔离暂被阻断，已写入持久待处理标记 $finalPath.quarantine-pending（后续轮次移走前拒绝淘汰历史）：$($_.Exception.Message)"
          }
          throw "final_artifact_invalid_before_retention：发布后历史删除前正式档校验未通过且未删除任何历史归档，坏档隔离位置：$preQuarantinePath（原始原因：$preRetError）"
        }

        # 单份历史档删除失败不能跳过其余删除与新档终检；汇总错误后如实报错，绝不删除已验证有效的新档。
        $expired = @(
          Get-ChildItem -LiteralPath $resolvedBackup -File |
            Where-Object { $_.Name -match $namePattern -and $_.FullName -ine $finalPath } |
            Sort-Object -Property LastWriteTime -Descending |
            Select-Object -Skip ($Keep - 1)
        )
        foreach ($item in $expired) {
          if ($item.DirectoryName.TrimEnd('\') -ieq $resolvedBackup -and $item.Name -match $namePattern) {
            if ($PSCmdlet.ShouldProcess($item.FullName, 'Delete expired backup')) {
              try {
                Remove-Item -LiteralPath $item.FullName -Force -ErrorAction Stop -WhatIf:$false
                $deleted++
                Write-Log "已清理超期备份：$($item.Name)"
              } catch {
                $deleteItemError = $_.Exception.Message
                $retentionError = if ([string]::IsNullOrEmpty($retentionError)) { "$($item.Name): $deleteItemError" } else { "$retentionError；$($item.Name): $deleteItemError" }
              }
            }
          }
        }

        # 同一持有句柄终检新档；读取异常或复核不符都释放句柄后隔离（隔离被锁阻断则落持久标记），不覆盖历史隔离证据。
        try {
          $postRetLength = $finalStream.Length
          $postRetSha = Get-OpenStreamSha256 -Stream $finalStream
          if ($postRetLength -ne $finalLength -or -not (Test-Sha256Match -Actual $postRetSha -Expected $finalSha256)) {
            throw "保留清理后本轮正式档长度或 SHA-256 不符"
          }
        } catch {
          $postRetError = $_.Exception.Message
          if ($null -ne $finalStream) {
            $finalStream.Dispose()
            $finalStream = $null
          }
          $quarantinePath = $null
          try {
            $quarantinePath = Move-BackupToQuarantine -TargetPath $finalPath -SafeDb $safeDb
          } catch {
            Write-QuarantinePendingMarker -TargetPath $finalPath
            $quarantinePath = "隔离暂被阻断，已写入持久待处理标记 $finalPath.quarantine-pending（后续轮次移走前拒绝淘汰历史）：$($_.Exception.Message)"
          }
          throw "final_artifact_invalid_after_retention：保留清理后本轮备份复核未通过，坏档处置：$quarantinePath，且不会报告成功（此前删除的历史文件不会回滚）（原始原因：$postRetError）"
        }
        if (-not [string]::IsNullOrEmpty($retentionError)) {
          throw "retention_cleanup_failed：部分超期历史备份删除失败；本轮新备份已通过完整性终检并保留在正式轮换中：$retentionError"
        }
      }
    } catch {
      $publishPrimaryError = $_
      throw
    } finally {
      if ($null -ne $finalStream) {
        $finalStream.Dispose()
        $finalStream = $null
      }
      $stagingCleanupError = $null
      if (-not $publishedFinal -and -not [string]::IsNullOrEmpty($stagingPath) -and (Test-Path -LiteralPath $stagingPath)) {
        try {
          Remove-Item -LiteralPath $stagingPath -Force -ErrorAction Stop -WhatIf:$false
        } catch {
          $stagingCleanupError = "staging_cleanup_failed：未发布暂存档清理失败：$stagingPath（$($_.Exception.Message)）"
        }
      }
      if ($null -ne $backupLock) {
        $backupLock.Dispose()
      }
      if ($null -ne $stagingCleanupError) {
        if ($hasErrors -or $null -ne $publishPrimaryError) {
          Write-Warning "$stagingCleanupError（已有主失败原因，保留原始错误抛出）"
        } else {
          throw $stagingCleanupError
        }
      }
    }
  }
  if ($dryRun) {
    Write-Log "WhatIf 预览完成：快照与临时文件清理已核验通过，未执行备份或历史轮换"
  }
}
Write-Log "备份任务成功（保留最近 $Keep 份，本次清理 $deleted 份；快照后端已确认退出）"
