#requires -Version 5.1

function Read-PsubBootstrapQualification {
    param([string]$RequestPath)

    $qualificationWorkflow = 'patrikkarlsson72/psub/.github/workflows/psub4-bootstrap-qualification.yml@refs/heads/main'
    $operatorWorkflow = 'patrikkarlsson72/psub/.github/workflows/psub4-build.yml@refs/heads/main'
    $operator = $env:GITHUB_WORKFLOW_REF -ceq $operatorWorkflow -and $env:PSUB_SENTINEL_ENABLED -ceq 'true'
    $qualification = $env:GITHUB_WORKFLOW_REF -ceq $qualificationWorkflow -and
        $env:PSUB_BOOTSTRAP_QUALIFICATION_ENABLED -ceq 'true'
    if ($env:GITHUB_ACTIONS -cne 'true' -or $env:GITHUB_RUN_ATTEMPT -ne '1' -or
        -not ($operator -or $qualification)) {
        throw 'Pinned NuGet bootstrap requires an enabled, first-attempt hosted build workflow.'
    }
    if ($env:PSUB_REQUEST_SHA -notmatch '^[a-f0-9]{64}$' -or
        (Get-FileHash -LiteralPath $RequestPath -Algorithm SHA256).Hash -ne $env:PSUB_REQUEST_SHA) {
        throw 'Bootstrap qualification request SHA-256 mismatch.'
    }
    $request = Get-Content -LiteralPath $RequestPath -Raw | ConvertFrom-Json
    $profile = if ($operator) { 'windows-sentinel' } else { 'windows-bootstrap-qualification' }
    if ($request.profile -cne $profile -or $request.gate -cne 'build' -or
        $request.ref -cne 'refs/heads/main' -or $request.id -cne "${env:GITHUB_RUN_ID}-1-build" -or
        $request.attempt -ne 1 -or $request.commit -cne $env:GITHUB_SHA -or
        $request.targetVersion -cne '3.13.18' -or $request.architecture -cne 'x64' -or
        $request.buildMode -cne 'standard' -or $request.bootstrap -cne '3.14.11' -or
        $request.bootstrapArchitecture -cne 'x64' -or $request.bootstrapQualification.source -cne 'nuget') {
        throw 'Unexpected bootstrap qualification request.'
    }
    $provisioning = Join-Path (Split-Path -Parent $PSScriptRoot) 'provisioning'
    $manifestPath = Join-Path $provisioning 'windows-build-tools.json'
    $candidatePath = Join-Path $provisioning 'bootstrap-3.14.11-candidate.json'
    $pins = $request.bootstrapQualification
    if ($operator -and ($request.qualification.status -cne 'qualified' -or
        $request.qualification.run -cne '50896971070' -or
        $request.qualification.bootstrapManifestSha256 -cne $pins.candidateSha256)) {
        throw 'The operator request does not match the approved NuGet qualification.'
    }
    if ((Get-FileHash -LiteralPath $manifestPath -Algorithm SHA256).Hash -ne $request.manifestSha256 -or
        (Get-FileHash -LiteralPath $candidatePath -Algorithm SHA256).Hash -ne $pins.candidateSha256) {
        throw 'Bootstrap qualification manifest SHA-256 mismatch.'
    }
    $manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
    $source = $manifest.compatibility | Where-Object version -ceq $request.targetVersion
    if ($source.sha256 -cne $request.sourceSha256 -or $source.uri -cne $request.sourceUrl -or
        $manifest.visualStudio.sdkVersion -cne $request.sentinel.sdk) {
        throw 'Bootstrap qualification source or SDK differs from the provisioning manifest.'
    }
    $candidate = Get-Content -LiteralPath $candidatePath -Raw | ConvertFrom-Json
    if ($candidate.status -cne 'candidate' -or $candidate.probeTarget -cne $request.targetVersion -or
        $candidate.buildMode -cne $request.buildMode -or $candidate.version -cne $request.bootstrap -or
        $candidate.architecture -cne $request.bootstrapArchitecture -or
        $candidate.hostedPackage.file -cne $pins.package.file -or
        $candidate.hostedPackage.uri -cne $pins.package.uri -or
        $candidate.hostedPackage.sha256 -cne $pins.package.sha256 -or
        $candidate.installer.publisher -cne $pins.publisher -or
        $candidate.pythonExeSha256 -cne $pins.pythonExeSha256 -or
        $candidate.pythonDllSha256 -cne $pins.pythonDllSha256) {
        throw 'Bootstrap qualification pins differ from the request.'
    }
    return @{ Request = $request; Candidate = $candidate }
}

function Test-PsubBootstrapQualificationFiles {
    param([string]$Path, $Candidate)

    $dll = Join-Path (Split-Path -Parent $Path) 'python314.dll'
    if ((Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash -ne $Candidate.pythonExeSha256 -or
        (Get-FileHash -LiteralPath $dll -Algorithm SHA256).Hash -ne $Candidate.pythonDllSha256) {
        throw 'Bootstrap qualification executable or DLL SHA-256 mismatch.'
    }
}
