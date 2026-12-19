#requires -Version 5.1
#requires -RunAsAdministrator
[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [string]$WorkRoot,
    [ValidateSet('Toolchain', 'All')]
    [string]$Stage = 'All',
    [switch]$TestCompatibility
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$manifest = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'windows-build-tools.json') -Raw | ConvertFrom-Json
if ($TestCompatibility -and $Stage -ne 'All') {
    throw '-TestCompatibility requires the All stage.'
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
    $verification = [ordered]@{ file = $Artifact.file; uri = $Artifact.uri; sha256 = $digest; cached = $cached }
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
    $version = & $Path -B -I -c 'import platform,sys; print(sys.version.split()[0],platform.machine())'
    if ($LASTEXITCODE -ne 0 -or $version -ne "$($manifest.python.version) AMD64") {
        throw 'Bootstrap Python did not report the pinned version and x64 architecture.'
    }
}

function Invoke-CompatibilityProbe($Name, $Executable, [string[]]$Arguments, $Directory) {
    $output = Join-Path $Directory "$Name.log"
    # Native tools may write progress and warnings to stderr on Windows PowerShell.
    $ErrorActionPreference = 'Continue'
    & $Executable @Arguments > $output 2>&1
    $code = $LASTEXITCODE
    return [ordered]@{ exitCode = $code; log = "$Name.log" }
}

function Test-ReleaseCompatibility($Python, $Tar) {
    $results = New-Object 'System.Collections.Generic.List[object]'
    $evidence.compatibility = $results
    foreach ($release in $manifest.compatibility) {
        $version = $release.version
        $folder = Join-Path $log "compatibility-$version"
        $testRoot = Join-Path $temp "compatibility-$version"
        New-Item -ItemType Directory -Path $folder, $testRoot | Out-Null
        $result = [ordered]@{ target = $version; status = 'failed'; probes = [ordered]@{} }
        $results.Add($result)
        try {
            $archive = Get-VerifiedArtifact $release
            $result.probes.extract = Invoke-CompatibilityProbe 'extract' $Tar @('-xf', $archive, '-C', $testRoot) $folder
            if ($result.probes.extract.exitCode -ne 0) { throw 'Source extraction failed.' }
            $source = Join-Path $testRoot "Python-$version"
            $result.probes.externalsHelper = Invoke-CompatibilityProbe 'externals-helper' $Python @(
                '-B', (Join-Path $source 'PCbuild\get_external.py'), '--help') $folder
            $result.probes.layoutHelper = Invoke-CompatibilityProbe 'layout-helper' $Python @(
                '-B', (Join-Path $source 'PC\layout\main.py'), '--help') $folder

            $venv = Join-Path $testRoot 'doc-venv'
            $result.probes.venv = Invoke-CompatibilityProbe 'venv' $Python @('-B', '-I', '-m', 'venv', $venv) $folder
            if ($result.probes.venv.exitCode -ne 0) { throw 'Documentation venv creation failed.' }
            $docPython = Join-Path $venv 'Scripts\python.exe'
            $requirements = Join-Path $source 'Doc\requirements.txt'
            $result.probes.requirements = Invoke-CompatibilityProbe 'requirements' $docPython @(
                '-I', '-m', 'pip', '--disable-pip-version-check', '--no-cache-dir', 'install', '-r', $requirements) $folder
            if ($result.probes.requirements.exitCode -ne 0) { throw 'Documentation requirements installation failed.' }
            $result.probes.compatSetuptools = Invoke-CompatibilityProbe 'setuptools' $docPython @(
                '-I', '-m', 'pip', '--disable-pip-version-check', '--no-cache-dir', 'install', 'setuptools<81') $folder
            $result.probes.pkgResources = Invoke-CompatibilityProbe 'pkg-resources' $docPython @(
                '-I', '-c', 'import pkg_resources') $folder
            $result.probes.pipCheck = Invoke-CompatibilityProbe 'pip-check' $docPython @('-I', '-m', 'pip', 'check') $folder
            $result.probes.freeze = Invoke-CompatibilityProbe 'pip-freeze' $docPython @('-I', '-m', 'pip', 'freeze') $folder
            $result.probes.sphinxVersion = Invoke-CompatibilityProbe 'sphinx-version' $docPython @('-I', '-m', 'sphinx', '--version') $folder
            $result.probes.documentation = Invoke-CompatibilityProbe 'documentation' $docPython @(
                '-I', '-m', 'sphinx', '-b', 'dummy', '-j', '2', (Join-Path $source 'Doc'), (Join-Path $testRoot 'docs')) $folder
            if (@($result.probes.Values | Where-Object { $_.exitCode -ne 0 }).Count -gt 0) {
                throw 'One or more compatibility probes failed.'
            }
            $result.status = 'passed'
        } catch {
            $result.error = $_.Exception.Message
        } finally {
            Remove-Item -LiteralPath $testRoot -Recurse -Force
        }
        Write-Host "Python $version compatibility: $($result.status). Logs: $folder"
    }
    if (@($results | Where-Object status -ne 'passed').Count -gt 0) { throw 'Bootstrap compatibility checks failed. See the per-release logs.' }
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
    if (-not (Test-Path (Join-Path $tools 'lib\arm64ec\chkstk_arm64ec.obj'))) { throw 'MSVC ARM64EC support files are missing.' }
    $probeSource = Join-Path $temp 'arm64ec.c'
    $probeObject = Join-Path $temp 'arm64ec.obj'
    Set-Content -LiteralPath $probeSource -Encoding ASCII -Value 'int psub_arm64ec_probe(void) { return 0; }'
    $armCompiler = Join-Path $tools 'bin\Hostx64\arm64\cl.exe'
    $evidence.arm64ec = Invoke-CompatibilityProbe 'arm64ec-compile' $armCompiler @(
        '/nologo', '/c', '/arm64EC', "/Fo$probeObject", $probeSource) $log
    if ($evidence.arm64ec.exitCode -ne 0 -or -not (Test-Path -LiteralPath $probeObject)) {
        throw 'MSVC could not compile an ARM64EC smoke-test object.'
    }
    $machine = [BitConverter]::ToUInt16([IO.File]::ReadAllBytes($probeObject), 0)
    if ($machine -ne 0xA641) { throw 'The smoke-test object is not ARM64EC.' }
    $evidence.arm64ec.machine = 'A641'
    $evidence.msvc = $env:VCToolsVersion
    $evidence.msbuild = (& MSBuild.exe -nologo -version | Select-Object -Last 1)
    if ($LASTEXITCODE -ne 0) { throw 'MSBuild version check failed.' }
    $evidence.psubDiscovery = 'Visual Studio, vcvars64, and requested SDK verified'

    if ($Stage -eq 'All') {
        $package = Get-VerifiedArtifact $manifest.python.installer
        $pythonRoot = Join-Path $env:ProgramFiles $manifest.python.directory
        $python = Join-Path $pythonRoot 'python.exe'
        if (Test-IsWindowsAppsPythonAlias -Path $python) { throw 'Bootstrap path resolves to an unsupported Windows Apps alias.' }
        if (Test-Path -LiteralPath $python) {
            Test-BootstrapPython $python
            $actions.Add(@{ name = 'Python'; action = 'already-compliant' })
        } else {
            Invoke-Installer 'Python' $package @('/quiet', '/norestart',
                ('/log "{0}"' -f (Join-Path $log 'python-install.log')),
                'InstallAllUsers=1', ('TargetDir="{0}"' -f $pythonRoot),
                'Include_pip=1', 'Include_launcher=0', 'Include_test=0', 'Include_doc=0', 'Include_tcltk=0', 'PrependPath=0')
            Test-BootstrapPython $python
        }
        $probe = Join-Path $temp 'venv-probe'
        & $python -B -I -m venv $probe
        if ($LASTEXITCODE -ne 0) { throw 'Bootstrap Python could not create a documentation venv.' }
        $evidence.venvPip = (& (Join-Path $probe 'Scripts\python.exe') -I -m pip --version)
        if ($LASTEXITCODE -ne 0) { throw 'pip failed inside the venv.' }
        $tls = 'import ssl, urllib.request; ctx=ssl.create_default_context(); assert ctx.check_hostname and ctx.verify_mode==ssl.CERT_REQUIRED; print(urllib.request.urlopen(urllib.request.Request(''https://www.python.org/'',method=''HEAD''),context=ctx,timeout=20).status)'
        $evidence.tlsStatus = (& (Join-Path $probe 'Scripts\python.exe') -I -c $tls)
        if ($LASTEXITCODE -ne 0 -or $evidence.tlsStatus -ne '200') { throw 'Verified HTTPS to python.org failed in the venv.' }
        Remove-Item -LiteralPath $probe -Recurse -Force
        $evidence.bootstrapPython = @{
            path = $python
            version = $manifest.python.version
            architecture = 'x64'
            sha256 = (Get-FileHash -LiteralPath $python -Algorithm SHA256).Hash
        }
        if ($TestCompatibility) { Test-ReleaseCompatibility $python $tar }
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
