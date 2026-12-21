#requires -Version 5.1

$ErrorActionPreference = 'Stop'
$repository = Split-Path -Parent $PSScriptRoot
. (Join-Path $repository 'provisioning/PsubCompatibilityProbes.ps1')
$root = Join-Path ([IO.Path]::GetTempPath()) "PSUB candidate $([guid]::NewGuid().ToString('N'))"
$null = New-Item -ItemType Directory -Path $root
$originalOS = $env:OS

try {
    $probe = Invoke-CompatibilityProbe 'native' (Get-Process -Id $PID).Path @(
        '-NoProfile', '-NonInteractive', '-Command', 'exit 7') $root
    if ($probe.exitCode -ne 7) { throw 'The probe did not preserve the native failure code.' }

    function Invoke-CompatibilityProbe($Name, $Executable, [string[]]$Arguments, $Directory) {
        $script:calls.Add($Name)
        if ($Name -eq 'tls' -and -not (Test-Path -LiteralPath $Arguments[-1] -PathType Leaf)) {
            throw 'The TLS probe script was not staged.'
        }
        $code = if ($Name -eq $script:failProbe) { 1 } else { 0 }
        [ordered]@{ exitCode = $code; log = "$Name.log" }
    }

    $script:calls = [Collections.Generic.List[string]]::new()
    $script:failProbe = ''
    $result = @{ target = '3.13.18'; probes = [ordered]@{} }
    Invoke-PsubReleaseCompatibility 'python.exe' 'tar.exe' 'source.tar.xz' $root $root $result -VerifyBootstrapVenv
    $expected = 'extract,externals-helper,layout-helper,venv,tls,venv-pip,requirements,setuptools,pkg-resources,pip-check,pip-freeze,sphinx-version,documentation'
    if (($script:calls -join ',') -ne $expected) { throw 'Unexpected candidate compatibility probe sequence.' }

    $script:calls.Clear()
    $script:failProbe = 'tls'
    $result.probes.Clear()
    try {
        Invoke-PsubReleaseCompatibility 'python.exe' 'tar.exe' 'source.tar.xz' $root $root $result -VerifyBootstrapVenv
        throw 'TLS failure was ignored.'
    } catch {
        if ($_.Exception.Message -ne 'Bootstrap venv TLS or pip verification failed.') { throw }
    }
    if ($script:calls.Contains('requirements')) { throw 'Requirements ran after TLS verification failed.' }

    $env:OS = 'Windows_NT'
    $fakePackage = Join-Path $root 'wrong.nupkg'
    [IO.File]::WriteAllText($fakePackage, 'Unverified package fixture')
    $parameters = @{
        Route = 'nuget'
        DistributionPath = $fakePackage
        SourceArchive = 'unused.tar.xz'
        EvidenceRoot = (Join-Path $root 'evidence')
    }
    try {
        & (Join-Path $repository 'provisioning/Test-PsubBootstrapCandidate.ps1') @parameters
        throw 'The candidate accepted a package with the wrong digest.'
    } catch {
        if ($_.Exception.Message -ne 'Bootstrap distribution SHA-256 mismatch.') { throw }
    }
    $receipt = Get-ChildItem -LiteralPath $parameters.EvidenceRoot -Recurse -Filter 'compatibility.json'
    $failed = Get-Content -LiteralPath $receipt.FullName -Raw | ConvertFrom-Json
    if ($failed.status -ne 'failed' -or $failed.probes.PSObject.Properties.Name) {
        throw 'The unverified package reached compatibility probes.'
    }
    Write-Output 'PSUB bootstrap candidate fixtures passed.'
} finally {
    $env:OS = $originalOS
    Remove-Item -LiteralPath $root -Recurse -Force
}
