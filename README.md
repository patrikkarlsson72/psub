# PSUB - Python Security Update Builder

PSUB is a PowerShell toolkit for building CPython releases on Windows. It provides a command-line build script and a simple local web UI for running builds with the required Windows toolchain.

This repository is organized as a practical build tool first. The README is intentionally short and focused on getting started quickly.

## Quick Overview

- Windows-based toolkit for Python security release builds
- Verifies source archives and stages validated releases in unattended mode
- Includes both a CLI workflow and a local web UI

## Required Project Layout

Keep these folders together in the same relative structure:

```text
PSUB/
|-- Script/
|-- documentation/
`-- assets/
```

`output/` and log files are local runtime artifacts and do not need special handling in this README.

## Prerequisites

Before starting a build, make sure the machine has:

- Visual Studio 2022 with the required C++ toolchain components
- Visual Studio 2019 only if you need the fallback path
- Windows SDK `10.0.19041.0` or later (Windows 10 SDK or Windows 11 SDK)
- A Windows CPython bootstrap allowed for the selected target. The 3.12.16 and 3.13.18 qualification builds use Python.org 3.14.10 x64. [Bootstrap policy](documentation/setup_bootstrap_python.md)
- Git for Windows if you want repo operations and build metadata support
- .NET Framework 3.5 for legacy WiX/MSI build flows such as Python 3.10

For the full checklist and setup details, see [documentation/prerequisites_overview.md](documentation/prerequisites_overview.md).

## Quick Start

For a validated archive build, use the [unattended workflow](documentation/release_runbook.md#unattended-windows-powershell-51-build). For a manual build from an extracted tree, use the steps below.

### 1. Prepare CPython source

Extract the CPython source tree to a local folder, for example:

```powershell
C:\src\Python-3.11.14\Python-3.11.14
```

### 2. Run the CLI build

From the repository root:

```powershell
.\Script\Build-PythonRelease.ps1 -SourcePath "C:\src\Python-3.11.14\Python-3.11.14"
```

Useful optional parameters include:

- `-BootstrapPython` to point to the Python used for helper scripts
- `-VenvName` to control the documentation virtual environment folder
- `-ReleaseRoot` to choose where collected release output is stored
- `-WinSdkVersion` to request a specific installed Windows SDK version

### 3. Or start the web UI

```powershell
.\Script\Build-PythonRelease-UI-Simple.ps1 -Port 8080
```

The UI prefers port `8080`, but automatically falls back to a free localhost port if `8080` is already in use. The script opens the correct URL in your browser and also prints it in the console.
Build helper files and logs are written under the repo `logs` folder, and the UI no longer launches the build with `ExecutionPolicy Bypass`.

The UI helps you check prerequisites, read the local documentation, configure build settings, and monitor build progress.

## More Documentation

- [documentation/prerequisites_overview.md](documentation/prerequisites_overview.md)
- [documentation/python_build_minimal_guide.md](documentation/python_build_minimal_guide.md)
- [documentation/release_runbook.md](documentation/release_runbook.md)
- [documentation/secure_build_checklist.md](documentation/secure_build_checklist.md)

## Build Evidence

After a successful release build, `Build-PythonRelease.ps1` now captures a local evidence bundle automatically by default.

You can still run it manually when needed:

```powershell
.\Script\Capture-BuildEvidence.ps1 -SourcePath "C:\src\Python-3.11.14\Python-3.11.14" -ReleaseRoot "C:\python-releases"
```

This collects build metadata, `pip freeze`, SHA256 checksums for the release artifacts, and a presentation-friendly `summary.html` report inside the evidence bundle. For a manual run, use `-CaptureEvidence $false` to skip automatic capture. Unattended runs require Build Evidence.

## Target versions

- Python 3.11 and 3.12 use the existing Windows x64 build paths.
- Standard CPython 3.13.18 x64 is qualified for unattended archive and manual source-directory builds with Python.org CPython 3.14.10 x64. [Visual C++ runtime prerequisite](documentation/release_runbook.md#visual-c-runtime-for-cpython-31318-x64) · [Qualification results](documentation/PSUB2-D-RESULTS.md)
- Python 3.10 is legacy/EOL. The manual source-directory workflow remains available and 3.10 is outside mandatory qualification. [Python version status](https://devguide.python.org/versions/)

## License

This project is provided as-is for building Python distributions. When distributing built binaries, ensure compliance with the [Python license](https://docs.python.org/3/license.html).
