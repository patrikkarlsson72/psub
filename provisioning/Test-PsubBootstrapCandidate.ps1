#requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidateSet('installer', 'nuget')][string]$Route,
    [Parameter(Mandatory)][string]$DistributionPath,
    [string]$BootstrapPython,
    [Parameter(Mandatory)][string]$SourceArchive,
    [Parameter(Mandatory)][string]$EvidenceRoot
)

$ErrorActionPreference = 'Stop'
if ($env:OS -ne 'Windows_NT') { throw 'Candidate checks require native Windows.' }
if ($Route -eq 'installer' -and -not $BootstrapPython) { throw 'Provide the installed bootstrap executable for the installer route.' }
if ($Route -eq 'nuget' -and $BootstrapPython) { throw 'The NuGet route extracts its bootstrap from the verified package.' }
. (Join-Path (Split-Path -Parent $PSScriptRoot) 'Script/PythonVersionPolicy.ps1')
. (Join-Path $PSScriptRoot 'PsubProvisioningDiscovery.ps1')
. (Join-Path $PSScriptRoot 'PsubHostedBootstrap.ps1')
. (Join-Path $PSScriptRoot 'PsubCompatibilityProbes.ps1')

$candidatePath = Join-Path $PSScriptRoot 'bootstrap-3.14.11-candidate.json'
$candidate = Get-Content -LiteralPath $candidatePath -Raw | ConvertFrom-Json
$manifestPath = Join-Path $PSScriptRoot 'windows-build-tools.json'
$manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
$source = $manifest.compatibility | Where-Object version -eq $candidate.probeTarget
$package = if ($Route -eq 'installer') { $candidate.installer } else { $candidate.hostedPackage }
$run = Join-Path ([IO.Path]::GetFullPath($EvidenceRoot)) ([guid]::NewGuid().ToString())
$workspace = Join-Path $run 'work'
$null = New-Item -ItemType Directory -Path $workspace
$result = [ordered]@{
    status = 'failed'
    target = $candidate.probeTarget
    bootstrap = $candidate.version
    architecture = $candidate.architecture
    buildMode = $candidate.buildMode
    route = $Route
    candidateSha256 = (Get-FileHash -LiteralPath $candidatePath -Algorithm SHA256).Hash
    manifestSha256 = (Get-FileHash -LiteralPath $manifestPath -Algorithm SHA256).Hash
    probes = [ordered]@{}
}
try {
    $distribution = Join-Path $workspace $package.file
    Copy-Item -LiteralPath $DistributionPath -Destination $distribution
    $result.distributionSha256 = (Get-FileHash -LiteralPath $distribution -Algorithm SHA256).Hash
    if ($result.distributionSha256 -ne $package.sha256) { throw 'Bootstrap distribution SHA-256 mismatch.' }
    if ($Route -eq 'installer') {
        $signature = Get-AuthenticodeSignature -LiteralPath $distribution
        if ($signature.Status -ne 'Valid' -or
            $signature.SignerCertificate.Subject -notmatch '(?:^|,\s*)O=Python Software Foundation(?:,|$)') {
            throw 'Bootstrap installer did not pass the publisher signature check.'
        }
        $python = (Get-Item -LiteralPath $BootstrapPython).FullName
    } else {
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        $packageRoot = Join-Path $workspace 'nuget'
        [IO.Compression.ZipFile]::ExtractToDirectory($distribution, $packageRoot)
        $python = Join-Path $packageRoot 'tools/python.exe'
    }

    $dll = Join-Path (Split-Path -Parent $python) 'python314.dll'
    $result.pythonExeSha256 = (Get-FileHash -LiteralPath $python -Algorithm SHA256).Hash
    $result.pythonDllSha256 = (Get-FileHash -LiteralPath $dll -Algorithm SHA256).Hash
    if ($result.pythonExeSha256 -ne $candidate.pythonExeSha256 -or $result.pythonDllSha256 -ne $candidate.pythonDllSha256) {
        throw 'Bootstrap executable or DLL SHA-256 mismatch.'
    }
    Test-PsubHostedBootstrapExecutable -Path $python -Python $candidate
    $result.bootstrapPath = $python

    $archive = Join-Path $workspace $source.file
    Copy-Item -LiteralPath $SourceArchive -Destination $archive
    $result.sourceSha256 = (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash
    if ($result.sourceSha256 -ne $source.sha256) { throw 'Target source archive SHA-256 mismatch.' }
    $tar = Join-Path $env:WINDIR 'System32/tar.exe'
    Invoke-PsubReleaseCompatibility $python $tar $archive $workspace $run $result -VerifyBootstrapVenv
    $result.status = 'passed'
} catch {
    $result.error = $_.Exception.Message
    throw
} finally {
    $result | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $run 'compatibility.json') -Encoding UTF8
    Remove-Item -LiteralPath $workspace -Recurse -Force
    Write-Host "Candidate compatibility evidence: $run"
}
