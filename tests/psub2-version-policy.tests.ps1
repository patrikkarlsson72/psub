#requires -Version 5.1

param([string]$TestRoot = [IO.Path]::GetTempPath(), [string]$Python, [string]$Archive313)

$ErrorActionPreference = 'Stop'
$scriptDir = Join-Path (Split-Path -Parent $PSScriptRoot) 'Script'
$script:SourceValidatorPath = Join-Path $scriptDir 'psub_validation.py'
. (Join-Path $scriptDir 'PythonVersionPolicy.ps1')
$root = Join-Path $TestRoot "PSUB2 version fixtures $([guid]::NewGuid().ToString('N'))"
$null = New-Item -ItemType Directory -Path $root
$exe = Join-Path $root 'custom python.exe'
'Interpreter fixture' | Set-Content -LiteralPath $exe
function Get-FixtureProbe {
    param([int[]]$Number, [string]$Platform = 'win-amd64', [int]$Bits = 64, [string]$Level = 'final')
    {
        $identity = @{
            implementation = 'cpython'
            version = $Number + @($Level, 0)
            platform = $Platform
            bits = $Bits
        }
        @{ ExitCode = 0; Output = $identity | ConvertTo-Json -Compress }
    }.GetNewClosure()
}
function Assert-Equal($Actual, $Expected, $Label) {
    if ($Actual -ne $Expected) { throw "$Label expected [$Expected], got [$Actual]." }
}
$referenceProbe = Get-FixtureProbe @(3,14,10)
$reference = Get-PsubBootstrapPython -Path ('"' + $exe + '"') -Probe $referenceProbe
Assert-Equal $reference.Path $exe 'Explicit custom executable'
Assert-Equal $reference.Version 'Python 3.14.10' 'Bootstrap version'
Assert-Equal $reference.Architecture 'x64' 'Bootstrap architecture'
$bootstrap312 = Get-PsubBootstrapPython -Path $exe -Probe (Get-FixtureProbe @(3,12,10))
$bootstrap310 = Get-PsubBootstrapPython -Path $exe -Probe (Get-FixtureProbe @(3,10,11) win32 32)
$wrongPatch = Get-PsubBootstrapPython -Path $exe -Probe (Get-FixtureProbe @(3,14,11))
$wrongArch = Get-PsubBootstrapPython -Path $exe -Probe (Get-FixtureProbe @(3,14,10) win32 32)
$arm64 = Get-PsubBootstrapPython -Path $exe -Probe (Get-FixtureProbe @(3,14,10) win-arm64 64)
$beta = Get-PsubBootstrapPython -Path $exe -Probe (Get-FixtureProbe @(3,14,10) win-amd64 64 beta)
$otherOs = Get-PsubBootstrapPython -Path $exe -Probe (Get-FixtureProbe @(3,14,10) linux-x86_64 64)
foreach ($case in @(
    @{ Bootstrap = $reference; Target = '3.12.16'; Archive = $true; Allowed = $true }
    @{ Bootstrap = $reference; Target = '3.12.16'; Archive = $false; Allowed = $true }
    @{ Bootstrap = $reference; Target = '3.11.18'; Archive = $false; Allowed = $true }
    @{ Bootstrap = $reference; Target = '3.11.18'; Archive = $true; Allowed = $false }
    @{ Bootstrap = $reference; Target = '3.11.99'; Archive = $false; Allowed = $false }
    @{ Bootstrap = $reference; Target = '3.12.15'; Archive = $false; Allowed = $false }
    @{ Bootstrap = $bootstrap312; Target = '3.11.18'; Archive = $false; Allowed = $true }
    @{ Bootstrap = $bootstrap312; Target = '3.12.17'; Archive = $true; Allowed = $true }
    @{ Bootstrap = $bootstrap310; Target = '3.10.22'; Archive = $false; Allowed = $true }
    @{ Bootstrap = $bootstrap310; Target = '3.10.22'; Archive = $true; Allowed = $false }
    @{ Bootstrap = $reference; Target = '3.13.18'; Archive = $true; Allowed = $true }
    @{ Bootstrap = $reference; Target = '3.13.18'; Archive = $false; Allowed = $true }
    @{ Bootstrap = $reference; Target = '3.13.17'; Archive = $true; Allowed = $false }
    @{ Bootstrap = $reference; Target = '3.13.19'; Archive = $false; Allowed = $false }
    @{ Bootstrap = $reference; Target = '3.13.18rc1'; Archive = $false; Allowed = $false }
    @{ Bootstrap = $wrongPatch; Target = '3.13.18'; Archive = $true; Allowed = $false }
    @{ Bootstrap = $wrongArch; Target = '3.13.18'; Archive = $true; Allowed = $false }
    @{ Bootstrap = $bootstrap312; Target = '3.13.18'; Archive = $true; Allowed = $false }
    @{ Bootstrap = $bootstrap312; Target = '3.13.18'; Archive = $false; Allowed = $false }
    @{ Bootstrap = $wrongPatch; Target = '3.12.16'; Archive = $true; Allowed = $false }
    @{ Bootstrap = $wrongArch; Target = '3.12.16'; Archive = $true; Allowed = $false }
    @{ Bootstrap = $arm64; Target = '3.12.16'; Archive = $true; Allowed = $false }
    @{ Bootstrap = $beta; Target = '3.12.16'; Archive = $true; Allowed = $false }
    @{ Bootstrap = $otherOs; Target = '3.12.16'; Archive = $true; Allowed = $false }
)) {
    $decision = Test-PsubVersionCompatibility $case.Bootstrap $case.Target -Unattended:$case.Archive
    Assert-Equal $decision.IsValid $case.Allowed "$($case.Bootstrap.Version) / $($case.Bootstrap.Architecture) -> $($case.Target), archive=$($case.Archive)"
    Assert-Equal $decision.TargetVersion $case.Target 'Target version retained'
}

foreach ($alias in 'C:\Users\Me\AppData\Local\Microsoft\WindowsApps\python.exe',
                   'C:/Users/Me/AppData/Local/Microsoft/WindowsApps/Vendor/python.exe') {
    try {
        Get-PsubBootstrapPython -Path $alias -Probe { throw 'Probe ran for an alias.' }
        throw 'Alias was accepted.'
    } catch {
        if ($_.Exception.Message -notmatch 'WindowsApps aliases are unsupported') { throw }
    }
}

$previousLocalAppData = $env:LOCALAPPDATA
try {
    $env:LOCALAPPDATA = $root
    foreach ($name in 'Python314','Python312') {
        $directory = New-Item -ItemType Directory -Path (Join-Path $root "Programs/Python/$name") -Force
        'Interpreter fixture' | Set-Content -LiteralPath (Join-Path $directory.FullName 'python.exe')
    }
    $discoveryProbe = {
        param($path, $arguments)
        if ($path -match 'Python314') { return & $referenceProbe }
        if ($path -match 'Python312') { return & (Get-FixtureProbe @(3,12,10)) }
        return @{ ExitCode = 1 }
    }
    $found = @(Find-PsubBootstrapPython -TargetVersion '3.12.16' -Unattended -Probe $discoveryProbe)
    Assert-Equal $found[0].Version 'Python 3.14.10' 'Preferred reference bootstrap'
    $found = @(Find-PsubBootstrapPython -TargetVersion '3.11.18' -Unattended -Probe $discoveryProbe)
    Assert-Equal $found[0].Version 'Python 3.12.10' 'Target-filtered fallback'
} finally {
    $env:LOCALAPPDATA = $previousLocalAppData
}

$sourceRoot = Join-Path $root 'manually renamed tree'
foreach ($directory in 'Include','PCbuild','Tools/msi','Doc') {
    $null = New-Item -ItemType Directory -Path (Join-Path $sourceRoot $directory) -Force
}
@'
#define PY_MAJOR_VERSION 3
#define PY_MINOR_VERSION 11
#define PY_MICRO_VERSION 18
#define PY_RELEASE_LEVEL PY_RELEASE_LEVEL_FINAL
'@ | Set-Content -LiteralPath (Join-Path $sourceRoot 'Include/patchlevel.h') -Encoding ASCII
'Fixture' | Set-Content -LiteralPath (Join-Path $sourceRoot 'Doc/requirements.txt')
$target = Get-PsubSourceVersion -SourceRoot $sourceRoot
Assert-Equal $target.Version '3.11.18' 'Manual patchlevel'
Assert-Equal $target.PreferHtmlDocs $true '3.11 HTML route'

# Load just the GUI's helper functions without starting a browser or server.
$tokens = $errors = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile(
    (Join-Path $scriptDir 'Build-PythonRelease-UI-Simple.ps1'), [ref]$tokens, [ref]$errors)
Assert-Equal $errors.Count 0 'GUI parse errors'
foreach ($name in 'Get-UiVersionDecision','Get-UiTargetVersion','Test-CPythonSourceDirectory','Invoke-PrerequisitesHandler') {
    $node = $ast.Find({
        param($child)
        $child -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $child.Name -eq $name
    }, $true)
    . ([scriptblock]::Create($node.Extent.Text))
}
& {
    function Get-PsubBootstrapPython { $reference }
    $gui = Get-UiVersionDecision -InputData @{ BootstrapPython = $exe; SourcePath = $sourceRoot }
    $cli = Test-PsubVersionCompatibility -Bootstrap $reference -TargetVersion $target.Version
    Assert-Equal $gui.IsValid $cli.IsValid 'Manual GUI/CLI decision'
    Assert-Equal $gui.Message $cli.Message 'Manual GUI/CLI message'
    Assert-Equal $gui.TargetVersion '3.11.18' 'GUI manual target'
    $pending = Get-UiVersionDecision -InputData @{ BootstrapPython = $exe }
    Assert-Equal $pending.TargetVersion '' 'No target chosen'
    if ($pending.Message -notmatch 'Select a CPython target') { throw 'Discovery declared a pair ready.' }

    function Test-VisualStudio { @{ Installed = $true } }
    function Test-MSVCToolchains { @{ AllPresent = $true } }
    function Test-WindowsSDK { @{ Installed = $true } }
    function Test-EnterpriseSslSupport { @{} }
    function Test-Git { @{} }
    function Get-RequestBody { $selection | ConvertTo-Json -Compress }
    function Send-JsonResponse { param($Context, $Data) $Data }
    $selection = @{ BootstrapPython = $exe }
    Assert-Equal (Invoke-PrerequisitesHandler).AllReady $false 'GUI readiness without a target'
    $selection.SourcePath = $sourceRoot
    Assert-Equal (Invoke-PrerequisitesHandler).AllReady $true 'GUI readiness for the selected manual pair'
}

if ($Python -and $Archive313 -and $env:OS -ne 'Windows_NT') {
    # Exercise the real CLI with a Windows identity for an unqualified bootstrap pair.
    $wrapper = Join-Path $root 'bootstrap-fixture'
    $realPython = (Resolve-Path -LiteralPath $Python).ProviderPath
    @"
#!/bin/sh
if [ "`$3" = "-c" ]; then
    printf '%s\n' '{"implementation":"cpython","version":[3,12,10,"final",0],"platform":"win-amd64","bits":64}'
    exit 0
fi
exec "$realPython" "`$@"
"@ | Set-Content -LiteralPath $wrapper -Encoding ASCII
    & chmod +x $wrapper
    $sha = (Get-FileHash -LiteralPath $Archive313).Hash
    $log = Join-Path $root 'blocked-313.log'
    $shell = (Get-Process -Id $PID).Path
    $arguments = @('-NoProfile','-NonInteractive','-File',(Join-Path $scriptDir 'Build-PythonRelease.ps1'),
        '-Unattended','-ArchivePath',$Archive313,'-ExpectedSha256',$sha,'-BootstrapPython',$wrapper,
        '-ReleaseRoot',(Join-Path $root 'out'),'-LogPath',$log)
    & $shell @arguments
    Assert-Equal $LASTEXITCODE 1 'CLI denied the unqualified 3.13 pair'
    $receipt = Get-Content -LiteralPath "$log.result.json" -Raw | ConvertFrom-Json
    Assert-Equal $receipt.stage 'version-policy' 'CLI stopped before toolchain'
    if ($receipt.targetVersion -notmatch '^3\.13\.\d+$') { throw 'Expected a verified 3.13 archive.' }
    Assert-Equal $receipt.bootstrapVersion 'Python 3.12.10' 'Independent bootstrap receipt'
    & {
        function Test-SourceArchivePath { @{ IsValid = $true } }
        function Test-ExpectedSha256Value { param($Value) @{ IsValid = $true; Normalized = $Value } }
        $gui = Get-UiVersionDecision -InputData @{ BootstrapPython = $wrapper; ArchivePath = $Archive313; ExpectedSha256 = $sha }
        Assert-Equal $gui.IsValid $false 'GUI denied the unqualified 3.13 pair'
        Assert-Equal $gui.Message $receipt.message 'Archive GUI/CLI message'
        Assert-Equal $gui.TargetVersion $receipt.targetVersion 'Verified archive target agreement'
    }
}
Write-Host "PSUB2-C version policy fixtures passed. Fixture directory: $root"
