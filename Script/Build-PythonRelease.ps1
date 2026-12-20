#requires -Version 5.1

param(
    # Root of the extracted CPython source for the version you're building
    # Example: C:\src\Python-3.11.14\Python-3.11.14
    [string]$SourcePath = "C:\src\Python-3.11.14\Python-3.11.14",

    # Python used to run build helper scripts (3.10 or 3.12 recommended, NOT 3.13)
    [string]$BootstrapPython = "C:\Users\<User>\AppData\Local\Programs\Python\Python312\python.exe",

    # Name of the documentation venv folder inside SourcePath
    [string]$VenvName = "doc-venv",

    # Where to put the final release folder + zip
    [string]$ReleaseRoot = "C:\python-releases",

    # Windows SDK version to use
    [string]$WinSdkVersion = "10.0.19041.0",

    # Optional progress callback scriptblock for UI integration
    # Callback receives: [string]$Type ("info", "ok", "error", "step"), [string]$Message
    [scriptblock]$ProgressCallback = $null,

    # Optional build correlation id from UI
    [string]$BuildId = "",

    # Optional log file path
    [string]$LogPath = "",

    # Automatically capture a local evidence bundle after a successful build
    [bool]$CaptureEvidence = $true,

    # When true, evidence capture errors fail the overall build
    [bool]$FailOnEvidenceError = $false,

    # Require verified archive intake, output validation and Build Evidence
    [switch]$Unattended,

    [string]$ArchivePath = "",
    [string]$ExpectedSha256 = "",

    # Terminal JSON receipt. Defaults to <LogPath>.result.json
    [string]$StatusPath = "",

    # Wall-clock limit for each native command, including output capture
    [ValidateRange(1, 86400)]
    [int]$StageTimeoutSeconds = 7200
)

$ErrorActionPreference = "Stop"
$script:LogPath = $LogPath
$script:BuildStart = Get-Date
$script:SelectedVisualStudio = $null
$script:Stage = "preflight"
$script:NativeExitCode = $null
$script:NativeCommandIndex = 0
$script:FailureKind = $null
$script:TerminalWritten = $false
$isolatedEnvironment = @{}
$publishedDirectory = $null
$releaseCommitted = $false

function Write-Log {
    param(
        [string]$Level,
        [string]$Message
    )

    if ([string]::IsNullOrWhiteSpace($script:LogPath)) {
        return
    }

    try {
        $logDir = Split-Path -Parent $script:LogPath
        if ($logDir -and -not (Test-Path $logDir)) {
            New-Item -ItemType Directory -Path $logDir -Force | Out-Null
        }

        $entry = "{0} [{1}] {2}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Level, $Message
        Add-Content -LiteralPath $script:LogPath -Value $entry -Encoding UTF8
    } catch {
        # Logging must not break the build.
    }
}

function Write-Info($msg) {
    Write-Host "[INFO ] $msg" -ForegroundColor Cyan
    Write-Log -Level "INFO" -Message $msg
    if ($ProgressCallback) {
        & $ProgressCallback "info" $msg
    }
}

function Write-Ok($msg) {
    Write-Host "[ OK  ] $msg" -ForegroundColor Green
    Write-Log -Level "OK" -Message $msg
    if ($ProgressCallback) {
        & $ProgressCallback "ok" $msg
    }
}

function Write-Err($msg) {
    Write-Host "[FAIL] $msg" -ForegroundColor Red
    Write-Log -Level "FAIL" -Message $msg
    if ($ProgressCallback) {
        & $ProgressCallback "error" $msg
    }
}

function Write-Step($msg) {
    Write-Host "[STEP ] $msg" -ForegroundColor Yellow
    Write-Log -Level "STEP" -Message $msg
    if ($ProgressCallback) {
        & $ProgressCallback "step" $msg
    }
}

function Set-BuildStage {
    param([string]$Name, [string]$Message)

    $script:Stage = $Name
    $script:NativeExitCode = $null
    Write-Step $Message
}

function Write-BuildResult {
    param([string]$Result, [int]$ExitCode, [string]$Message)

    $json = [ordered]@{
        buildId = $BuildId
        result = $Result
        stage = $script:Stage
        exitCode = $ExitCode
        nativeExitCode = $script:NativeExitCode
        failureKind = $script:FailureKind
        message = $Message
        logPath = $script:LogPath
        releaseDirectory = if ($Result -eq "success") { $ReleaseDir } else { $null }
        releaseZip = if ($Result -eq "success") { $zipPath } else { $null }
        durationSeconds = [int]((Get-Date) - $script:BuildStart).TotalSeconds
    } | ConvertTo-Json -Compress

    if ($StatusPath) {
        # Publish one complete receipt. Never leave a partial JSON file at the result path.
        $temporaryPath = "$StatusPath.$([guid]::NewGuid()).tmp"
        try {
            Set-Content -LiteralPath $temporaryPath -Value $json -Encoding UTF8
            [IO.File]::Move($temporaryPath, $StatusPath)
        } finally {
            Remove-Item -LiteralPath $temporaryPath -Force -ErrorAction SilentlyContinue
        }
    }
    $script:TerminalWritten = $true
    Write-Log -Level "META" -Message $json
}

function Invoke-Cmd {
    param(
        [string]$Command,
        [string[]]$Arguments = @(),
        [string]$WorkingDirectory,
        [switch]$AllowNonzero,
        [switch]$PrivateStdout
    )

    $script:NativeExitCode = $null
    $script:NativeCommandIndex++
    $logBase = "$script:LogPath.$('{0:d2}' -f $script:NativeCommandIndex)-$script:Stage"
    $stdoutPath = "$logBase.stdout.log"
    $stderrPath = "$logBase.stderr.log"

    $info = New-Object System.Diagnostics.ProcessStartInfo
    $info.FileName = $Command
    $info.UseShellExecute = $false
    $info.RedirectStandardInput = $true
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    if ($WorkingDirectory) {
        $info.WorkingDirectory = $WorkingDirectory
    }
    $info.Arguments = ($Arguments | ForEach-Object {
        # Quote Windows argv values, including embedded quotes and trailing backslashes.
        '"' + ($_ -replace '(\\*)"', '$1$1\"' -replace '(\\+)$', '$1$1') + '"'
    }) -join ' '
    if ($Command -match '\.(bat|cmd)$') {
        # cmd /s removes the outer pair. Keep the executable path quoted inside it.
        $info.FileName = $env:COMSPEC
        # CPython's batch entry points compare the literal flags, including any quotes.
        $info.EnvironmentVariables["PSUB_STAGE_BATCH"] = $Command
        $info.Arguments = '/d /s /v:off /c ""%PSUB_STAGE_BATCH%" ' + ($Arguments -join ' ') + '"'
    } elseif ($PrivateStdout) {
        # This cmd.exe invocation takes a command string, not an argv array.
        $info.Arguments = $Arguments[0]
    }

    Write-Info "Running: $Command $($Arguments -join ' ')"
    if (-not $PrivateStdout) { Write-Info "Native stdout: $stdoutPath" }
    Write-Info "Native stderr: $stderrPath"
    $process = New-Object System.Diagnostics.Process
    $process.StartInfo = $info
    $stdout = $stderr = $null
    $started = $false
    $drained = $false
    try {
        $stdout = if ($PrivateStdout) {
            New-Object IO.MemoryStream
        } else {
            [IO.File]::Open($stdoutPath, 'CreateNew', 'Write', 'Read')
        }
        $stderr = [IO.File]::Open($stderrPath, 'CreateNew', 'Write', 'Read')
        $started = $process.Start()
        $process.StandardInput.Close()
        $copy = [Threading.Tasks.Task]::WhenAll([Threading.Tasks.Task[]]@(
            $process.StandardOutput.BaseStream.CopyToAsync($stdout),
            $process.StandardError.BaseStream.CopyToAsync($stderr)
        ))

        $clock = [Diagnostics.Stopwatch]::StartNew()
        while (-not $process.WaitForExit(100) -or -not $copy.Wait(100)) {
            if ($clock.Elapsed.TotalSeconds -ge $StageTimeoutSeconds) {
                if ($process.HasExited) { $script:NativeExitCode = $process.ExitCode }
                $script:FailureKind = "timeout"
                throw "Command timed out after $StageTimeoutSeconds seconds: $Command"
            }
        }
        $drained = $true
        $script:NativeExitCode = $process.ExitCode
        Write-Log -Level "META" -Message (@{
            stage = $script:Stage
            command = $Command
            nativeExitCode = $script:NativeExitCode
            stdout = if ($PrivateStdout) { $null } else { $stdoutPath }
            stderr = $stderrPath
        } | ConvertTo-Json -Compress)

        if ($script:NativeExitCode -ne 0 -and -not $AllowNonzero) {
            throw "Command failed with exit code ${script:NativeExitCode}: $Command. See native logs listed above."
        }
        return [pscustomobject]@{
            ExitCode = $script:NativeExitCode
            StdoutPath = if ($PrivateStdout) { $null } else { $stdoutPath }
            StderrPath = $stderrPath
            Output = if ($PrivateStdout) { $process.StandardOutput.CurrentEncoding.GetString($stdout.ToArray()) }
        }
    } finally {
        if ($started -and -not $drained -and -not $process.HasExited) {
            try {
                & "$env:SystemRoot\System32\taskkill.exe" /pid $process.Id /t /f 2>&1 | Out-Null
            } catch {
                # The process can finish while taskkill is running.
            }
            if (-not $process.WaitForExit(5000)) { $process.Kill() }
        }
        if ($stdout) { $stdout.Dispose() }
        if ($stderr) { $stderr.Dispose() }
        $process.Dispose()
    }
}

function Test-IsWindowsAppsPythonAlias {
    param([string]$Path)

    if ([string]::IsNullOrWhiteSpace($Path)) {
        return $false
    }

    return ($Path -match '(?i)\\AppData\\Local\\Microsoft\\WindowsApps\\python(?:3(?:\.\d+)?)?\.exe$')
}

function Get-VsWherePath {
    $candidates = @(
        "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe",
        "${env:ProgramFiles}\Microsoft Visual Studio\Installer\vswhere.exe"
    )

    foreach ($candidate in $candidates) {
        if ($candidate -and (Test-Path $candidate)) {
            return $candidate
        }
    }

    return $null
}

function Get-InstalledWindowsSdkVersions {
    $sdkPath = "${env:ProgramFiles(x86)}\Windows Kits\10\Include"
    if (-not (Test-Path $sdkPath)) {
        return @()
    }

    try {
        return @(
            Get-ChildItem -Path $sdkPath -Directory -ErrorAction SilentlyContinue |
                Where-Object { $_.Name -match '^\d+\.\d+\.\d+\.\d+$' } |
                Sort-Object {
                    try { [version]$_.Name } catch { [version]"0.0" }
                } -Descending |
                ForEach-Object { $_.Name }
        )
    } catch {
        return @()
    }
}

function Resolve-WindowsSdkVersion {
    param([string]$RequestedVersion)

    $installedVersions = @(Get-InstalledWindowsSdkVersions)
    if ($installedVersions.Count -eq 0) {
        return $RequestedVersion
    }

    if ($RequestedVersion -and ($installedVersions -contains $RequestedVersion)) {
        return $RequestedVersion
    }

    if ($RequestedVersion) {
        try {
            $fallback = $installedVersions | Where-Object { [version]$_ -ge [version]$RequestedVersion } | Select-Object -First 1
            if ($fallback) {
                return $fallback
            }
        } catch {
            # Ignore version parsing issues and fall back to latest installed.
        }
    }

    return $installedVersions[0]
}

function Get-VisualStudioInstallations {
    $installs = @()
    $vswhere = Get-VsWherePath

    if ($vswhere) {
        try {
            $result = Invoke-Cmd -Command $vswhere -Arguments @(
                "-products", "*", "-requires", "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-format", "json", "-utf8"
            ) -AllowNonzero
            $json = Get-Content -LiteralPath $result.StdoutPath -Raw -Encoding UTF8
            if ($result.ExitCode -eq 0 -and $json) {
                $parsed = $json | ConvertFrom-Json
                foreach ($item in @($parsed)) {
                    if (-not $item.installationPath) {
                        continue
                    }

                    $installationPath = $item.installationPath
                    $majorVersion = $null
                    if ($item.catalog -and $item.catalog.productLineVersion) {
                        $majorVersion = $item.catalog.productLineVersion
                    }
                    if (-not $majorVersion) {
                        try {
                            $majorVersion = switch (([version]$item.installationVersion).Major) {
                                16 { "2019" }
                                17 { "2022" }
                                default { $null }
                            }
                        } catch {
                            $majorVersion = $null
                        }
                    }

                    $displayName = $item.displayName
                    if (-not $displayName -and $item.catalog) {
                        $displayName = $item.catalog.productDisplayVersion
                    }

                    $edition = $null
                    if ($item.productId) {
                        $edition = ($item.productId -split '\.')[-1]
                    } elseif ($item.catalog -and $item.catalog.productLine) {
                        $edition = $item.catalog.productLine
                    }

                    $installs += [pscustomobject]@{
                        Path = $installationPath
                        Version = $item.catalog.productDisplayVersion
                        Product = $majorVersion
                        Edition = $edition
                        DisplayName = $displayName
                        InstanceId = $item.instanceId
                        VcVars = Join-Path $installationPath "VC\Auxiliary\Build\vcvars64.bat"
                    }
                }
            }
        } catch {
            if ($script:FailureKind -eq "timeout") { throw }
            Write-Info "vswhere detection failed: $($_.Exception.Message)"
        }
    }

    if (@($installs).Count -eq 0) {
        $legacyPaths = @(
            @{ Path = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\2019\Community"; Product = "2019"; Edition = "Community" },
            @{ Path = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\2019\Professional"; Product = "2019"; Edition = "Professional" },
            @{ Path = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\2019\Enterprise"; Product = "2019"; Edition = "Enterprise" },
            @{ Path = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\2022\Community"; Product = "2022"; Edition = "Community" },
            @{ Path = "${env:ProgramFiles}\Microsoft Visual Studio\2022\Community"; Product = "2022"; Edition = "Community" },
            @{ Path = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\2022\Professional"; Product = "2022"; Edition = "Professional" },
            @{ Path = "${env:ProgramFiles}\Microsoft Visual Studio\2022\Professional"; Product = "2022"; Edition = "Professional" },
            @{ Path = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\2022\Enterprise"; Product = "2022"; Edition = "Enterprise" },
            @{ Path = "${env:ProgramFiles}\Microsoft Visual Studio\2022\Enterprise"; Product = "2022"; Edition = "Enterprise" }
        )

        foreach ($legacy in $legacyPaths) {
            if (Test-Path $legacy.Path) {
                $installs += [pscustomobject]@{
                    Path = $legacy.Path
                    Version = $legacy.Product
                    Product = $legacy.Product
                    Edition = $legacy.Edition
                    DisplayName = "Visual Studio $($legacy.Product) $($legacy.Edition)"
                    InstanceId = $legacy.Path
                    VcVars = Join-Path $legacy.Path "VC\Auxiliary\Build\vcvars64.bat"
                }
            }
        }
    }

    return @($installs | Where-Object { $_.Product -in @("2019", "2022") } | Sort-Object {
        try { [version]$_.Version } catch {
            if ($_.Product -match '^\d{4}$') { [version]"$($_.Product).0" } else { [version]"0.0" }
        }
    } -Descending)
}

function Find-VisualStudioInstallation {
    foreach ($install in (Get-VisualStudioInstallations)) {
        if (Test-Path $install.VcVars) {
            return $install
        }
    }

    return $null
}

function Import-VisualStudioEnvironment {
    param(
        [Parameter(Mandatory = $true)]
        [psobject]$Install
    )

    if (-not (Test-Path $Install.VcVars)) {
        $errorMsg = "Visual Studio environment script not found at '$($Install.VcVars)'"
        Write-Err $errorMsg
        throw $errorMsg
    }

    Write-Info "Using Visual Studio installation: $($Install.DisplayName)"
    Write-Info "Visual Studio path         : $($Install.Path)"
    Write-Info "Visual Studio vcvars path  : $($Install.VcVars)"

    # Import vcvars64.bat into this PowerShell process so MSBuild, cl.exe, SDK paths, and
    # related Visual Studio variables are available to all later CPython build steps.
    $command = '/d /s /v:off /c ""' + $Install.VcVars + '" 1>&2 && set"'
    $result = Invoke-Cmd -Command $env:COMSPEC -Arguments @($command) -PrivateStdout
    $envOutput = $result.Output -split '\r?\n'

    foreach ($line in $envOutput) {
        $lineText = $line.ToString()
        $separatorIndex = $lineText.IndexOf('=')
        if ($separatorIndex -le 0) {
            continue
        }

        $name = $lineText.Substring(0, $separatorIndex)
        $value = $lineText.Substring($separatorIndex + 1)
        if ($name.StartsWith('=')) {
            continue
        }
        [System.Environment]::SetEnvironmentVariable($name, $value, "Process")
    }

    $script:SelectedVisualStudio = $Install
}

function Get-ExpectedDocHelpFilename {
    param([string]$SourceRoot)

    $patchlevelPath = Join-Path $SourceRoot "Include\patchlevel.h"
    if (-not (Test-Path $patchlevelPath)) {
        return $null
    }

    $content = Get-Content $patchlevelPath -Raw
    $major = ([regex]::Match($content, '#define\s+PY_MAJOR_VERSION\s+(\d+)')).Groups[1].Value
    $minor = ([regex]::Match($content, '#define\s+PY_MINOR_VERSION\s+(\d+)')).Groups[1].Value
    $micro = ([regex]::Match($content, '#define\s+PY_MICRO_VERSION\s+(\d+)')).Groups[1].Value
    $level = ([regex]::Match($content, '#define\s+PY_RELEASE_LEVEL\s+(PY_RELEASE_LEVEL_[A-Z]+)')).Groups[1].Value
    $serial = ([regex]::Match($content, '#define\s+PY_RELEASE_SERIAL\s+(\d+)')).Groups[1].Value

    if (-not $major -or -not $minor -or -not $micro) {
        return $null
    }

    $suffix = switch ($level) {
        "PY_RELEASE_LEVEL_ALPHA" { "a$serial" }
        "PY_RELEASE_LEVEL_BETA" { "b$serial" }
        "PY_RELEASE_LEVEL_GAMMA" { "rc$serial" }
        default { "" }
    }

    return "python$major$minor$micro$suffix.chm"
}

function Get-SourceVersionInfo {
    param([string]$SourceRoot)

    $patchlevelPath = Join-Path $SourceRoot "Include\patchlevel.h"
    if (-not (Test-Path $patchlevelPath)) {
        return $null
    }

    $content = Get-Content $patchlevelPath -Raw
    $major = ([regex]::Match($content, '#define\s+PY_MAJOR_VERSION\s+(\d+)')).Groups[1].Value
    $minor = ([regex]::Match($content, '#define\s+PY_MINOR_VERSION\s+(\d+)')).Groups[1].Value
    $micro = ([regex]::Match($content, '#define\s+PY_MICRO_VERSION\s+(\d+)')).Groups[1].Value
    $level = ([regex]::Match($content, '#define\s+PY_RELEASE_LEVEL\s+(PY_RELEASE_LEVEL_[A-Z]+)')).Groups[1].Value
    $serial = ([regex]::Match($content, '#define\s+PY_RELEASE_SERIAL\s+(\d+)')).Groups[1].Value

    if (-not $major -or -not $minor -or -not $micro) {
        return $null
    }

    $suffix = switch ($level) {
        "PY_RELEASE_LEVEL_ALPHA" { "a$serial" }
        "PY_RELEASE_LEVEL_BETA" { "b$serial" }
        "PY_RELEASE_LEVEL_GAMMA" { "rc$serial" }
        default { "" }
    }

    return [pscustomobject]@{
        Major = [int]$major
        Minor = [int]$minor
        Micro = [int]$micro
        Version = "$major.$minor.$micro$suffix"
        DocHelpFilename = "python$major$minor$micro$suffix.chm"
        PreferHtmlDocs = (([int]$major -gt 3) -or (([int]$major -eq 3) -and ([int]$minor -ge 11)))
    }
}

function Initialize-DocBuildCompatibility {
    param([string]$VenvPython)

    $check = "import importlib.util, sys; sys.exit(0 if importlib.util.find_spec('pkg_resources') else 1)"
    $result = Invoke-Cmd -Command $VenvPython -Arguments @("-c", $check) -AllowNonzero
    if ($result.ExitCode -ne 0) {
        Write-Info "Installing setuptools compatible with older Sphinx in the documentation venv..."
        Invoke-Cmd -Command $VenvPython -Arguments @("-m", "pip", "install", "setuptools<81") | Out-Null
        Invoke-Cmd -Command $VenvPython -Arguments @("-c", $check) | Out-Null
    }
}

function New-BuildReleaseDocumentation {
    param(
        [string]$SourceRoot,
        [string]$VenvPython
    )

    $docPath = Join-Path $SourceRoot "Doc"
    $versionInfo = Get-SourceVersionInfo -SourceRoot $SourceRoot
    if (-not $versionInfo) {
        $errorMsg = "Could not determine source version from Include\patchlevel.h."
        Write-Err $errorMsg
        throw $errorMsg
    }

    # Python 3.11+ installer packaging consumes HTML docs, while Python 3.10 still expects
    # compiled HTML Help. Choose the output format from Include\patchlevel.h.
    if ($versionInfo.PreferHtmlDocs) {
        $docOutputPath = Join-Path $docPath "build\html\index.html"
        if (Test-Path $docOutputPath) {
            Write-Ok "HTML documentation already available: $docOutputPath"
            return $docOutputPath
        }

        Initialize-DocBuildCompatibility -VenvPython $VenvPython

        Write-Step "Step 3.5/4: Building HTML documentation for MSI packaging..."
        Invoke-Cmd -Command "$docPath\make.bat" -Arguments @("html") -WorkingDirectory $docPath | Out-Null

        if (-not (Test-Path $docOutputPath)) {
            $errorMsg = "Expected HTML documentation was not created: '$docOutputPath'"
            Write-Err $errorMsg
            throw $errorMsg
        }

        Write-Ok "HTML documentation created: $docOutputPath"
        return $docOutputPath
    }

    $hhcPath = Join-Path $SourceRoot "externals\windows-installer\htmlhelp\hhc.exe"
    $docFilename = $versionInfo.DocHelpFilename
    if (-not $docFilename) {
        $errorMsg = "Could not determine expected CHM documentation filename from Include\patchlevel.h."
        Write-Err $errorMsg
        throw $errorMsg
    }

    $docOutputPath = Join-Path $docPath "build\htmlhelp\$docFilename"
    if (Test-Path $docOutputPath) {
        Write-Ok "Compiled HTML Help already available: $docOutputPath"
        return $docOutputPath
    }

    if (-not (Test-Path $hhcPath)) {
        $errorMsg = "HTML Help compiler not found at '$hhcPath'. Run Tools\\msi\\get_externals.bat or verify the htmlhelp external package."
        Write-Err $errorMsg
        throw $errorMsg
    }

    Initialize-DocBuildCompatibility -VenvPython $VenvPython

    Write-Step "Step 3.5/4: Building compiled HTML Help documentation..."
    $previousHtmlHelp = $env:HTMLHELP
    $env:HTMLHELP = $hhcPath
    try {
        Invoke-Cmd -Command "$docPath\make.bat" -Arguments @("htmlhelp") -WorkingDirectory $docPath | Out-Null
    } finally {
        $env:HTMLHELP = $previousHtmlHelp
    }

    if (-not (Test-Path $docOutputPath)) {
        $errorMsg = "Expected compiled documentation was not created: '$docOutputPath'"
        Write-Err $errorMsg
        throw $errorMsg
    }

    Write-Ok "Compiled HTML Help created: $docOutputPath"
    return $docOutputPath
}

function Invoke-ReleaseValidation {
    param([string[]]$Arguments)

    $validator = Join-Path $PSScriptRoot "psub_validation.py"
    $result = Invoke-Cmd -Command $BootstrapPython -Arguments (@("-I", "-B", $validator) + $Arguments) -AllowNonzero
    if ($result.ExitCode -ne 0) {
        $reason = (Get-Content -LiteralPath $result.StderrPath -Raw | Out-String).Trim()
        throw "Release validation failed (exit $($result.ExitCode)). $reason"
    }
    return $result
}

function Test-WindowsInstallerMetadata {
    param([string]$StageDir, [string]$TargetVersion)

    $parts = $TargetVersion.Split('.')
    $installerVersion = "{0}.{1}.{2}.0" -f $parts[0], $parts[1], (([int]$parts[2] * 1000) + 150)
    $bundle = Get-Item -LiteralPath (Join-Path $StageDir "python-$TargetVersion-amd64.exe")
    if ($bundle.VersionInfo.ProductVersion -ne $installerVersion -or
        $bundle.VersionInfo.FileVersion -ne $installerVersion) {
        throw "Unexpected bundle version: '$($bundle.FullName)'."
    }

    $installer = New-Object -ComObject WindowsInstaller.Installer
    foreach ($file in (Get-ChildItem -LiteralPath $StageDir -File -Filter "*.msi")) {
        $database = $installer.OpenDatabase($file.FullName, 0)
        $view = $database.OpenView("SELECT ``Value`` FROM ``Property`` WHERE ``Property`` = 'ProductVersion'")
        $null = $view.Execute()
        $record = $view.Fetch()
        $productVersion = if ($record) { $record.StringData(1) }
        $template = $database.SummaryInformation(0).Property(7)
        $null = $view.Close()
        if ($productVersion -ne $installerVersion -or $template -notmatch '^x64;') {
            throw "Unexpected MSI product version or architecture: '$($file.FullName)'."
        }
    }
}

function Invoke-BuildEvidenceCapture {
    Set-BuildStage "evidence" "Capturing build evidence..."
    $evidenceScript = Join-Path $PSScriptRoot "Capture-BuildEvidence.ps1"
    try {
        $arguments = @(
            "-NoProfile", "-NonInteractive", "-File", $evidenceScript,
            "-SourcePath", $SourcePath, "-ReleaseRoot", $ReleaseRoot, "-ReleaseDir", $ReleaseDir,
            "-BootstrapPython", $BootstrapPython, "-VenvName", $VenvName
        )
        if ($Unattended -or $FailOnEvidenceError) { $arguments += "-RequireDocumentationVersions" }
        if ($Unattended) {
            $arguments += @(
                "-ReleaseZip", $zipPath, "-PublishedReleaseDir", (Join-Path $finalReleaseDir "artifacts"),
                "-SourceVerificationPath", $sourceVerificationPath, "-ArtifactValidationPath", $artifactValidationPath
            )
        }
        $windowsPowerShell = Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe"
        Invoke-Cmd -Command $windowsPowerShell -Arguments $arguments | Out-Null
        $evidenceDirectory = Join-Path $ReleaseDir "_evidence"
        foreach ($name in @("build-metadata.json", "pip-freeze.txt", "artifact-sha256.txt", "summary.txt", "summary.html")) {
            $path = Join-Path $evidenceDirectory $name
            if (-not (Test-Path -LiteralPath $path -PathType Leaf) -or
                ($Unattended -and (Get-Item -LiteralPath $path).Length -eq 0)) {
                throw "Build evidence file is missing or empty: '$path'."
            }
        }
        Write-Ok "Build evidence captured: $evidenceDirectory"
    } catch {
        if ($Unattended -or $FailOnEvidenceError -or $script:FailureKind -eq "timeout") { throw }
        Write-Info "Build evidence capture failed: $($_.Exception.Message)"
    }
}

try {
    if (-not $script:LogPath) {
        $logDir = Join-Path (Split-Path -Parent $PSScriptRoot) "logs"
        $script:LogPath = Join-Path $logDir "build-$([guid]::NewGuid()).log"
    }
    $script:LogPath = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($script:LogPath)
    if (-not $StatusPath) { $StatusPath = "$script:LogPath.result.json" }
    $StatusPath = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($StatusPath)
    if ($StatusPath -eq $script:LogPath) { throw "StatusPath and LogPath must differ." }
    foreach ($path in @($script:LogPath, $StatusPath)) {
        [IO.Directory]::CreateDirectory((Split-Path -Parent $path)) | Out-Null
    }
    if (Test-Path -LiteralPath $StatusPath) { throw "StatusPath already exists. Use a fresh result path: '$StatusPath'." }
    Add-Content -LiteralPath $script:LogPath -Value "Starting PSUB build $BuildId" -Encoding UTF8
    Write-Info "Terminal result: $StatusPath"

    if ($Unattended -and ($PSBoundParameters.ContainsKey("SourcePath") -or
        -not $PSBoundParameters.ContainsKey("BootstrapPython") -or -not $ArchivePath -or -not $ExpectedSha256)) {
        throw "Unattended builds require ArchivePath, ExpectedSha256 and explicit BootstrapPython. SourcePath is for manual builds."
    }
    if ($Unattended -and -not $CaptureEvidence) { throw "Unattended builds require evidence capture." }
    if (-not $Unattended -and ($ArchivePath -or $ExpectedSha256)) { throw "Archive inputs require -Unattended." }

    if ([string]::IsNullOrWhiteSpace($ReleaseRoot)) {
        throw "ReleaseRoot must be a filesystem path."
    }
    $ReleaseRoot = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($ReleaseRoot)
    if (-not (Test-Path -LiteralPath $BootstrapPython -PathType Leaf) -or
        (Test-IsWindowsAppsPythonAlias -Path $BootstrapPython)) {
        throw "Use a real bootstrap Python executable. Path: '$BootstrapPython'."
    }
    $BootstrapPython = (Resolve-Path -LiteralPath $BootstrapPython).ProviderPath
    if (Test-IsWindowsAppsPythonAlias -Path $BootstrapPython) { throw "WindowsApps bootstrap aliases are unsupported." }

    if ($Unattended) {
        Set-BuildStage "source-intake" "Verifying and extracting the source archive..."
        $ArchivePath = (Resolve-Path -LiteralPath $ArchivePath).ProviderPath
        $runKey = [guid]::NewGuid().ToString("N")
        $workRoot = Join-Path $ReleaseRoot ".psub-work"
        foreach ($path in @($ReleaseRoot, $workRoot)) {
            [IO.Directory]::CreateDirectory($path) | Out-Null
            if ((Get-Item -LiteralPath $path -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) {
                throw "Use an ordinary workspace and release directory: '$path'."
            }
        }
        $workspace = Join-Path $workRoot $runKey
        Write-Info "Run workspace: $workspace"
        $intake = Invoke-ReleaseValidation -Arguments @("intake", $ArchivePath, $ExpectedSha256, $workspace, $VenvName)
        $source = Get-Content -LiteralPath $intake.StdoutPath -Raw | ConvertFrom-Json
        $SourcePath = $source.sourcePath
        $sourceVerificationPath = Join-Path $workspace "source-verification.json"
        $source | Add-Member -NotePropertyName buildId -NotePropertyValue $BuildId
        $source | Add-Member -NotePropertyName runKey -NotePropertyValue $runKey
        $source | ConvertTo-Json | Set-Content -LiteralPath $sourceVerificationPath -Encoding UTF8
        Write-Info "Source SHA-256 verified: $($source.actualSha256)"
    } else {
        if (-not (Test-Path -LiteralPath $SourcePath -PathType Container)) {
            throw "SourcePath directory does not exist: '$SourcePath'."
        }
        $SourcePath = (Resolve-Path -LiteralPath $SourcePath).ProviderPath
    }

    $PcbuildPath = Join-Path $SourcePath "PCbuild"
    $MsiToolsPath = Join-Path $SourcePath "Tools\msi"
    $VenvPath = Join-Path $SourcePath $VenvName

    if (-not (Test-Path $PcbuildPath)) {
        $errorMsg = "PCbuild folder not found at '$PcbuildPath'"
        Write-Err $errorMsg
        throw $errorMsg
    }
    if (-not (Test-Path $MsiToolsPath)) {
        $errorMsg = "Tools\msi folder not found at '$MsiToolsPath'"
        Write-Err $errorMsg
        throw $errorMsg
    }
    if (-not $Unattended -and -not (Test-Path $VenvPath)) {
        throw "Venv '$VenvName' not found at '$VenvPath' (create it with: python -m venv $VenvName)"
    }

    Set-BuildStage "visual-studio" "Initializing Visual Studio build environment..."
    $visualStudioInstall = Find-VisualStudioInstallation
    if (-not $visualStudioInstall) {
        $errorMsg = "Visual Studio 2019/2022 with C++ build tools was not found. Install Visual Studio 2022 Professional (recommended) or a supported 2019/2022 edition with the Desktop development with C++ workload."
        Write-Err $errorMsg
        throw $errorMsg
    }

    Import-VisualStudioEnvironment -Install $visualStudioInstall

    if ($Unattended) {
        $temporaryDirectory = Join-Path $workspace "temp"
        [IO.Directory]::CreateDirectory($temporaryDirectory) | Out-Null
        foreach ($name in @("TEMP", "TMP", "Py_OutDir", "PCBUILD", "EXTERNALS_DIR", "NUGET", "WIX_TEMP",
                           "OUTDIR", "BUILDDIR", "PY_MISC_NEWS_DIR")) {
            $isolatedEnvironment[$name] = [Environment]::GetEnvironmentVariable($name, "Process")
            $value = if ($name -in @("TEMP", "TMP")) { $temporaryDirectory } else { $null }
            [Environment]::SetEnvironmentVariable($name, $value, "Process")
        }
    }

    $resolvedWinSdkVersion = Resolve-WindowsSdkVersion -RequestedVersion $WinSdkVersion
    if ($resolvedWinSdkVersion -ne $WinSdkVersion) {
        # Keep the legacy minimum as a valid default, but fall forward on newer Windows 11/VS setups.
        Write-Info "Requested Windows SDK '$WinSdkVersion' not found. Using '$resolvedWinSdkVersion' instead."
        $WinSdkVersion = $resolvedWinSdkVersion
    }

    Write-Info "Source path       : $SourcePath"
    Write-Info "PCbuild path      : $PcbuildPath"
    Write-Info "MSI tools path    : $MsiToolsPath"
    Write-Info "Doc venv path     : $VenvPath"
    Write-Info "Bootstrap Python  : $BootstrapPython"
    if ($BuildId) {
        Write-Info "Build ID          : $BuildId"
    }
    if ($script:LogPath) {
        Write-Info "Log path          : $script:LogPath"
    }

    $commitHash = ""
    try {
        $git = Get-Command git.exe -CommandType Application -ErrorAction SilentlyContinue
        if ($git) {
            $result = Invoke-Cmd -Command $git.Source -Arguments @("-C", $PSScriptRoot, "rev-parse", "--short", "HEAD") -AllowNonzero
            if ($result.ExitCode -eq 0) {
                $commitHash = (Get-Content -LiteralPath $result.StdoutPath -Raw | Out-String).Trim()
            }
        }
    } catch {
        if ($script:FailureKind -eq "timeout") { throw }
        $commitHash = ""
    }

    Set-BuildStage "bootstrap" "Checking bootstrap Python..."
    $bootstrapProbe = Invoke-Cmd -Command $BootstrapPython -Arguments @("--version")
    $bootstrapVersion = (Get-Content -LiteralPath $bootstrapProbe.StdoutPath, $bootstrapProbe.StderrPath -Raw | Out-String).Trim()
    if ($bootstrapVersion -notmatch '^Python\s+\d+\.\d+') {
        throw "Bootstrap Python could not report its version at '$BootstrapPython'."
    }

    $msvcInfo = ""
    try {
        $clCmd = Get-Command cl.exe -ErrorAction SilentlyContinue
        if ($clCmd) {
            $msvcInfo = $clCmd.Source
        }
    } catch {
        $msvcInfo = ""
    }

    $fingerprint = @{
        BuildId = $BuildId
        StartTime = $script:BuildStart.ToString("o")
        SourcePath = $SourcePath
        BootstrapPython = $BootstrapPython
        BootstrapVersion = $bootstrapVersion
        WinSdkVersion = $WinSdkVersion
        MsvcToolset = $msvcInfo
        VisualStudioPath = if ($script:SelectedVisualStudio) { $script:SelectedVisualStudio.Path } else { "" }
        VisualStudioVersion = if ($script:SelectedVisualStudio) { $script:SelectedVisualStudio.Version } else { "" }
        VisualStudioProduct = if ($script:SelectedVisualStudio) { $script:SelectedVisualStudio.Product } else { "" }
        VisualStudioEdition = if ($script:SelectedVisualStudio) { $script:SelectedVisualStudio.Edition } else { "" }
        ScriptCommit = $commitHash
    }
    Write-Log -Level "META" -Message (($fingerprint | ConvertTo-Json -Compress))

    if ($Unattended) {
        Set-BuildStage "documentation-venv" "Creating a documentation venv for this run..."
        Invoke-Cmd -Command $BootstrapPython -Arguments @("-I", "-m", "venv", $VenvPath) | Out-Null
    }
    $VenvScriptsPath = Join-Path $VenvPath "Scripts"
    $VenvPythonPath = Join-Path $VenvScriptsPath "python.exe"
    if (-not (Test-Path -LiteralPath $VenvPythonPath -PathType Leaf)) {
        Set-BuildStage "documentation-venv" "Checking documentation venv..."
        throw "Documentation venv Python not found: '$VenvPythonPath'. Create the venv before building."
    }
    $env:PYTHON = $BootstrapPython
    $env:WindowsTargetPlatformVersion = $WinSdkVersion
    $env:WindowsSDKVersion = "$WinSdkVersion\"

    # --- Step 1: PCbuild\get_externals ------------------------------------------

    Write-Info "=== Starting Step 1: PCbuild\get_externals ==="
    Set-BuildStage "pcbuild-externals" "Step 1/4: Downloading PCbuild externals..."
    Write-Info "Command will be: $PcbuildPath\get_externals.bat"
    Write-Info "Working directory: $PcbuildPath"

    try {
        Invoke-Cmd -Command "$PcbuildPath\get_externals.bat" -Arguments @() -WorkingDirectory $PcbuildPath | Out-Null
        Write-Info "=== Step 1 completed ==="
    } catch {
        Write-Err "Step 1 failed: $($_.Exception.Message)"
        throw
    }

    # --- Step 2: build.bat -p x64 --pgo -----------------------------------------

    Set-BuildStage "compile" "Step 2/4: Building CPython binaries (this may take a while)..."
    Invoke-Cmd -Command "$PcbuildPath\build.bat" -Arguments @("-p","x64","--pgo") -WorkingDirectory $PcbuildPath | Out-Null

    # --- Step 3: Tools\msi\get_externals ----------------------------------------

    Set-BuildStage "msi-externals" "Step 3/4: Downloading MSI externals..."
    Invoke-Cmd -Command "$MsiToolsPath\get_externals.bat" -Arguments @() -WorkingDirectory $MsiToolsPath | Out-Null

    Set-BuildStage "documentation" "Preparing documentation build..."
    $docEnvironment = @{
        PYTHON = '"' + $VenvPythonPath + '"'
        PATH = "$VenvScriptsPath;$env:PATH"
        SPHINXBUILD = '"' + (Join-Path $VenvScriptsPath "sphinx-build.exe") + '"'
        BLURB = $null
        SPHINXLINT = $null
        PIP_REQUIRE_VIRTUALENV = "1"
        PIP_NO_INPUT = "1"
        PYTHONNOUSERSITE = "1"
    }
    $previousDocEnvironment = @{}
    foreach ($name in $docEnvironment.Keys) {
        $previousDocEnvironment[$name] = [Environment]::GetEnvironmentVariable($name, "Process")
        [Environment]::SetEnvironmentVariable($name, $docEnvironment[$name], "Process")
    }
    try {
        Invoke-Cmd -Command $VenvPythonPath -Arguments @("-c", "import sys; sys.exit(sys.prefix == sys.base_prefix)") | Out-Null
        if (-not (Test-Path -LiteralPath ($docEnvironment.SPHINXBUILD.Trim('"')))) {
            $requirements = Join-Path $SourcePath "Doc\requirements.txt"
            Invoke-Cmd -Command $VenvPythonPath -Arguments @("-m", "pip", "install", "-r", $requirements) | Out-Null
        }
        New-BuildReleaseDocumentation -SourceRoot $SourcePath -VenvPython $VenvPythonPath | Out-Null
    } finally {
        foreach ($name in $previousDocEnvironment.Keys) {
            [Environment]::SetEnvironmentVariable($name, $previousDocEnvironment[$name], "Process")
        }
    }

    # --- Step 4: Tools\msi\buildrelease.bat -x64 --------------------------------

    Set-BuildStage "msi" "Step 4/4: Building Windows installer..."
    $OutDir = Join-Path $PcbuildPath "amd64\en-us"
    if ($Unattended -and (Test-Path -LiteralPath $OutDir)) {
        throw "Installer output already exists before packaging: '$OutDir'."
    }
    $msiBuildResult = Invoke-Cmd -Command "$MsiToolsPath\buildrelease.bat" -Arguments @("-x64", "--skip-doc") -WorkingDirectory $SourcePath
    $msiFailure = Select-String -LiteralPath $msiBuildResult.StdoutPath, $msiBuildResult.StderrPath `
        -Pattern '^\s*Build FAILED\.', ':\s*error\s+[A-Z]{3}\d{4}\s*:' | Select-Object -First 1
    # buildrelease.bat can return success even after printing MSBuild failure lines, so scan
    # its output before accepting the installer step as successful.
    if ($msiFailure) {
        $script:FailureKind = "msi-failure-text"
        Write-Info $msiFailure.Line
        $errorMsg = "MSI build reported failure output even though buildrelease.bat returned success. Check log output from Step 4 for details."
        Write-Err $errorMsg
        throw $errorMsg
    }

    # --- Step 5: Collect artefacts ----------------------------------------------

    Set-BuildStage "collect" "Collecting build artefacts..."
    $OutDir = Join-Path $PcbuildPath "amd64\en-us"
    if (-not (Test-Path $OutDir)) {
        $errorMsg = "Expected output directory not found: '$OutDir'"
        Write-Err $errorMsg
        throw $errorMsg
    }

    if ($Unattended) {
        $stamp = Get-Date -Format "yyyyMMdd_HHmmss"
        $releaseName = "Python-$($source.version)_${stamp}_$runKey"
        $finalReleaseDir = Join-Path $ReleaseRoot $releaseName
        $stagingRoot = Join-Path $workspace "release"
        [IO.Directory]::CreateDirectory($stagingRoot) | Out-Null
        $ReleaseDir = Join-Path $stagingRoot "artifacts"
        $zipPath = Join-Path $stagingRoot "$releaseName.zip"
        Invoke-ReleaseValidation -Arguments @("stage", $OutDir, $ReleaseDir) | Out-Null

        Set-BuildStage "artifact-validation" "Checking the current runtime, packages and installer payloads..."
        $runtime = Join-Path $PcbuildPath "amd64\python.exe"
        Invoke-ReleaseValidation -Arguments @("packages", $ReleaseDir, $source.version, $runtime) | Out-Null
        $probe = Invoke-Cmd -Command $runtime -Arguments @("-I", "-B", "-S", "-V")
        $pythonVersion = (Get-Content -LiteralPath $probe.StdoutPath -Raw).Trim()
        if ($pythonVersion -ne "Python $($source.version)") {
            throw "Built runtime version '$pythonVersion' does not match the verified source."
        }
        Test-WindowsInstallerMetadata -StageDir $ReleaseDir -TargetVersion $source.version
        $dark = Join-Path $SourcePath "externals\windows-installer\wix-314\dark.exe"
        $bundle = Join-Path $ReleaseDir "python-$($source.version)-amd64.exe"
        $burnDirectory = Join-Path $workspace "burn"
        Invoke-Cmd -Command $dark -Arguments @("-nologo", $bundle, "-x", $burnDirectory, "-out", (Join-Path $workspace "bundle.wxs")) | Out-Null
        $manifest = Join-Path $burnDirectory "UX\manifest.xml"
        $payloadProbe = Invoke-ReleaseValidation -Arguments @("payloads", $ReleaseDir, $manifest)
        $externalPayloads = @(Get-Content -LiteralPath $payloadProbe.StdoutPath -Raw | ConvertFrom-Json)

        Set-BuildStage "zip" "Creating and verifying the release ZIP..."
        Compress-Archive -LiteralPath @(Get-ChildItem -LiteralPath $ReleaseDir -File | ForEach-Object FullName) -DestinationPath $zipPath
        $zipProbe = Invoke-ReleaseValidation -Arguments @("zip", $ReleaseDir, $zipPath)
        $validation = Get-Content -LiteralPath $zipProbe.StdoutPath -Raw | ConvertFrom-Json
        $validation | Add-Member -NotePropertyName externalPayloads -NotePropertyValue $externalPayloads
        $validation | Add-Member -NotePropertyName targetVersion -NotePropertyValue $source.version
        $validation | Add-Member -NotePropertyName architecture -NotePropertyValue "x64"
        $validation | Add-Member -NotePropertyName runKey -NotePropertyValue $runKey
        $artifactValidationPath = Join-Path $workspace "artifact-validation.json"
        $validation | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $artifactValidationPath -Encoding UTF8
        Invoke-BuildEvidenceCapture

        Set-BuildStage "promote" "Moving the validated release into place..."
        [IO.Directory]::Move($stagingRoot, $finalReleaseDir)
        $publishedDirectory = $finalReleaseDir
        $ReleaseDir = Join-Path $finalReleaseDir "artifacts"
        $zipPath = Join-Path $finalReleaseDir "$releaseName.zip"
    } else {
        $pythonVersion = ""
        $versionCandidates = @(
            (Join-Path $PcbuildPath "python.exe"),
            (Join-Path $PcbuildPath "amd64\python.exe"),
            (Join-Path $PcbuildPath "amd64\instrumented\python.exe")
        )

        try {
            foreach ($versionFile in $versionCandidates) {
                if (-not (Test-Path $versionFile)) {
                    continue
                }

                $probe = Invoke-Cmd -Command $versionFile -Arguments @("-V") -AllowNonzero
                $out = (Get-Content -LiteralPath $probe.StdoutPath -Raw | Out-String).Trim()
                if ($probe.ExitCode -eq 0 -and $out) {
                    $pythonVersion = $out
                    break
                }
            }
        } catch {
            if ($script:FailureKind -eq "timeout") { throw }
            $pythonVersion = ""
        }
        $script:NativeExitCode = $null

        if (-not $pythonVersion) {
            $sourceLeaf = Split-Path -Leaf $SourcePath
            if ($sourceLeaf -match '^Python-(\d+\.\d+\.\d+)$') {
                $pythonVersion = "Python $($matches[1])"
            }
        }

        if (-not (Test-Path $ReleaseRoot)) {
            New-Item -ItemType Directory -Path $ReleaseRoot | Out-Null
        }

        $stamp = Get-Date -Format "yyyyMMdd_HHmmss"
        $releaseBaseName = if ($pythonVersion -match '^Python\s+(\d+\.\d+\.\d+)') {
            "Python-$($matches[1])"
        } else {
            "PythonRelease"
        }
        $releaseName = "${releaseBaseName}_$stamp"
        $ReleaseDir = Join-Path $ReleaseRoot $releaseName

        New-Item -ItemType Directory -Path $ReleaseDir | Out-Null

        Write-Info "Copying artefacts from '$OutDir' to '$ReleaseDir'..."
        Copy-Item -Path (Join-Path $OutDir "*") -Destination $ReleaseDir -Recurse
        Write-Ok "Artefacts copied."

        # --- Optional: zip everything -----------------------------------------------

        Set-BuildStage "zip" "Creating release ZIP..."
        $zipPath = Join-Path $ReleaseRoot "$releaseName.zip"
        Write-Info "Creating zip: $zipPath"
        if (Test-Path $zipPath) { Remove-Item $zipPath -Force }
        Compress-Archive -Path (Join-Path $ReleaseDir "*") -DestinationPath $zipPath
        Write-Ok "Zip created."

        if ($CaptureEvidence) {
            Invoke-BuildEvidenceCapture
        }
    }

    Write-Info "Release folder : $ReleaseDir"
    Write-Info "Release zip    : $zipPath"
    if ($pythonVersion) {
        Write-Info "Built Python   : $pythonVersion"
    }
    Set-BuildStage "complete" "Recording build result..."
    Write-BuildResult -Result "success" -ExitCode 0 -Message "Build pipeline completed successfully."
    $releaseCommitted = $true
    Write-Host "[ OK  ] Build pipeline completed successfully." -ForegroundColor Green
    exit 0
} catch {
    $message = $_.Exception.Message
    try {
        Write-BuildResult -Result "failed" -ExitCode 1 -Message $message
    } catch {
        Write-Log -Level "FAIL" -Message "Could not write terminal result: $($_.Exception.Message)"
    }
    Write-Err $message
    exit 1
} finally {
    foreach ($name in $isolatedEnvironment.Keys) {
        [Environment]::SetEnvironmentVariable($name, $isolatedEnvironment[$name], "Process")
    }
    if ($publishedDirectory -and -not $releaseCommitted) {
        try {
            [IO.Directory]::Move($publishedDirectory, $stagingRoot)
        } catch {
            Write-Log -Level "FAIL" -Message "Could not move the release back to staging: $($_.Exception.Message)"
        }
    }
    if (-not $script:TerminalWritten) {
        try {
            if (-not $script:FailureKind) { $script:FailureKind = "interrupted" }
            Write-BuildResult -Result "failed" -ExitCode 1 -Message "Build ended without a terminal result."
        } catch {
            Write-Log -Level "FAIL" -Message "Could not write terminal result: $($_.Exception.Message)"
        }
    }
}
