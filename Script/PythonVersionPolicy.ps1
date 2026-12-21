#requires -Version 5.1

function ConvertTo-PsubNativeArguments {
    param([string[]]$Arguments)

    ($Arguments | ForEach-Object {
        '"' + ($_ -replace '(\\*)"', '$1$1\"' -replace '(\\+)$', '$1$1') + '"'
    }) -join ' '
}

function Invoke-PsubVersionProbe {
    param([string]$Path, [string[]]$Arguments, [int]$TimeoutSeconds = 10)

    $info = New-Object System.Diagnostics.ProcessStartInfo
    $info.FileName = $Path
    $info.Arguments = ConvertTo-PsubNativeArguments $Arguments
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.RedirectStandardInput = $true
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    $process = [Diagnostics.Process]::Start($info)
    try {
        $process.StandardInput.Close()
        $stdout = $process.StandardOutput.ReadToEndAsync()
        $stderr = $process.StandardError.ReadToEndAsync()
        $clock = [Diagnostics.Stopwatch]::StartNew()
        $streams = [Threading.Tasks.Task]::WhenAll([Threading.Tasks.Task[]]@($stdout, $stderr))
        if (-not $process.WaitForExit($TimeoutSeconds * 1000) -or
            -not $streams.Wait([Math]::Max(0, ($TimeoutSeconds * 1000) - [int]$clock.ElapsedMilliseconds))) {
            if (-not $process.HasExited) { $process.Kill() }
            throw "Python probe timed out after $TimeoutSeconds seconds."
        }
        @{ ExitCode = $process.ExitCode; Output = $stdout.Result; ErrorOutput = $stderr.Result }
    } finally {
        $process.Dispose()
    }
}

function Get-PsubBootstrapPython {
    param([string]$Path, [string]$Source = "Explicit path", [scriptblock]$Probe = ${function:Invoke-PsubVersionProbe})

    if ([string]::IsNullOrWhiteSpace($Path)) { throw "Provide a bootstrap Python executable path." }
    $pathValue = $Path.Trim().Trim('"')
    $aliasPath = '(?i)[\\/]Microsoft[\\/]WindowsApps(?:[\\/]|$)'
    if ($pathValue -match $aliasPath) {
        throw "WindowsApps aliases are unsupported. Select the installed python.exe."
    }
    $item = Get-Item -LiteralPath $pathValue -ErrorAction SilentlyContinue
    if ($item -isnot [IO.FileInfo]) { throw "Bootstrap Python executable not found: '$pathValue'." }
    if ($item.FullName -match $aliasPath -or (@($item.Target) -match $aliasPath) -or
        (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -and $item.Length -eq 0 -and -not $item.Target)) {
        throw "WindowsApps aliases are unsupported. Select the installed python.exe."
    }

    $code = "import json, struct, sys, sysconfig; print(json.dumps(dict(implementation=sys.implementation.name, version=list(sys.version_info), platform=sysconfig.get_platform(), bits=8*struct.calcsize('P'))))"
    $result = & $Probe $item.FullName @("-I", "-B", "-c", $code)
    if ($result.ExitCode -ne 0) { throw "Could not run bootstrap Python at '$($item.FullName)' (exit $($result.ExitCode))." }
    try {
        $identity = $result.Output | ConvertFrom-Json -ErrorAction Stop
        if ($identity.implementation -ne 'cpython' -or @($identity.version).Count -ne 5) { throw "Unexpected identity." }
        $version = [version]("{0}.{1}.{2}" -f $identity.version[0], $identity.version[1], $identity.version[2])
    } catch {
        throw "Could not read the CPython identity from '$($item.FullName)'."
    }
    $architecture = switch ($identity.platform) {
        "win-amd64" { if ($identity.bits -eq 64) { "x64" } }
        "win32" { if ($identity.bits -eq 32) { "x86" } }
        "win-arm64" { if ($identity.bits -eq 64) { "arm64" } }
    }
    $releaseLevel = [string]$identity.version[3]
    $suffix = switch ($releaseLevel) {
        "alpha" { "a$($identity.version[4])" }
        "beta" { "b$($identity.version[4])" }
        "candidate" { "rc$($identity.version[4])" }
    }
    return @{
        Path = $item.FullName
        Version = "Python $version$suffix"
        Number = $version
        Architecture = if ($architecture) { $architecture } else { [string]$identity.platform }
        NativeWindows = [bool]$architecture
        Final = $releaseLevel -eq "final"
        Source = $Source
    }
}

function Get-PsubSourceVersion {
    param([string]$SourceRoot)

    $header = Join-Path (Join-Path $SourceRoot "Include") "patchlevel.h"
    if (-not (Test-Path -LiteralPath $header -PathType Leaf)) { return $null }
    $content = Get-Content -LiteralPath $header -Raw
    $numeric = foreach ($field in @("MAJOR", "MINOR", "MICRO")) {
        $match = [regex]::Match($content, '(?m)^\s*#define\s+PY_' + $field + '_VERSION\s+(\d+)\b')
        if (-not $match.Success) { return $null }
        [int]$match.Groups[1].Value
    }
    $level = [regex]::Match($content, '(?m)^\s*#define\s+PY_RELEASE_LEVEL\s+PY_RELEASE_LEVEL_([A-Z]+)\b').Groups[1].Value
    $serial = [regex]::Match($content, '(?m)^\s*#define\s+PY_RELEASE_SERIAL\s+(\d+)\b').Groups[1].Value
    $suffix = switch ($level) {
        "ALPHA" { "a$serial" }
        "BETA" { "b$serial" }
        "GAMMA" { "rc$serial" }
    }
    return [pscustomobject]@{
        Version = ($numeric -join '.') + $suffix
        PreferHtmlDocs = ($numeric[0] -gt 3 -or ($numeric[0] -eq 3 -and $numeric[1] -ge 11))
        DocHelpFilename = "python$($numeric -join '')$suffix.chm"
    }
}

function Test-PsubVersionCompatibility {
    param([hashtable]$Bootstrap, [string]$TargetVersion = "", [switch]$Unattended)

    $prefix = "$($Bootstrap.Version) ($($Bootstrap.Architecture))"
    $legacy = $Bootstrap.NativeWindows -and $Bootstrap.Final -and $Bootstrap.Number.Major -eq 3 -and
        $Bootstrap.Number.Minor -in @(10, 12) -and $Bootstrap.Architecture -in @("x86", "x64")
    $reference = $Bootstrap.NativeWindows -and $Bootstrap.Final -and $Bootstrap.Architecture -eq "x64" -and
        $Bootstrap.Number -eq [version]"3.14.10"
    if ($reference -and $TargetVersion -eq "3.13.18") {
        return @{
            IsValid = $true
            Message = "$prefix with CPython $TargetVersion x64. Qualified standard Windows build pair."
            Candidate = $Bootstrap
            TargetVersion = $TargetVersion
        }
    }
    $message = if (-not ($legacy -or $reference)) {
        "$prefix is outside the bootstrap policy. Select Windows CPython 3.10, 3.12, or the approved 3.14.10 x64."
    } elseif ($TargetVersion -match '^3\.13(?:\.|$)') {
        "CPython $TargetVersion requires a qualified Windows build pair. Use Python 3.14.10 x64 with standard CPython 3.13.18."
    } elseif ($TargetVersion -match '^3\.10\.' -and $Unattended) {
        "CPython $TargetVersion is legacy. Use the manual source-directory workflow."
    } elseif ($TargetVersion -and ($TargetVersion -notmatch '^3\.(?:10|11|12)\.\d+(?:(?:a|b|rc)\d+)?$' -or
        ($Unattended -and $TargetVersion -notmatch '^3\.(?:11|12)\.\d+$'))) {
        "CPython $TargetVersion is outside the build policy."
    }
    if ($message) {
        return @{ IsValid = $false; Message = $message; Candidate = $Bootstrap; TargetVersion = $TargetVersion }
    }
    if (-not $TargetVersion) {
        return @{
            IsValid = $true
            Message = "$prefix found. Select a CPython target to check the pair."
            Candidate = $Bootstrap
            TargetVersion = ""
        }
    }

    $description = if ($legacy) {
        "Existing Windows build path."
    } elseif ($TargetVersion -eq "3.12.16") {
        "Windows x64 reference build pair."
    } elseif ($TargetVersion -eq "3.11.18" -and -not $Unattended) {
        "Helper and HTML documentation checks passed for this manual pair."
    }
    if (-not $description) {
        $message = "$prefix is approved for the CPython 3.12.16 x64 reference build and the manual 3.11.18 path. Select CPython 3.10 or 3.12 as bootstrap for target $TargetVersion."
        return @{ IsValid = $false; Message = $message; Candidate = $Bootstrap; TargetVersion = $TargetVersion }
    }
    return @{
        IsValid = $true
        Message = "$prefix with CPython $TargetVersion x64. $description"
        Candidate = $Bootstrap
        TargetVersion = $TargetVersion
    }
}

function Find-PsubBootstrapPython {
    param([string]$TargetVersion = "", [switch]$Unattended, [scriptblock]$Probe = ${function:Invoke-PsubVersionProbe})

    $paths = [ordered]@{}
    foreach ($directory in @($env:ProgramFiles, ${env:ProgramFiles(x86)})) {
        if (-not $directory) { continue }
        foreach ($install in (Get-ChildItem -Path (Join-Path $directory "Python*") -Directory -ErrorAction SilentlyContinue)) {
            $paths[(Join-Path $install.FullName "python.exe")] = "Directory scan"
        }
    }
    if ($env:LOCALAPPDATA) {
        $pattern = Join-Path $env:LOCALAPPDATA "Programs/Python/Python*"
        foreach ($install in (Get-ChildItem -Path $pattern -Directory -ErrorAction SilentlyContinue)) {
            $paths[(Join-Path $install.FullName "python.exe")] = "Directory scan"
        }
    }
    $launcher = Get-Command py.exe -CommandType Application -ErrorAction SilentlyContinue
    if ($launcher -and $launcher.Source -notmatch '(?i)[\\/]Microsoft[\\/]WindowsApps(?:[\\/]|$)') {
        try {
            $listing = & $Probe $launcher.Source @("-0p")
            if ($listing.ExitCode -eq 0) {
                foreach ($line in ($listing.Output -split '\r?\n')) {
                    if ($line -match '([a-zA-Z]:[\\/].*?\.exe)\s*$') { $paths[$matches[1]] = "py launcher" }
                }
            }
        } catch { }
    }
    foreach ($name in @("python.exe", "python3.exe", "python")) {
        foreach ($command in (Get-Command $name -CommandType Application -All -ErrorAction SilentlyContinue)) {
            $paths[$command.Source] = "PATH"
        }
    }

    $candidates = @{}
    foreach ($path in $paths.Keys) {
        try {
            $candidate = Get-PsubBootstrapPython -Path $path -Source $paths[$path] -Probe $Probe
            $decision = Test-PsubVersionCompatibility -Bootstrap $candidate -TargetVersion $TargetVersion -Unattended:$Unattended
            if ($decision.IsValid) { $candidates[$candidate.Path] = $candidate }
        } catch { }
    }
    $candidates.Values | Sort-Object @{ Expression = { $_.Number }; Descending = $true },
        @{ Expression = { $_.Architecture -eq "x64" }; Descending = $true }, Path
}
