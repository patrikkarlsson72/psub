#requires -Version 5.1

param(
    [Parameter(Mandatory = $true)][string]$BootstrapPython,
    [Parameter(Mandatory = $true)][string]$TestRoot,
    [string]$PreparedDocVenv
)

$ErrorActionPreference = 'Stop'
$scriptDir = Join-Path (Split-Path -Parent $PSScriptRoot) 'Script'
$cli = Join-Path $scriptDir 'Build-PythonRelease.ps1'
$capture = Join-Path $scriptDir 'Capture-BuildEvidence.ps1'
$validate = Join-Path $scriptDir 'psub_validation.py'
$shell = (Get-Process -Id $PID).Path
$root = Join-Path $TestRoot "PSUB2 validation $([guid]::NewGuid().ToString('N'))"
$source = Join-Path $root 'input/Python-3.12.16'
$header = Join-Path $source 'Include/patchlevel.h'
foreach ($name in 'Include','PCbuild','Tools/msi','Doc') {
    New-Item -ItemType Directory -Path (Join-Path $source $name) -Force | Out-Null
}
@'
#define PY_MAJOR_VERSION 3
#define PY_MINOR_VERSION 12
#define PY_MICRO_VERSION 16
#define PY_RELEASE_LEVEL PY_RELEASE_LEVEL_FINAL
'@ | Set-Content -LiteralPath $header -Encoding ASCII
foreach ($fixture in @('PCbuild/build.bat','PCbuild/get_externals.bat','Tools/msi/buildrelease.bat',
                       'Tools/msi/get_externals.bat','Doc/make.bat','Doc/requirements.txt')) {
    'Fixture only' | Set-Content -LiteralPath (Join-Path $source $fixture) -Encoding ASCII
}
$archive = Join-Path $root 'source.zip'
# Use standard ZIP member separators. Windows PowerShell Compress-Archive
# can emit backslash directory entries, which source intake rejects.
$zipSource = @'
from pathlib import Path
import sys, zipfile
source = Path(sys.argv[1])
with zipfile.ZipFile(sys.argv[2], "w") as archive:
    for path in source.rglob("*"):
        if path.is_file():
            archive.write(path, path.relative_to(source.parent).as_posix())
'@
$fixtureZipScript = Join-Path $root 'write-source-zip.py'
$zipSource | Set-Content -LiteralPath $fixtureZipScript -Encoding ASCII
& $BootstrapPython -I -B $fixtureZipScript $source $archive
if ($LASTEXITCODE -ne 0) { throw 'Fixture source ZIP creation failed.' }
$expected = (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash

$releases = Join-Path $root 'public'
$log = Join-Path $root 'mismatch.log'
$cliBootstrap = $BootstrapPython
if ($env:OS -ne 'Windows_NT') {
    # Advertise a Windows identity for the CLI preflight fixture only.
    $cliBootstrap = Join-Path $root 'python-fixture'
    $realPython = (Resolve-Path -LiteralPath $BootstrapPython).ProviderPath
    @"
#!/bin/sh
if [ "`$3" = "-c" ]; then
    printf '%s\n' '{"implementation":"cpython","version":[3,14,10,"final",0],"platform":"win-amd64","bits":64}'
    exit 0
fi
exec "$realPython" "`$@"
"@ | Set-Content -LiteralPath $cliBootstrap -Encoding ASCII
    & chmod +x $cliBootstrap
    if ($LASTEXITCODE -ne 0) { throw 'Could not prepare bootstrap fixture.' }
}
& $shell -NoProfile -NonInteractive -File $cli -Unattended -BootstrapPython $cliBootstrap `
    -ArchivePath $archive -ExpectedSha256 ('0' * 64) -ReleaseRoot $releases -LogPath $log -BuildId mismatch
$rawExit = $LASTEXITCODE
$receipt = Get-Content -LiteralPath "$log.result.json" -Raw | ConvertFrom-Json
if ($rawExit -ne 1 -or $receipt.exitCode -ne 1 -or $receipt.nativeExitCode -ne 1 -or
    $receipt.stage -ne 'source-intake' -or $receipt.message -notmatch 'mismatch' -or $receipt.releaseDirectory -or
    -not (Get-ChildItem -LiteralPath $root -File -Filter 'mismatch.log.*-source-intake.stderr.log')) {
    throw 'Digest mismatch did not fail before the build.'
}
if (@(Get-ChildItem -LiteralPath $releases -Force | Where-Object Name -ne '.psub-work').Count) {
    throw 'Digest mismatch produced public output.'
}
Write-Host 'PASS CLI digest mismatch, receipt and retained logs'

$workspace = Join-Path $root 'workspace'
$intake = & $BootstrapPython -I -B $validate intake $archive $expected $workspace 'doc-venv'
if ($LASTEXITCODE -ne 0) { throw 'Fixture archive intake failed.' }
$sourceVerification = Join-Path $workspace 'source-verification.json'
$sourceRecord = $intake | ConvertFrom-Json
$sourceRecord | Add-Member -NotePropertyName runKey -NotePropertyValue 'fixture'
$sourceRecord | ConvertTo-Json | Set-Content -LiteralPath $sourceVerification -Encoding UTF8

$venv = Join-Path $sourceRecord.sourcePath 'doc-venv'
if ($env:OS -eq 'Windows_NT') {
    if (-not $PreparedDocVenv) { throw 'Provide a prepared documentation venv on Windows.' }
    New-Item -ItemType Junction -Path $venv -Target (Resolve-Path -LiteralPath $PreparedDocVenv).ProviderPath | Out-Null
} else {
    $bin = New-Item -ItemType Directory -Path (Join-Path $venv 'Scripts') -Force
    @'
#!/bin/sh
if [ "$2" = "pip" ] && [ "$3" = "freeze" ]; then
    printf '%s\n' 'Sphinx==8.2.3' 'pip==26.2.2'
elif [ "$2" = "pip" ]; then
    printf '%s\n' 'pip 26.2.2'
else
    printf '%s\n' 'Python 3.14.10'
fi
'@ | Set-Content -LiteralPath (Join-Path $bin 'python.exe') -Encoding ASCII
    "#!/bin/sh`nprintf '%s\n' 'sphinx-build 8.2.3'" | Set-Content -LiteralPath (Join-Path $bin 'sphinx-build.exe') -Encoding ASCII
    & chmod +x (Join-Path $bin 'python.exe') (Join-Path $bin 'sphinx-build.exe')
    if ($LASTEXITCODE -ne 0) { throw 'Could not prepare fixture executables.' }
}

$published = Join-Path $releases 'Python-3.12.16_fixture/artifacts'
foreach ($mode in @('complete', 'write-blocked', 'zip-modified')) {
    $stage = Join-Path $workspace "$mode/artifacts"
    New-Item -ItemType Directory -Path $stage -Force | Out-Null
    $artifact = Join-Path $stage 'stub.msi'
    'Fixture artifact' | Set-Content -LiteralPath $artifact -Encoding ASCII
    $zip = Join-Path (Split-Path -Parent $stage) 'Python-3.12.16_fixture.zip'
    Compress-Archive -LiteralPath $artifact -DestinationPath $zip

    $checked = & $BootstrapPython -I -B $validate zip $stage $zip
    if ($LASTEXITCODE -ne 0) { throw 'Fixture ZIP did not validate.' }
    $record = $checked | ConvertFrom-Json
    $record | Add-Member -NotePropertyName externalPayloads -NotePropertyValue @('stub.msi')
    $record | Add-Member -NotePropertyName targetVersion -NotePropertyValue '3.12.16'
    $record | Add-Member -NotePropertyName architecture -NotePropertyValue 'x64'
    $record | Add-Member -NotePropertyName runKey -NotePropertyValue 'fixture'
    $checkPath = Join-Path $workspace "$mode-validation.json"
    $record | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $checkPath -Encoding UTF8

    if ($mode -eq 'write-blocked') {
        New-Item -ItemType Directory -Path (Join-Path $stage '_evidence/build-metadata.json') -Force | Out-Null
    }
    if ($mode -eq 'zip-modified') {
        Add-Content -LiteralPath $zip -Value 'unexpected bytes'
    }
    $evidenceOutput = Join-Path $workspace "$mode-evidence.log"
    try {
        # Windows PowerShell 5.1 wraps the expected native stderr in an error record.
        $ErrorActionPreference = 'Continue'
        & $shell -NoProfile -NonInteractive -File $capture -SourcePath $sourceRecord.sourcePath `
            -ReleaseRoot $releases -ReleaseDir $stage -ReleaseZip $zip -PublishedReleaseDir $published `
            -BootstrapPython $BootstrapPython -SourceVerificationPath $sourceVerification `
            -ArtifactValidationPath $checkPath *> $evidenceOutput
        $evidenceExit = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = 'Stop'
    }
    if ($mode -eq 'complete') {
        if ($evidenceExit -ne 0) { throw "Evidence fixture failed. See $evidenceOutput." }
        $metadata = Get-Content -LiteralPath (Join-Path $stage '_evidence/build-metadata.json') -Raw | ConvertFrom-Json
        if ($metadata.SourceVerification.actualSha256 -ne $expected -or $metadata.ReleaseDir -ne $published -or
            $metadata.ArtifactValidation.zipSha256 -ne (Get-FileHash -LiteralPath $zip).Hash) {
            throw 'Evidence does not bind source, ZIP and proposed release location.'
        }
    } elseif ($evidenceExit -eq 0 -or (Test-Path -LiteralPath $published)) {
        throw "$mode did not fail before publication."
    }
    Write-Host "PASS evidence $mode"
}
Write-Host "PSUB2-B integration fixtures passed. Logs are in $root."
