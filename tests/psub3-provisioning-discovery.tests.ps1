#requires -Version 5.1

$ErrorActionPreference = 'Stop'
$repository = Split-Path -Parent $PSScriptRoot
$scriptDirectory = Join-Path $repository 'Script'
. (Join-Path $repository 'provisioning/PsubProvisioningDiscovery.ps1')
. (Join-Path $scriptDirectory 'PythonVersionPolicy.ps1')

function Assert-Fails($Operation, [string]$Message) {
    try {
        & $Operation
    } catch {
        if ($_.Exception.Message -like "*$Message*") { return }
        throw
    }
    throw "Expected failure containing: $Message"
}

$root = Join-Path ([IO.Path]::GetTempPath()) "PSUB discovery $([guid]::NewGuid().ToString('N'))"
$null = New-Item -ItemType Directory -Path $root
$oldTools = $env:VCToolsVersion
try {
    $fixture = Join-Path $root 'discovery.ps1'
    $definitions = Get-PsubProvisioningDiscoveryScript (Join-Path $scriptDirectory 'Build-PythonRelease.ps1')
    $definitions.ToString() + "`nthrow 'The build entry point must not run.'" |
        Set-Content -LiteralPath $fixture -Encoding UTF8
    . (Get-PsubProvisioningDiscoveryScript $fixture)

    Add-Content -LiteralPath $fixture -Value 'function Get-VsWherePath {}'
    Assert-Fails { Get-PsubProvisioningDiscoveryScript $fixture } "named 'Get-VsWherePath'; found 2"
    'function Outer { function Get-VsWherePath {} }' | Set-Content -LiteralPath $fixture
    Assert-Fails { Get-PsubProvisioningDiscoveryScript $fixture } "named 'Get-VsWherePath'; found 0"
    'function Unclosed {' | Set-Content -LiteralPath $fixture
    Assert-Fails { Get-PsubProvisioningDiscoveryScript $fixture } 'could not be parsed'

    # Run the production initialization in script scope with its real parameter block.
    # Leave installers and the Windows toolchain probes out of the fixture.
    $tokens = $null
    $errors = $null
    $provisioner = Join-Path $repository 'provisioning/Provision-WindowsBuildEnvironment.ps1'
    $ast = [System.Management.Automation.Language.Parser]::ParseFile($provisioner, [ref]$tokens, [ref]$errors)
    if ($errors) { throw 'Could not parse the provisioning script.' }
    $initialization = [regex]::Match($ast.Extent.Text, '(?ms)^    \$script:LogPath = .*?(?=^    \$detected = )')
    if (-not $initialization.Success) { throw 'Could not locate discovery initialization.' }
    $stageFixture = Join-Path $root 'discovery-stage.ps1'
    $body = @'
$ErrorActionPreference = 'Stop'
$log = Join-Path $WorkRoot $Stage
$null = New-Item -ItemType Directory -Path $log
'@
    $probe = @'
$shellName = if ($PSVersionTable.PSEdition -eq 'Desktop') { 'powershell.exe' } elseif ($env:OS -eq 'Windows_NT') { 'pwsh.exe' } else { 'pwsh' }
$shell = Join-Path $PSHOME $shellName
$native = Invoke-Cmd -Command $shell -Arguments @('-NoProfile', '-NonInteractive', '-Command', 'Write-Output PSUB-native-fixture')
if ($native.ExitCode -ne 0 -or (Get-Content -LiteralPath $native.StdoutPath -Raw).Trim() -ne 'PSUB-native-fixture') {
    throw 'Imported native runner could not capture fixture output.'
}
[pscustomobject]@{ Stage = $Stage; NativeLog = Split-Path -Leaf $native.StdoutPath }
'@
    @($ast.ParamBlock.Extent.Text, $body, $initialization.Value, $probe) |
        Set-Content -LiteralPath $stageFixture -Encoding UTF8
    foreach ($mode in 'Toolchain', 'All') {
        $result = & $stageFixture -WorkRoot $root -Stage $mode
        if ($result.Stage -ne $mode -or $result.NativeLog -ne "psub-discovery.log.01-$mode.stdout.log") {
            throw "Discovery did not preserve the provisioning mode '$mode'."
        }
    }

    $vs = Join-Path $root 'Visual Studio fixture'
    $vcvars = Join-Path $vs 'VC/Auxiliary/Build/vcvars64.bat'
    $null = New-Item -ItemType Directory -Path (Split-Path -Parent $vcvars) -Force
    'fixture only' | Set-Content -LiteralPath $vcvars
    $vswhereOutput = Join-Path $root 'vswhere.json'
    ConvertTo-Json -InputObject @(@{
        installationPath = $vs
        installationVersion = '17.14.38010.16'
        productId = 'Microsoft.VisualStudio.Product.BuildTools'
        catalog = @{ productLineVersion = '2022'; productDisplayVersion = '17.14.47' }
    }) | Set-Content -LiteralPath $vswhereOutput -Encoding UTF8

    & {
        function Get-VsWherePath { 'vswhere.exe' }
        function Get-InstalledWindowsSdkVersions { '10.0.26100.0' }
        function Invoke-Cmd($Command, $Arguments, [switch]$AllowNonzero, [switch]$PrivateStdout) {
            if ($Command -eq 'vswhere.exe' -and $AllowNonzero -and '-utf8' -in $Arguments) {
                return @{ ExitCode = 0; StdoutPath = $vswhereOutput }
            }
            if ($PrivateStdout -and $Arguments[0].Contains($vcvars)) {
                return @{ Output = "VCToolsVersion=14.44.35207`r`n" }
            }
            throw 'Unexpected discovery native command.'
        }
        $selected = Find-VisualStudioInstallation
        if (-not $selected -or $selected.Path -ne $vs -or $selected.Edition -ne 'BuildTools' -or
            (Resolve-WindowsSdkVersion '10.0.26100.0') -ne '10.0.26100.0') {
            throw 'Existing CLI did not select the fixture Visual Studio and SDK.'
        }
        Import-VisualStudioEnvironment -Install $selected
        if ($env:VCToolsVersion -ne '14.44.35207') { throw 'Fixture vcvars environment was not imported.' }
    }

    $python = Join-Path $root 'python.exe'
    'fixture only' | Set-Content -LiteralPath $python
    $identity = '{"implementation":"cpython","version":[3,14,10,"final",0],"platform":"win-amd64","bits":64}'
    function Invoke-PsubVersionProbe { @{ ExitCode = 0; Output = $identity } }
    Test-PsubProvisioningBootstrap -Path $python -ExpectedVersion '3.14.10'
    Assert-Fails { Test-PsubProvisioningBootstrap $python '3.14.11' } 'pinned final Windows x64 CPython version'
    $identity = $identity.Replace('"win-amd64","bits":64', '"win32","bits":32')
    Assert-Fails { Test-PsubProvisioningBootstrap $python '3.14.10' } 'pinned final Windows x64 CPython version'
    $identity = '{"implementation":"cpython","version":[3,14,10,"candidate",1],"platform":"win-amd64","bits":64}'
    Assert-Fails { Test-PsubProvisioningBootstrap $python '3.14.10' } 'pinned final Windows x64 CPython version'
    Assert-Fails {
        Test-PsubProvisioningBootstrap 'C:/Fixture/Microsoft/WindowsApps/python.exe' '3.14.10'
    } 'WindowsApps aliases are unsupported'

    Write-Output 'PSUB provisioning discovery fixtures passed.'
} finally {
    $env:VCToolsVersion = $oldTools
    Remove-Item -LiteralPath $root -Recurse -Force
}
