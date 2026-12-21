#requires -Version 5.1

param(
    [Parameter(Mandatory = $true)][string]$BootstrapPython,
    [Parameter(Mandatory = $true)][string]$PreparedDocVenv,
    [Parameter(Mandatory = $true)][string]$TestRoot,
    [switch]$IncludeLegacy
)

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$cli = Join-Path $repo 'Script\Build-PythonRelease.ps1'
$ui = Join-Path $repo 'Script\Build-PythonRelease-UI-Simple.ps1'
$windowsPowerShell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$root = Join-Path $TestRoot "PSUB2 fixtures $([guid]::NewGuid())"
$preparedVenv = (Resolve-Path -LiteralPath $PreparedDocVenv).ProviderPath
$venvPython = Join-Path $preparedVenv 'Scripts\python.exe'
& $venvPython -c "import importlib.util, sys; sys.exit(not (importlib.util.find_spec('sphinx') and importlib.util.find_spec('pkg_resources')))"
if ($LASTEXITCODE -ne 0) { throw 'The test venv needs Sphinx and setuptools with pkg_resources.' }
$bootstrapBefore = & $BootstrapPython -m pip freeze --all
if ($LASTEXITCODE -ne 0) { throw 'Could not inventory bootstrap packages before tests.' }

function Assert-Equal($Actual, $Expected, $Label) {
    if ($Actual -ne $Expected) {
        throw "$Label expected [$Expected], got [$Actual]. See $root."
    }
}

function New-Fixture {
    param([string]$Name, [int]$Minor = 11, [int]$Patch = 18, [string]$ExternalBody, [string]$MsiBody)

    $run = Join-Path $root $Name
    $source = Join-Path $run "Python-3.$Minor.$Patch"
    foreach ($directory in @('PCbuild\amd64\en-us', 'Tools\msi', 'Doc', 'Include')) {
        New-Item -ItemType Directory -Path (Join-Path $source $directory) -Force | Out-Null
    }
    New-Item -ItemType Junction -Path (Join-Path $source 'doc-venv') -Target $preparedVenv | Out-Null

    Set-Content -LiteralPath (Join-Path $source 'Include\patchlevel.h') -Encoding ASCII -Value @"
#define PY_MAJOR_VERSION 3
#define PY_MINOR_VERSION $Minor
#define PY_MICRO_VERSION $Patch
#define PY_RELEASE_LEVEL PY_RELEASE_LEVEL_FINAL
"@
    $batches = @{
        'PCbuild\get_externals.bat' = $ExternalBody
        'Tools\msi\get_externals.bat' = 'exit /b 0'
        'PCbuild\build.bat' = @'
if not "%1 %2 %3"=="-p x64 --pgo" exit /b 71
exit /b 0
'@
        'Tools\msi\buildrelease.bat' = @"
if not "%1 %2"=="-x64 --skip-doc" exit /b 72
$MsiBody
"@
        'Doc\make.bat' = @"
%PYTHON% -c "import sys; assert sys.prefix != sys.base_prefix"
if errorlevel 1 exit /b 73
if not "%PIP_REQUIRE_VIRTUALENV%"=="1" exit /b 74
if not "%1"=="$(if ($Minor -eq 10) { 'htmlhelp' } else { 'html' })" exit /b 75
if "%1"=="htmlhelp" (
    if not exist "%HTMLHELP%" exit /b 76
    mkdir build\htmlhelp
    echo fake help>build\htmlhelp\python3${Minor}${Patch}.chm
) else (
    mkdir build\html
    echo fake docs>build\html\index.html
)
exit /b 0
"@
    }
    foreach ($item in $batches.GetEnumerator()) {
        Set-Content -LiteralPath (Join-Path $source $item.Key) -Encoding ASCII -Value ("@echo off`r`n" + $item.Value)
    }
    if ($Minor -eq 10) {
        $hhc = Join-Path $source 'externals\windows-installer\htmlhelp\hhc.exe'
        New-Item -ItemType File -Path $hhc -Force | Out-Null
    }
    Set-Content -LiteralPath (Join-Path $source 'PCbuild\amd64\en-us\stub.txt') -Value 'PSUB fixture'
    return @{ Name = $Name; Run = $run; Source = $source; Log = (Join-Path $run 'build.log') }
}

function Invoke-Fixture {
    param([hashtable]$Fixture, [int]$Timeout = 120)

    # These batch stand-ins exercise the manual source-directory entry point.
    # The archive and publication checks are covered separately.
    $values = @($cli, $Fixture.Source, $BootstrapPython, (Join-Path $Fixture.Run 'release'), $Fixture.Log, $Fixture.Name)
    $quoted = $values | ForEach-Object { "'{0}'" -f ($_ -replace "'", "''") }
    $command = ('& {0} -SourcePath {1} -BootstrapPython {2} -ReleaseRoot {3} -LogPath {4} ' +
        '-BuildId {5} -StageTimeoutSeconds {6} -FailOnEvidenceError $true; exit $LASTEXITCODE') -f ($quoted + $Timeout)
    & $windowsPowerShell -NoProfile -NonInteractive -Command $command | ForEach-Object { Write-Host $_ }
    $exitCode = $LASTEXITCODE
    $receipt = Get-Content -LiteralPath "$($Fixture.Log).result.json" -Raw | ConvertFrom-Json
    Assert-Equal $receipt.exitCode $exitCode "$($Fixture.Name) child exit"
    return $receipt
}

function Assert-Result($Receipt, $Result, $Stage, $NativeCode) {
    Assert-Equal $Receipt.result $Result "$($Receipt.buildId) result"
    Assert-Equal $Receipt.stage $Stage "$($Receipt.buildId) stage"
    Assert-Equal $Receipt.nativeExitCode $NativeCode "$($Receipt.buildId) native exit"
    Write-Host "PASS $($Receipt.buildId)"
}

$pass = New-Fixture -Name 'html-success' -ExternalBody 'exit /b 0' -MsiBody 'exit /b 0'
Assert-Result (Invoke-Fixture $pass) 'success' 'complete' $null
$inventory = Get-ChildItem -LiteralPath (Join-Path $pass.Run 'release') -Filter 'pip-freeze.txt' -Recurse
if (-not ($inventory | Select-String -Pattern '^Sphinx==')) { throw 'Sphinx version missing from evidence.' }

if ($IncludeLegacy) {
    $legacy = New-Fixture -Name 'chm-success' -Minor 10 -Patch 22 -ExternalBody 'exit /b 0' -MsiBody 'exit /b 0'
    Assert-Result (Invoke-Fixture $legacy) 'success' 'complete' $null
}

$native = New-Fixture -Name 'native-failure' -ExternalBody ('echo native stdout' + "`r`n" + 'echo native stderr 1>&2' + "`r`n" + 'exit /b 37') -MsiBody 'exit /b 0'
Assert-Result (Invoke-Fixture $native) 'failed' 'pcbuild-externals' 37
foreach ($stream in @('stdout', 'stderr')) {
    $streamLog = Get-ChildItem -LiteralPath $native.Run -Filter "*pcbuild-externals.$stream.log"
    if (-not ($streamLog | Select-String -SimpleMatch "native $stream")) { throw "Missing $stream diagnostics." }
}

$msi = New-Fixture -Name 'msi-failure-text' -ExternalBody 'exit /b 0' -MsiBody ('echo Build FAILED. 1>&2' + "`r`n" + 'exit /b 0')
Assert-Result (Invoke-Fixture $msi) 'failed' 'msi' 0

$timeout = New-Fixture -Name 'native-timeout' -ExternalBody @'
echo before timeout
powershell.exe -NoProfile -NonInteractive -Command "$PID | Set-Content timeout-worker.txt; Start-Sleep -Seconds 120"
'@ -MsiBody 'exit /b 0'
$timeoutReceipt = Invoke-Fixture $timeout -Timeout 30
Assert-Result $timeoutReceipt 'failed' 'pcbuild-externals' $null
Assert-Equal $timeoutReceipt.failureKind 'timeout' 'Timeout reason'
$timeoutLog = Get-ChildItem -LiteralPath $timeout.Run -Filter '*pcbuild-externals.stdout.log'
if (-not ($timeoutLog | Select-String -SimpleMatch 'before timeout')) { throw 'Missing timeout diagnostics.' }
$workerId = Get-Content -LiteralPath (Join-Path $timeout.Source 'PCbuild\timeout-worker.txt')
if (Get-Process -Id $workerId -ErrorAction SilentlyContinue) { throw 'Timed-out descendant is still running.' }

$evidence = New-Fixture -Name 'evidence-write-failure' -ExternalBody 'exit /b 0' -MsiBody 'exit /b 0'
# The existing collection path copies this file where evidence must create a directory.
Set-Content -LiteralPath (Join-Path $evidence.Source 'PCbuild\amd64\en-us\_evidence') -Value 'blocking file'
Assert-Result (Invoke-Fixture $evidence) 'failed' 'evidence' 1

$tokens = $errors = $null
$uiAst = [System.Management.Automation.Language.Parser]::ParseFile($ui, [ref]$tokens, [ref]$errors)
Assert-Equal $errors.Count 0 'GUI parse errors'
$observer = $uiAst.Find({
    param($node)
    $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq 'Get-BuildChildResult'
}, $true)
. ([scriptblock]::Create($observer.Extent.Text))

function New-ChildInfo($Name, $Command) {
    $path = Join-Path $root "$Name.log"
    $child = Start-Process -FilePath $windowsPowerShell -ArgumentList "-NoProfile -NonInteractive -Command `"$Command`"" -PassThru
    $null = $child.Handle
    return @{ Process = $child; StatusFile = "$path.result.json"; LogPath = $path }
}

$missing = New-ChildInfo 'missing' 'exit 0'
$missing.Process.WaitForExit()
$missingResult = Get-BuildChildResult $missing 'missing'
Assert-Equal $missingResult.Status 'failed' 'Missing GUI status'
Assert-Equal $missingResult.ProcessExitCode 0 'Missing status raw child exit'
Write-Host 'PASS missing GUI status'

$interrupted = New-ChildInfo 'interrupted' 'Start-Sleep -Seconds 60'
Assert-Equal (Get-BuildChildResult $interrupted 'interrupted').Status 'running' 'GUI child before interruption'
$interrupted.Process.Kill()
$interrupted.Process.WaitForExit()
$interruptedCode = $interrupted.Process.ExitCode
$interruptedResult = Get-BuildChildResult $interrupted 'interrupted'
Assert-Equal $interruptedResult.Status 'failed' 'Interrupted GUI status'
Assert-Equal $interruptedResult.ProcessExitCode $interruptedCode 'Interrupted GUI raw child exit'
Write-Host 'PASS interrupted GUI child'

$completed = New-ChildInfo 'completed' 'exit 0'
Copy-Item -LiteralPath "$($pass.Log).result.json" -Destination $completed.StatusFile
$completed.Process.WaitForExit()
Assert-Equal (Get-BuildChildResult $completed $pass.Name).Status 'success' 'GUI success'
Write-Host 'PASS GUI success'

$failed = New-ChildInfo 'failed' 'exit 1'
Copy-Item -LiteralPath "$($msi.Log).result.json" -Destination $failed.StatusFile
$failed.Process.WaitForExit()
$failedResult = Get-BuildChildResult $failed $msi.Name
Assert-Equal $failedResult.Status 'failed' 'GUI failed status'
Assert-Equal $failedResult.Stage 'msi' 'GUI failed stage'
Assert-Equal $failedResult.StageExitCode 0 'GUI failed stage exit'
Write-Host 'PASS GUI stage failure'

$bootstrapAfter = & $BootstrapPython -m pip freeze --all
if ($LASTEXITCODE -ne 0 -or (Compare-Object @($bootstrapBefore) @($bootstrapAfter))) {
    throw 'Bootstrap package inventory changed.'
}
Write-Host "PSUB2-A execution tests passed. Logs and receipts are in $root."
