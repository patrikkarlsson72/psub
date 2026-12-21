#requires -Version 5.1

$ErrorActionPreference = 'Stop'
$repository = Split-Path -Parent $PSScriptRoot
. (Join-Path $repository 'provisioning/PsubHostedBootstrap.ps1')
. (Join-Path $repository 'Script/PsubBootstrapQualification.ps1')
$manifest = Get-Content -LiteralPath (Join-Path $repository 'provisioning/windows-build-tools.json') -Raw | ConvertFrom-Json
$root = Join-Path ([IO.Path]::GetTempPath()) "PSUB bootstrap $([guid]::NewGuid().ToString('N'))"
$null = New-Item -ItemType Directory -Path $root
$oldCache = $env:RUNNER_TOOL_CACHE

function Get-AuthenticodeSignature([string]$LiteralPath) {
    $fixture = Get-Content -LiteralPath $LiteralPath -Raw
    $status = if ($fixture -eq 'untrusted') { 'NotSigned' } else { 'Valid' }
    @{ Status = $status; SignerCertificate = @{ Subject = 'CN=Python Software Foundation' } }
}

function Test-PsubProvisioningBootstrap([string]$Path, [string]$ExpectedVersion) {
    if ((Get-Content -LiteralPath $Path -Raw) -ne $ExpectedVersion) { throw 'Fixture version mismatch.' }
}

function Get-VerifiedArtifact($Artifact) {
    if ($Artifact.file -ne $script:expectedPackage) { throw 'Expected the pinned NuGet package.' }
    $script:verifiedPackageCalls++
    if ($script:rejectPackage) { throw 'SHA-256 mismatch for fixture package.' }
    return $package
}

function Assert-Selection($Actual, $Path, $Action, $Source) {
    if ($Actual.Path -ne $Path -or $Actual.Action -ne $Action -or $Actual.Source -ne $Source) {
        throw "Unexpected bootstrap selection for $Source / $Action."
    }
}

try {
    $script:verifiedPackageCalls = 0
    $script:rejectPackage = $false
    $script:expectedPackage = 'python.3.14.10.nupkg'
    $env:RUNNER_TOOL_CACHE = Join-Path $root 'toolcache'
    $installed = Join-Path $root 'installed/python.exe'
    $cached = Join-Path $env:RUNNER_TOOL_CACHE 'Python/3.14.10/x64/python.exe'
    $packageSource = Join-Path $root 'package'
    $work = Join-Path $root 'work'
    $temp = Join-Path $root 'temp'
    foreach ($directory in @((Split-Path -Parent $installed), (Split-Path -Parent $cached), (Join-Path $packageSource 'tools'), $work, $temp)) {
        $null = New-Item -ItemType Directory -Path $directory -Force
    }
    [IO.File]::WriteAllText($installed, '3.14.10')
    [IO.File]::WriteAllText($cached, '3.14.10')
    [IO.File]::WriteAllText((Join-Path $packageSource 'tools/python.exe'), '3.14.10')
    $package = Join-Path $root 'python.3.14.10.nupkg'
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [IO.Compression.ZipFile]::CreateFromDirectory($packageSource, $package)

    $options = @{ InstalledPath = $installed; Python = $manifest.python; WorkRoot = $work; TempPath = $temp }
    Assert-Selection (Get-PsubHostedBootstrap @options) $installed 'already-compliant' 'installed'
    [IO.File]::WriteAllText($installed, '3.14.11')
    Assert-Selection (Get-PsubHostedBootstrap @options) $cached 'already-compliant' 'runner-tool-cache'
    if ($script:verifiedPackageCalls -ne 0) { throw 'A compliant executable should skip package acquisition.' }

    [IO.File]::WriteAllText($cached, 'untrusted')
    $isolated = Join-Path $work 'python-nuget-3.14.10-x64/tools/python.exe'
    $script:rejectPackage = $true
    try {
        $null = Get-PsubHostedBootstrap @options
        throw 'Package verification was bypassed.'
    } catch {
        if ($_.Exception.Message -ne 'SHA-256 mismatch for fixture package.') { throw }
    }
    if (Test-Path -LiteralPath $isolated) { throw 'Unverified package reached the destination.' }
    $script:rejectPackage = $false
    Assert-Selection (Get-PsubHostedBootstrap @options) $isolated 'extract' 'nuget'
    Assert-Selection (Get-PsubHostedBootstrap @options) $isolated 'already-compliant' 'nuget'
    if ($script:verifiedPackageCalls -ne 3) { throw 'NuGet reuse should reverify the package.' }
    if ([IO.File]::ReadAllText($installed) -ne '3.14.11') { throw 'Hosted provisioning changed the runner Python.' }

    $candidate = [pscustomobject]@{
        version = '3.14.11'
        architecture = 'x64'
        installer = $manifest.python.installer
        hostedPackage = @{ file = 'python.3.14.11.nupkg' }
        pythonExeSha256 = ''
        pythonDllSha256 = '0' * 64
    }
    $script:expectedPackage = $candidate.hostedPackage.file
    $fixturePython = Join-Path $packageSource 'tools/python.exe'
    $fixtureDll = Join-Path $packageSource 'tools/python314.dll'
    [IO.File]::WriteAllText($fixturePython, '3.14.11')
    [IO.File]::WriteAllText($fixtureDll, 'fixture DLL')
    $candidate.pythonExeSha256 = (Get-FileHash -LiteralPath $fixturePython -Algorithm SHA256).Hash
    $package = Join-Path $root $script:expectedPackage
    [IO.Compression.ZipFile]::CreateFromDirectory($packageSource, $package)
    $candidateOptions = @{ InstalledPath = $installed; Python = $candidate; WorkRoot = $work; TempPath = (Join-Path $root 'reject'); NuGetOnly = $true }
    try {
        $null = Get-PsubHostedBootstrap @candidateOptions
        throw 'Bootstrap qualification accepted a mismatched runtime.'
    } catch {
        if ($_.Exception.Message -ne 'Bootstrap qualification executable or DLL SHA-256 mismatch.') { throw }
    }
    $candidate.pythonDllSha256 = (Get-FileHash -LiteralPath $fixtureDll -Algorithm SHA256).Hash
    $candidateOptions.TempPath = Join-Path $root 'accept'
    $candidatePath = Join-Path $work 'python-nuget-3.14.11-x64/tools/python.exe'
    Assert-Selection (Get-PsubHostedBootstrap @candidateOptions) $candidatePath 'extract' 'nuget'

    Write-Output 'PSUB hosted bootstrap fixtures passed.'
} finally {
    $env:RUNNER_TOOL_CACHE = $oldCache
    Remove-Item -LiteralPath $root -Recurse -Force
}
