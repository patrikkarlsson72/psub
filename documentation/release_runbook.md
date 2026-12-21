# PSUB Release Runbook

This runbook captures the repeatable workflow for building CPython security releases from source on Windows with PSUB.

## Scope

The unattended build policy allows final CPython 3.11 and 3.12 targets with an approved bootstrap pair. It also allows standard CPython 3.13.18 x64 with Python.org CPython 3.14.10 x64. Both the 3.12.16 x64 reference and the 3.13.18 x64 qualification used this bootstrap. Python 3.10 is end-of-life and remains available through the legacy manual source-directory workflow outside mandatory qualification. [Bootstrap policy](setup_bootstrap_python.md) · [PSUB2-D results](PSUB2-D-RESULTS.md) · [Python version status](https://devguide.python.org/versions/)

## Unattended Windows PowerShell 5.1 build

Download the official CPython archive. Obtain the expected SHA-256 from the official release record or another approved source independent of the archive. Keep signature verification evidence when available. Choose a short release root on the build storage volume for both the workspace and the final output.

```powershell
$archive = 'D:\src\Python-3.12.16.tar.xz'
$expected = 'b5796915dc45ff745cfb4e990a7e7c93d6f546328a102ce31448d69ebc37575c'
$bootstrap = 'C:\Program Files\Python314\python.exe'
$buildId = [guid]::NewGuid().ToString()
$log = "D:\logs\python-3.12.16-$buildId.log"

powershell.exe -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned `
    -File .\Script\Build-PythonRelease.ps1 `
    -Unattended -ArchivePath $archive -ExpectedSha256 $expected `
    -BootstrapPython $bootstrap -VenvName doc-venv `
    -WinSdkVersion 10.0.26100.0 -ReleaseRoot 'D:\r' `
    -BuildId $buildId -LogPath $log
$buildExitCode = $LASTEXITCODE
if ($buildExitCode -ne 0) { exit $buildExitCode }
try {
    $receipt = Get-Content -LiteralPath "$log.result.json" -Raw -ErrorAction Stop | ConvertFrom-Json
    if ($receipt.buildId -eq $buildId -and $receipt.result -eq 'success' -and
        $receipt.stage -eq 'complete' -and $receipt.exitCode -eq 0 -and
        (Test-Path -LiteralPath $receipt.releaseZip -PathType Leaf)) { exit 0 }
} catch {
    Write-Error "Build receipt could not be read. See $log." -ErrorAction Continue
}
exit 1
```

PSUB copies the archive into a private per-run workspace under `ReleaseRoot\.psub-work`. It checks the SHA-256 of that copy before extraction. It accepts regular files and directories under a single CPython source root and rejects links, special entries, unsafe Windows paths and known build-output paths. The documentation venv is created in the extracted tree.

PSUB checks the runtime, package identities, MSI metadata and external payloads referenced by the WiX Burn manifest. It verifies every ZIP member against the staged files, then writes Build Evidence with the source digest and artifact inventory. The release directory is moved into place as a unit. The success receipt reports the exact artifact directory and ZIP. Under each promoted `Python-<version>_<timestamp>_<run-id>` folder, the ZIP sits next to `artifacts\`, whose `_evidence\` folder holds the validation record.

Save the child exit code immediately. Accept the release when the process exits `0` and the matching receipt reports `success` at `complete`. The receipt defaults to `<LogPath>.result.json` and can be set with `-StatusPath`. The main log links to per-command stdout and stderr logs. `-StageTimeoutSeconds` sets the limit for each native command and defaults to 7200 seconds. A timeout, interruption or missing receipt is a failed run. Retain the workspace and logs for diagnosis. Review any folder left by a process interrupted during promotion against the matching receipt. [Secure build checklist](secure_build_checklist.md)

In the GUI, select the archive and enter the official expected SHA-256. **Start Build** passes those inputs to the CLI, which verifies and extracts its own copy. **Update Venv Only** can prepare a separate source tree under the selected extraction path for manual work.

## Manual source-directory build

Verify and extract the source yourself, create its documentation venv, and use the existing `-SourcePath` entry point.

```powershell
$source = 'D:\src\Python-3.12.16'
$bootstrap = 'C:\Program Files\Python314\python.exe'
& $bootstrap -m venv (Join-Path $source 'doc-venv')
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
.\Script\Build-PythonRelease.ps1 -SourcePath $source -BootstrapPython $bootstrap -ReleaseRoot 'D:\r'
```

The manual workflow uses the supplied tree and its venv. The target comes from `Include\patchlevel.h`. Omit `-BootstrapPython` to discover a compatible executable, or provide its full path to select it explicitly. It keeps the existing output layout and optional evidence flags. Review the manual build's source and artifacts before distribution.

## Preflight checks

- Git available on PATH for installer packaging (`git --version`)
- Bootstrap Python available for the selected execution path. The reference CLI build uses Python.org 3.14.10 x64.
- Visual Studio 2022 Professional (recommended) or Visual Studio 2019 with C++ workload/toolchains installed
- Windows SDK available (10.0.19041.0 or later; Windows 10 SDK or Windows 11 SDK)
- Record the actual SDK version used if PSUB falls forward to a newer installed version

If the source tree comes from an extracted `python.org` archive rather than a Git checkout, Git-related warnings from CPython build steps can be expected and are not automatically build failures.

### Visual C++ runtime for CPython 3.13.18 x64

The standard 3.13.18 x64 build requires the app-local `vcruntime140.dll` and `vcruntime140_1.dll` at file version `14.51.36247.0` or later. PSUB checks both DLLs before compilation and checks their versions again in `exe.msi`. An explicit process-level `VCRedistDir` takes precedence over Visual Studio's `VCToolsRedistDir`. The selected root must contain one matching `x64\Microsoft.VC*.CRT` directory. [Visual C++ redistributable files](https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files) · [PSUB2-D results](PSUB2-D-RESULTS.md)

To reproduce the qualified runtime input when the Visual Studio default is older, use the Microsoft stable catalog package `Microsoft.VC.14.52.CRT.Redist.X64.base`, version `14.52.37029`. The [pinned Microsoft VSIX](https://download.visualstudio.microsoft.com/download/pr/aad09a18-fd5d-45d3-91e5-9fc87e932d9f/40d09d7e3ee369b84c7fb47cb76e773c54f2614e24d72fbcbf38a3821f67f86b/Microsoft.VC.14.52.CRT.Redist.X64.base.vsix) has SHA-256 `40d09d7e3ee369b84c7fb47cb76e773c54f2614e24d72fbcbf38a3821f67f86b`. [Visual Studio stable catalog](https://aka.ms/vs/stable/channel)

1. Verify the VSIX with `Get-FileHash -Algorithm SHA256` before opening it as a ZIP archive. Extract the two DLLs from `Contents/VC/Redist/MSVC/14.52.37025/x64/Microsoft.VC145.CRT/` into `x64\Microsoft.VC145.CRT\` under a dedicated build storage root.
2. Verify both file hashes below. Use `Get-AuthenticodeSignature` on each DLL and confirm status `Valid` and a Microsoft signer. Both DLLs have file version `14.52.37029.0`. The archive directory name identifies the redist layout.
3. Set `$env:VCRedistDir` to the build storage root above `x64` in the same PowerShell session that starts the CLI or GUI. In the build log, confirm that both `VC runtime` lines show `14.52.37029.0` when reproducing the qualification.

| File | Qualified SHA-256 |
|---|---|
| `vcruntime140.dll` | `eb1ee979bf02324712346e5bdbfc59c785388bc50d18cc2688aae4b0734915a0` |
| `vcruntime140_1.dll` | `a14b4a42a2c6df04d6d53a8340816023d953406f7f3d94996c7cab30c414ff63` |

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
- MSI packaging for CPython `3.11.x`, `3.12.x` and `3.13.18` expects HTML documentation under `Doc\build\html\`.
- PSUB now chooses the correct documentation build mode automatically before running `buildrelease.bat --skip-doc`.
- If you need to reproduce manually:
- For `3.10.x`, run `Doc\make.bat htmlhelp` after `Tools\msi\get_externals.bat`.
- For `3.11.x`, `3.12.x` and `3.13.18`, run `Doc\make.bat html` after `Tools\msi\get_externals.bat`.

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

To capture evidence for a manual source-directory build, run:

`.\Script\Capture-BuildEvidence.ps1 -SourcePath "C:\src\Python-<version>\Python-<version>" -ReleaseRoot "C:\python-releases"`

The evidence bundle now includes a presentation-friendly `summary.html` alongside the raw evidence files, so you can share a cleaner summary with reviewers or decision-makers without losing the technical artifacts.
