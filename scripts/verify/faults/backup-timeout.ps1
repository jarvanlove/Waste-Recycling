#Requires -Version 5.1
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$scriptPath = Join-Path $PSScriptRoot '..\..\..\scripts\db\backup-postgres.ps1'
$tokens = $null
$parseErrors = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile($scriptPath, [ref]$tokens, [ref]$parseErrors)
if ($parseErrors.Count -ne 0) { throw ($parseErrors | Out-String) }
$readFunctionAst = $ast.Find({ param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq 'Read-SharedOutput' }, $true)
if ($null -eq $readFunctionAst) { throw 'bounded output reader not found' }
Invoke-Expression $readFunctionAst.Extent.Text
$functionAst = $ast.Find({ param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq 'Invoke-NativeProcessWithTimeout' }, $true)
if ($null -eq $functionAst) { throw 'timeout helper not found' }
Invoke-Expression $functionAst.Extent.Text
$marker = [guid]::NewGuid().ToString('N')
$currentExecutable = (Get-Process -Id $PID).Path
$command = "Start-Sleep -Seconds 30; '$marker'"
$stopwatch = [System.Diagnostics.Stopwatch]::StartNew()
$timeoutObserved = $false
try {
  Invoke-NativeProcessWithTimeout -FilePath $currentExecutable -ArgumentList @('-NoProfile', '-Command', ('"' + $command + '"')) -TimeoutSeconds 1 | Out-Null
} catch {
  $timeoutObserved = $_.Exception.Message -match 'stderr=' -and $_.Exception.Message -match '1'
}
$stopwatch.Stop()
if (-not $timeoutObserved) { throw 'bounded process timeout was not reported' }
if ($stopwatch.Elapsed.TotalSeconds -gt 12) { throw "timeout cleanup took too long: $($stopwatch.Elapsed)" }
$remaining = @(Get-CimInstance Win32_Process | Where-Object { $_.ProcessId -ne $PID -and $_.CommandLine -and $_.CommandLine.Contains($marker) })
if ($remaining.Count -ne 0) { throw "timed out child is still alive: $($remaining.ProcessId -join ',')" }
Write-Output "native_process_timeout=PASS elapsed_seconds=$([math]::Round($stopwatch.Elapsed.TotalSeconds, 2)) host=$($PSVersionTable.PSVersion)"
$missingExecutable = Join-Path $PSScriptRoot 'definitely-missing-native-process.exe'
$startupError = ''
try {
  Invoke-NativeProcessWithTimeout -FilePath $missingExecutable -ArgumentList @('--version') -TimeoutSeconds 1 | Out-Null
} catch {
  $startupError = $_.Exception.Message
}
if (-not $startupError.Contains($missingExecutable)) { throw "startup failure was masked by cleanup: $startupError" }
Write-Output 'native_process_startup_error=PASS'

$descendantTemp = Join-Path $env:TEMP ('round8-inherited-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $descendantTemp | Out-Null
$descendantScript = Join-Path $descendantTemp 'output-descendant.ps1'
$descendantPidFile = Join-Path $descendantTemp 'output-descendant.pid'
$descendantPid = 0
$originalTmp = $env:TMP
$originalTemp = $env:TEMP
@'
param([string]$PidFile, [string]$Executable)
$startInfo = [System.Diagnostics.ProcessStartInfo]::new()
$startInfo.FileName = $Executable
$startInfo.Arguments = '-NoProfile -Command "Start-Sleep -Seconds 30"'
$startInfo.UseShellExecute = $false
$child = [System.Diagnostics.Process]::new()
$child.StartInfo = $startInfo
if (-not $child.Start()) { throw 'descendant start failed' }
[System.IO.File]::WriteAllText($PidFile, [string]$child.Id)
$child.Dispose()
exit 0
'@ | Set-Content -LiteralPath $descendantScript -Encoding UTF8
try {
  $env:TMP = $descendantTemp
  $env:TEMP = $descendantTemp
  $descendantWatch = [System.Diagnostics.Stopwatch]::StartNew()
  $cleanupReported = $false
  try {
    Invoke-NativeProcessWithTimeout -FilePath $currentExecutable -ArgumentList @(
      '-NoProfile', '-File', ('"' + $descendantScript + '"'),
      '-PidFile', ('"' + $descendantPidFile + '"'), '-Executable', ('"' + $currentExecutable + '"')
    ) -TimeoutSeconds 5 | Out-Null
  } catch {
    $cleanupReported = $_.Exception.Message -match '本地回收失败' -and $_.Exception.Message -match '临时输出文件删除失败'
  }
  $descendantWatch.Stop()
  if (-not $cleanupReported) { throw 'descendant-held temp files were silently ignored' }
  if ($descendantWatch.Elapsed.TotalSeconds -gt 5) { throw "inherited output handles blocked until EOF: $($descendantWatch.Elapsed)" }
  $descendantPid = [int](Get-Content -LiteralPath $descendantPidFile -Raw)
  $descendant = Get-Process -Id $descendantPid -ErrorAction Stop
  if ($descendant.HasExited) { throw 'descendant exited before output-independence was proven' }
  $residual = @(Get-ChildItem -LiteralPath $descendantTemp -File -Filter '*.tmp')
  if ($residual.Count -ne 2) { throw "expected two detected helper temp files, got $($residual.Count)" }
  Write-Output "native_process_inherited_output=PASS elapsed_seconds=$([math]::Round($descendantWatch.Elapsed.TotalSeconds, 2)) descendant_alive=True cleanup_error_reported=True host=$($PSVersionTable.PSVersion)"
} finally {
  if ($descendantPid -gt 0) {
    Stop-Process -Id $descendantPid -Force -ErrorAction SilentlyContinue
    Wait-Process -Id $descendantPid -Timeout 10 -ErrorAction SilentlyContinue
  }
  $env:TMP = $originalTmp
  $env:TEMP = $originalTemp
  Remove-Item -LiteralPath $descendantTemp -Recurse -Force -ErrorAction Stop
}

# A continuously writing descendant must not make diagnostics unbounded or leave helper temp files.
$outputSandbox = Join-Path $env:TEMP ('round9-native-output-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $outputSandbox | Out-Null
$writerScript = Join-Path $outputSandbox 'writer.ps1'
$writerRootScript = Join-Path $outputSandbox 'root.ps1'
$writerPidFile = Join-Path $outputSandbox 'writer.pid'
@'
$deadline = [DateTime]::UtcNow.AddSeconds(30)
$chunk = 'x' * 8192
while ([DateTime]::UtcNow -lt $deadline) {
  [Console]::Out.WriteLine($chunk)
  Start-Sleep -Milliseconds 5
}
'@ | Set-Content -LiteralPath $writerScript -Encoding UTF8
@'
param([string]$PidFile, [string]$Executable, [string]$WriterScript)
$startInfo = [System.Diagnostics.ProcessStartInfo]::new()
$startInfo.FileName = $Executable
$startInfo.Arguments = '-NoProfile -File "' + $WriterScript + '"'
$startInfo.UseShellExecute = $false
$child = [System.Diagnostics.Process]::new()
$child.StartInfo = $startInfo
if (-not $child.Start()) { throw 'writer start failed' }
[System.IO.File]::WriteAllText($PidFile, [string]$child.Id)
$child.Dispose()
Start-Sleep -Seconds 2
exit 0
'@ | Set-Content -LiteralPath $writerRootScript -Encoding UTF8
$writerPid = 0
$originalTmp = $env:TMP
$originalTemp = $env:TEMP
try {
  $env:TMP = $outputSandbox
  $env:TEMP = $outputSandbox
  $boundedResult = Invoke-NativeProcessWithTimeout -FilePath $currentExecutable -ArgumentList @(
    '-NoProfile', '-Command', ('"' + "[Console]::Out.WriteLine('x' * 2097152)" + '"')
  ) -TimeoutSeconds 10
  if ($boundedResult.Stdout.Length -gt 1100000 -or $boundedResult.Stdout -notmatch '诊断输出已截断') {
    throw "diagnostic output was not capped: $($boundedResult.Stdout.Length)"
  }
  $boundedResidual = @(Get-ChildItem -LiteralPath $outputSandbox -File -Filter '*.tmp')
  if ($boundedResidual.Count -ne 0) {
    throw 'bounded no-descendant invocation left helper temp files'
  }
  Write-Output "native_process_output_cap=PASS stdout_chars=$($boundedResult.Stdout.Length) helper_temp_residual=0 host=$($PSVersionTable.PSVersion)"
  $writerWatch = [System.Diagnostics.Stopwatch]::StartNew()
  $writerCleanupReported = $false
  try {
    Invoke-NativeProcessWithTimeout -FilePath $currentExecutable -ArgumentList @(
      '-NoProfile', '-File', ('"' + $writerRootScript + '"'),
      '-PidFile', ('"' + $writerPidFile + '"'), '-Executable', ('"' + $currentExecutable + '"'),
      '-WriterScript', ('"' + $writerScript + '"')
    ) -TimeoutSeconds 10 | Out-Null
  } catch {
    $writerCleanupReported = $_.Exception.Message -match '本地回收失败' -and $_.Exception.Message -match '临时输出文件删除失败'
  }
  $writerWatch.Stop()
  $writerPid = [int](Get-Content -LiteralPath $writerPidFile -Raw)
  $residual = @(Get-ChildItem -LiteralPath $outputSandbox -File -Filter '*.tmp')
  if (-not $writerCleanupReported) { throw 'growing descendant temp cleanup failure was not reported' }
  if ($residual.Count -ne 2) { throw "expected two detected writer temp files, got $($residual.Count)" }
  if ($writerWatch.Elapsed.TotalSeconds -gt 10) { throw "growing output delayed the helper: $($writerWatch.Elapsed)" }
  Write-Output "native_process_growing_output=PASS elapsed_seconds=$([math]::Round($writerWatch.Elapsed.TotalSeconds, 2)) cleanup_error_reported=True detected_temp_residual=$($residual.Count) host=$($PSVersionTable.PSVersion)"
} finally {
  $env:TMP = $originalTmp
  $env:TEMP = $originalTemp
  if ($writerPid -gt 0) {
    Stop-Process -Id $writerPid -Force -ErrorAction SilentlyContinue
    Wait-Process -Id $writerPid -Timeout 10 -ErrorAction SilentlyContinue
  }
  Remove-Item -LiteralPath $outputSandbox -Recurse -Force -ErrorAction Stop
  Write-Output 'native_process_test_fallback_temp_cleanup=PASS'
}
