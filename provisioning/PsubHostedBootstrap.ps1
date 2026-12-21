#requires -Version 5.1

function Test-PsubHostedBootstrapExecutable {
    param([string]$Path, $Python)

    $signature = Get-AuthenticodeSignature -LiteralPath $Path
    if ($signature.Status -ne 'Valid' -or
        $signature.SignerCertificate.Subject -notmatch [regex]::Escape($Python.installer.publisher)) {
        throw 'Bootstrap Python executable did not pass the publisher signature check.'
    }
    Test-PsubProvisioningBootstrap -Path $Path -ExpectedVersion $Python.version
}

function Get-PsubHostedBootstrap {
    param([string]$InstalledPath, $Python, [string]$WorkRoot, [string]$TempPath, [switch]$NuGetOnly)

    if (-not $NuGetOnly) {
        $candidates = [ordered]@{ 'installed' = $InstalledPath }
        if ($env:RUNNER_TOOL_CACHE) {
            $candidates['runner-tool-cache'] = Join-Path $env:RUNNER_TOOL_CACHE "Python/$($Python.version)/$($Python.architecture)/python.exe"
        }
        foreach ($candidate in $candidates.GetEnumerator()) {
            if (-not (Test-Path -LiteralPath $candidate.Value -PathType Leaf)) { continue }
            try {
                Test-PsubHostedBootstrapExecutable -Path $candidate.Value -Python $Python
                return @{ Path = $candidate.Value; Action = 'already-compliant'; Source = $candidate.Key }
            } catch {
                Write-Host "Hosted bootstrap candidate '$($candidate.Key)' did not pass verification."
            }
        }
    }

    $package = Get-VerifiedArtifact $Python.hostedPackage
    $destination = Join-Path $WorkRoot "python-nuget-$($Python.version)-$($Python.architecture)"
    $pythonPath = Join-Path $destination 'tools/python.exe'
    if (Test-Path -LiteralPath $destination) {
        if ($NuGetOnly) { throw 'Bootstrap qualification requires a fresh NuGet extraction.' }
        Test-PsubHostedBootstrapExecutable -Path $pythonPath -Python $Python
        return @{ Path = $pythonPath; Action = 'already-compliant'; Source = 'nuget' }
    }

    # The pinned package is a ZIP. Stage and verify it before moving it into
    # the job-local workspace. No Windows Installer or Python registration.
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $staging = Join-Path $TempPath 'python-nuget'
    [IO.Compression.ZipFile]::ExtractToDirectory($package, $staging)
    $stagedPython = Join-Path $staging 'tools/python.exe'
    if ($NuGetOnly) {
        Test-PsubBootstrapQualificationFiles -Path $stagedPython -Candidate $Python
    }
    Test-PsubHostedBootstrapExecutable -Path $stagedPython -Python $Python
    [IO.Directory]::Move($staging, $destination)
    return @{ Path = $pythonPath; Action = 'extract'; Source = 'nuget' }
}
