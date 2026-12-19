#requires -Version 5.1
#requires -RunAsAdministrator
[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [string]$WorkRoot,
    [ValidateSet('Toolchain', 'All')]
    [string]$Stage = 'All',
    [string]$BootstrapManifest
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$manifest = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'windows-build-tools.json') -Raw | ConvertFrom-Json
$bootstrap = $null
if ($Stage -eq 'All') {
    if (-not $BootstrapManifest) { throw 'Supply the local enterprise-approved Python package manifest.' }
    $bootstrap = Get-Content -LiteralPath $BootstrapManifest -Raw | ConvertFrom-Json
    if ($bootstrap.version -notmatch '^3\.12\.\d+$' -or
        [version]$bootstrap.version -lt [version]$manifest.python.minimumVersion) {
        throw "The approved bootstrap must be Python 3.12 at or above $($manifest.python.minimumVersion)."
    }
    if ($bootstrap.kind -notin 'archive', 'exe', 'msi' -or
        $bootstrap.package.file -notmatch '^[A-Za-z0-9][A-Za-z0-9._+\-]*$' -or
        $bootstrap.package.sha256 -notmatch '^[0-9A-Fa-f]{64}$' -or
        $bootstrap.pythonRelativePath -notmatch '^(?:[A-Za-z0-9_-]+[\\/])*python\.exe$') {
        throw 'Invalid enterprise bootstrap manifest fields.'
    }
    if ($bootstrap.kind -ne 'archive' -and -not $bootstrap.package.publisher) {
        throw 'A signed bootstrap installer requires its expected publisher.'
    }
}

$root = [IO.Path]::GetFullPath($WorkRoot)
$cache = Join-Path $root 'cache'
$log = Join-Path $root ('runs\' + [guid]::NewGuid().ToString('N'))
$temp = Join-Path $log 'temp'
New-Item -ItemType Directory -Force -Path $cache, $temp | Out-Null
$previousTemporaryPaths = @($env:TEMP, $env:TMP)
$env:TEMP = $temp
$env:TMP = $temp
$downloadResults = New-Object 'System.Collections.Generic.List[object]'
$actions = New-Object 'System.Collections.Generic.List[object]'
$start = Get-Date
$systemDrive = $env:SystemDrive.TrimEnd(':')
$drive = [IO.Path]::GetPathRoot($root).TrimEnd('\', ':')
$evidence = [ordered]@{
    stage = $Stage
    status = 'failed'
    startedUtc = $start.ToUniversalTime().ToString('o')
    workFreeBytesBefore = (Get-PSDrive -Name $drive).Free
    systemFreeBytesBefore = (Get-PSDrive -Name $systemDrive).Free
    actions = $actions
    artifacts = $downloadResults
}
$exitCode = 1
$lock = $null

function Get-VerifiedArtifact($Artifact) {
    $file = Join-Path $cache $Artifact.file
    $cached = Test-Path -LiteralPath $file
    if ($cached) {
        $download = $file
    } else {
        if (-not $Artifact.uri -or ([uri]$Artifact.uri).Scheme -ne 'https') {
            throw "Supply the approved file in the cache or an HTTPS URL: $($Artifact.file)."
        }
        $download = Join-Path $temp $Artifact.file
        Invoke-WebRequest -UseBasicParsing -Uri $Artifact.uri -OutFile $download
    }
    $digest = (Get-FileHash -LiteralPath $download -Algorithm SHA256).Hash
    if ($digest -ne $Artifact.sha256) { throw "SHA-256 mismatch for $($Artifact.file)." }
    $verification = [ordered]@{ file = $Artifact.file; sha256 = $digest; cached = $cached }
    if ($Artifact.publisher) {
        $signature = Get-AuthenticodeSignature -LiteralPath $download
        if ($signature.Status -ne 'Valid' -or
            $signature.SignerCertificate.Subject -notmatch [regex]::Escape($Artifact.publisher)) {
            throw "Publisher verification failed for $($Artifact.file): $($signature.Status), $($signature.SignerCertificate.Subject)"
        }
        $verification.publisher = $Artifact.publisher
        $verification.signature = [string]$signature.Status
    } else {
        $verification.signature = 'Archive verified by pinned SHA-256'
    }
    $downloadResults.Add($verification)
    if (-not $cached) { Move-Item -LiteralPath $download -Destination $file }
    return $file
}

function Invoke-Installer($Name, $Path, [string[]]$Arguments) {
    $process = Start-Process -FilePath $Path -ArgumentList $Arguments -PassThru -Wait
    $actions.Add([ordered]@{ name = $Name; action = 'install'; exitCode = $process.ExitCode })
    if ($process.ExitCode -in 1641, 3010) {
        $evidence.status = 'restart-required'
        throw "$Name requires a restart before further provisioning."
    }
    if ($process.ExitCode -ne 0) { throw "$Name installer returned $($process.ExitCode)." }
}

function Find-VerifiedVisualStudio {
    $vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
    if (-not (Test-Path -LiteralPath $vswhere)) { return }
    $require = @('-products', '*', '-version', '[17.14,17.15)', '-format', 'json',
        '-requires') + @($manifest.visualStudio.components)
    $instances = & $vswhere @require | ConvertFrom-Json
    if ($LASTEXITCODE -ne 0) { throw "vswhere failed with exit code $LASTEXITCODE." }
    $instances | Where-Object {
        $_.isComplete -and $_.isLaunchable -and -not $_.isRebootRequired -and
        [version]$_.installationVersion -ge [version]$manifest.visualStudio.installationVersion
    } | Sort-Object { [version]$_.installationVersion } -Descending | Select-Object -First 1
}

function Test-GitVersion {
    $path = Join-Path $env:ProgramFiles 'Git\cmd\git.exe'
    if (-not (Test-Path -LiteralPath $path)) { return }
    $version = & $path --version
    if ($LASTEXITCODE -eq 0 -and $version -eq "git version $($manifest.git.version)") { return $path }
    throw "Existing Git version differs from the pin: $version. Review it before changing the installation."
}

function Test-BootstrapPython($Path) {
    $version = & $Path -B -I -c 'import struct,sys; print(sys.version.split()[0],struct.calcsize(chr(80))*8)'
    if ($LASTEXITCODE -ne 0 -or $version -ne "$($bootstrap.version) 64") {
        throw 'Bootstrap Python did not report the pinned version and x64 architecture.'
    }
}

try {
    $lock = [IO.File]::Open((Join-Path $root 'provisioning.lock'), 'OpenOrCreate', 'ReadWrite', 'None')
    $dotnet = (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full').Release
    if ($dotnet -lt $manifest.packaging.minimumNetFrameworkRelease) { throw '.NET Framework 4.8 or later is required.' }
    $evidence.netFrameworkRelease = $dotnet
    $tar = Join-Path $env:WINDIR 'System32\tar.exe'
    if (-not (Test-Path -LiteralPath $tar)) { throw 'Windows tar.exe is required.' }
    $evidence.tar = (& $tar --version | Select-Object -First 1)
    if ($LASTEXITCODE -ne 0) { throw 'Windows tar.exe failed its version check.' }

    $vs = Find-VerifiedVisualStudio
    if ($vs) {
        if (Test-Path -LiteralPath (Join-Path $cache $manifest.visualStudio.installer.file)) {
            $null = Get-VerifiedArtifact $manifest.visualStudio.installer
        }
        $actions.Add(@{ name = 'Visual Studio'; action = 'already-compliant' })
    } else {
        $installer = Get-VerifiedArtifact $manifest.visualStudio.installer
        $arguments = @('--quiet', '--wait', '--norestart', '--nocache', '--add', $manifest.visualStudio.workload)
        foreach ($component in $manifest.visualStudio.components) { $arguments += @('--add', $component) }
        Invoke-Installer 'Visual Studio' $installer $arguments
        $vs = Find-VerifiedVisualStudio
        if (-not $vs) { throw 'Visual Studio and its required components failed detection after installation.' }
    }
    $evidence.visualStudio = @{ product = $vs.productId; version = $vs.installationVersion }
    $sdk = Join-Path ${env:ProgramFiles(x86)} 'Windows Kits\10'
    $sdkVersion = $manifest.visualStudio.sdkVersion
    foreach ($path in "Include\$sdkVersion\um\Windows.h", "Lib\$sdkVersion\um\x64\kernel32.lib",
        "Lib\$sdkVersion\um\x86\kernel32.lib", "Lib\$sdkVersion\um\arm64\kernel32.lib", "bin\$sdkVersion\x64\signtool.exe") {
        if (-not (Test-Path (Join-Path $sdk $path))) { throw "Windows SDK prerequisite missing: $path" }
    }
    $evidence.sdkVersion = $sdkVersion

    $git = Test-GitVersion
    if ($git) {
        if (Test-Path -LiteralPath (Join-Path $cache $manifest.git.installer.file)) {
            $null = Get-VerifiedArtifact $manifest.git.installer
        }
        $actions.Add(@{ name = 'Git'; action = 'already-compliant' })
    } else {
        $installer = Get-VerifiedArtifact $manifest.git.installer
        Invoke-Installer 'Git' $installer @('/SP-', '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART',
            '/o:PathOption=Cmd', ('/LOG="{0}"' -f (Join-Path $log 'git-install.log')))
        $git = Test-GitVersion
        if (-not $git) { throw 'Git was not found after installation.' }
    }
    $gitDirectory = Split-Path -Parent $git
    $env:Path = "$gitDirectory;$env:Path"
    $evidence.git = (& git.exe --version)
    if ($LASTEXITCODE -ne 0) { throw 'Git failed its PATH check.' }

    foreach ($archive in $manifest.packaging.archives) { $null = Get-VerifiedArtifact $archive }

    # Import only the existing discovery helpers. Parsing the build script does not invoke its pipeline.
    $build = Join-Path (Split-Path -Parent $PSScriptRoot) 'Script\Build-PythonRelease.ps1'
    $tokens = $null
    $parseErrors = $null
    $ast = [System.Management.Automation.Language.Parser]::ParseFile($build, [ref]$tokens, [ref]$parseErrors)
    if ($parseErrors) { throw 'The existing PSUB CLI could not be parsed.' }
    $names = @('Get-VsWherePath', 'Get-InstalledWindowsSdkVersions', 'Resolve-WindowsSdkVersion',
        'Get-VisualStudioInstallations', 'Find-VisualStudioInstallation', 'Import-VisualStudioEnvironment',
        'Test-IsWindowsAppsPythonAlias')
    $definitions = @($ast.FindAll({
        param($node)
        $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -in $names
    }, $false))
    if ($definitions.Count -ne $names.Count) { throw 'PSUB discovery helpers changed. Review the provisioning probe.' }
    function Write-Info($Message) { Write-Host $Message }
    function Write-Err($Message) { Write-Warning $Message }
    . ([scriptblock]::Create(($definitions.Extent.Text -join [Environment]::NewLine)))
    $detected = Find-VisualStudioInstallation
    if (-not $detected -or $detected.Path -ne $vs.installationPath -or
        (Resolve-WindowsSdkVersion -RequestedVersion $sdkVersion) -ne $sdkVersion) {
        throw 'PSUB did not select the verified Visual Studio and SDK.'
    }
    Import-VisualStudioEnvironment -Install $detected
    if ($env:VCToolsVersion -notmatch '^14\.(3\d|4\d)\.') { throw 'Expected MSVC v143 after importing vcvars64.' }
    $tools = Join-Path $vs.installationPath ("VC\Tools\MSVC\" + $env:VCToolsVersion.TrimEnd('\'))
    foreach ($target in 'x64', 'x86', 'arm64') {
        if (-not (Test-Path (Join-Path $tools "bin\Hostx64\$target\cl.exe"))) { throw "Compiler for $target is missing." }
    }
    $evidence.msvc = $env:VCToolsVersion
    $evidence.msbuild = (& MSBuild.exe -nologo -version | Select-Object -Last 1)
    if ($LASTEXITCODE -ne 0) { throw 'MSBuild version check failed.' }
    $evidence.psubDiscovery = 'Visual Studio, vcvars64, and requested SDK verified'

    if ($Stage -eq 'All') {
        $package = Get-VerifiedArtifact $bootstrap.package
        $pythonRoot = Join-Path $root ("bootstrap\python-" + $bootstrap.version)
        $python = Join-Path $pythonRoot $bootstrap.pythonRelativePath
        if (Test-IsWindowsAppsPythonAlias -Path $python) { throw 'Bootstrap path resolves to an unsupported Windows Apps alias.' }
        if (Test-Path -LiteralPath $python) {
            Test-BootstrapPython $python
            $actions.Add(@{ name = 'Python'; action = 'already-compliant' })
        } else {
            New-Item -ItemType Directory -Force -Path (Split-Path -Parent $pythonRoot) | Out-Null
            if ($bootstrap.kind -eq 'archive') {
                if (Test-Path -LiteralPath $pythonRoot) { throw 'Bootstrap destination already exists. Inspect it before retrying.' }
                $staged = Join-Path $temp 'python-archive'
                New-Item -ItemType Directory -Path $staged | Out-Null
                & $tar -xf $package -C $staged
                $actions.Add(@{ name = 'Python'; action = 'extract'; exitCode = $LASTEXITCODE })
                if ($LASTEXITCODE -ne 0) { throw 'Bootstrap Python extraction failed.' }
                Test-BootstrapPython (Join-Path $staged $bootstrap.pythonRelativePath)
                Move-Item -LiteralPath $staged -Destination $pythonRoot
            } else {
                $installArgs = @($bootstrap.arguments | ForEach-Object { $_.Replace('{InstallRoot}', $pythonRoot) })
                if ($bootstrap.kind -eq 'msi') {
                    $msiLog = Join-Path $log 'python-install.log'
                    Invoke-Installer 'Python' (Join-Path $env:WINDIR 'System32\msiexec.exe') (
                        @('/i', ('"{0}"' -f $package), '/qn', '/norestart', '/l*v', ('"{0}"' -f $msiLog)) + $installArgs)
                } else {
                    Invoke-Installer 'Python' $package $installArgs
                }
                Test-BootstrapPython $python
            }
        }
        $probe = Join-Path $temp 'venv-probe'
        & $python -B -I -m venv $probe
        if ($LASTEXITCODE -ne 0) { throw 'Bootstrap Python could not create a documentation venv.' }
        $evidence.venvPip = (& (Join-Path $probe 'Scripts\python.exe') -I -m pip --version)
        if ($LASTEXITCODE -ne 0) { throw 'pip failed inside the venv.' }
        Remove-Item -LiteralPath $probe -Recurse -Force
        $evidence.bootstrapPython = @{
            path = $python
            version = $bootstrap.version
            architecture = 'x64'
            sha256 = (Get-FileHash -LiteralPath $python -Algorithm SHA256).Hash
        }
    }

    $evidence.status = 'passed'
    $exitCode = 0
} catch {
    $evidence.error = $_.Exception.Message
    Write-Warning $evidence.error
    if ($evidence.status -eq 'restart-required') { $exitCode = 3010 }
} finally {
    if ($lock) { $lock.Dispose() }
    $env:TEMP, $env:TMP = $previousTemporaryPaths
    $evidence.exitCode = $exitCode
    $evidence.workFreeBytesAfter = (Get-PSDrive -Name $drive).Free
    $evidence.systemFreeBytesAfter = (Get-PSDrive -Name $systemDrive).Free
    $evidence.elapsedSeconds = [math]::Round(((Get-Date) - $start).TotalSeconds)
    $evidence | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $log 'evidence.json') -Encoding UTF8
    Write-Host "Provisioning $($evidence.status). Evidence: $log"
}
exit $exitCode
