# PSUB Release Runbook

This runbook captures the repeatable workflow for building CPython security releases from source on Windows with PSUB.

## Scope

- Supported release lines: `3.10.x`, `3.11.x`, `3.12.x`
- Build source from python.org artifacts (no prebuilt binaries)

## Standard flow

1. Identify latest patch release for target minor line on python.org.
2. Download source archive and signature into `C:\src\Python-<version>\`.
3. Verify integrity using official metadata/signatures.
4. Extract source to `C:\src\Python-<version>\Python-<version>`.
5. Validate required folders:
- `PCbuild`
- `Tools\msi`
- `Doc\requirements.txt`
6. Prepare the documentation venv with the bootstrap interpreter, then run the [unattended build](#unattended-windows-powershell-51-build).
7. Validate artifacts and archive evidence.

## Unattended Windows PowerShell 5.1 build

The following example uses the Python.org bootstrap and SDK from the 3.12.16 reference build. Start with a verified, freshly extracted source tree and use new log and result paths for each run. Keep the workspace, release output and logs on the build storage volume.

```powershell
$source = 'C:\src\Python-3.12.16\Python-3.12.16'
$bootstrap = 'C:\Program Files\Python314\python.exe'
$buildId = [guid]::NewGuid().ToString()
$log = "C:\build-logs\python-3.12.16-$buildId.log"
& $bootstrap -m venv (Join-Path $source 'doc-venv')
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

powershell.exe -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned `
    -File .\Script\Build-PythonRelease.ps1 `
    -Unattended -SourcePath $source -BootstrapPython $bootstrap -VenvName doc-venv `
    -WinSdkVersion 10.0.26100.0 -ReleaseRoot 'C:\python-releases' `
    -BuildId $buildId -LogPath $log
$buildExitCode = $LASTEXITCODE
if ($buildExitCode -ne 0) { exit $buildExitCode }
try {
    $receipt = Get-Content -LiteralPath "$log.result.json" -Raw -ErrorAction Stop | ConvertFrom-Json
    if ($receipt.buildId -eq $buildId -and $receipt.result -eq 'success' -and
        $receipt.stage -eq 'complete' -and $receipt.exitCode -eq 0) { exit 0 }
} catch {
    Write-Error "Build receipt could not be read. See $log." -ErrorAction Continue
}
exit 1
```

Save the child exit code immediately. Accept the execution result when the code is `0` and the matching JSON receipt reports `result: success` and `stage: complete`. The receipt defaults to `<LogPath>.result.json` and can be set with `-StatusPath`. The main log links to per-command stdout and stderr logs. The receipt gives the failing stage and raw native exit code when available. `-StageTimeoutSeconds` sets the limit for each native command and defaults to 7200 seconds. A timeout, an interrupted child or a missing receipt is a failed run. Keep its logs and any partial output for diagnosis.

Unattended runs require successful local Build Evidence capture. Documentation builds use the documentation venv for Python, Sphinx and their package installs. Evidence records the venv interpreter, pip, Sphinx and installed package versions. The existing CLI flags for optional evidence remain available for manual builds. The GUI opens its child in a separate console and reports the terminal result and exit code in the browser. The console closes when the child exits. Use the GUI log link for retained diagnostics.

The release review still includes source verification and artifact validation. [Secure build checklist](secure_build_checklist.md)

## Preflight checks

- Git available on PATH for installer packaging (`git --version`)
- Bootstrap Python available for the selected execution path. The reference CLI build uses Python.org 3.14.10 x64.
- Visual Studio 2022 Professional (recommended) or Visual Studio 2019 with C++ workload/toolchains installed
- Windows SDK available (10.0.19041.0 or later; Windows 10 SDK or Windows 11 SDK)
- Record the actual SDK version used if PSUB falls forward to a newer installed version

If the source tree comes from an extracted `python.org` archive rather than a Git checkout, Git-related warnings from CPython build steps can be expected and are not automatically build failures.

## Known issues and fixes

### 1) Python 3.10 MSI WiX `MSB4062`

- Error indicates legacy WiX/MSBuild dependency missing.
- Ensure `Tools\msi\get_externals.bat` was run.
- Ensure `.NET Framework 3.5 (includes .NET 2.0 and 3.0)` is enabled for legacy WiX toolchain flows (notably Python 3.10).

### 2) `buildrelease.bat` false success exit code

- A build can print `Build FAILED.` while process returns `0`.
- PSUB script has an output-based failure guard in step 4 to stop early.

### 3) SDK registry path mismatch

- Some environments expose SDK under WOW6432Node registry path.
- Verify both registry and include directory on disk.

### 4) Documentation packaging differs between 3.10 and 3.11+

- Python `3.10.x` MSI packaging expects compiled HTML Help output (`Doc\build\htmlhelp\python*.chm`).
- Python `3.11.x` and `3.12.x` MSI packaging expects HTML documentation under `Doc\build\html\`.
- PSUB now chooses the correct documentation build mode automatically before running `buildrelease.bat --skip-doc`.
- If you need to reproduce manually:
- For `3.10.x`, run `Doc\make.bat htmlhelp` after `Tools\msi\get_externals.bat`.
- For `3.11.x` and `3.12.x`, run `Doc\make.bat html` after `Tools\msi\get_externals.bat`.

### 5) `pkg_resources` / older Sphinx compatibility in doc venv

- Symptom: documentation environment check reports missing `pkg_resources` even though `setuptools` is installed.
- Root cause: naive import checks can misread the environment during scripted validation.
- PSUB now uses a more robust package availability check before deciding whether to install a compatible `setuptools<81`.

## Evidence to keep

- Source version and source URLs
- Integrity verification results
- Build command and `SourcePath`
- Visual Studio version, edition, and installation path used
- Build log path
- Artifact output path and zip path
- Final PSUB release zip name, expected in the form `Python-<version>_<timestamp>.zip`
- Any warnings/errors and final disposition

`Build-PythonRelease.ps1` automatically captures local build metadata, package versions and artifact hashes by default. Keep the separate source verification records with the build receipt and logs.

If you need to rerun the capture manually or collect evidence separately, run:

`.\Script\Capture-BuildEvidence.ps1 -SourcePath "C:\src\Python-<version>\Python-<version>" -ReleaseRoot "C:\python-releases"`

The evidence bundle now includes a presentation-friendly `summary.html` alongside the raw evidence files, so you can share a cleaner summary with reviewers or decision-makers without losing the technical artifacts.
