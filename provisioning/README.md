# Windows build environment provisioning

Run `Provision-WindowsBuildEnvironment.ps1` from an elevated 64-bit Windows PowerShell session with an approved script execution policy. The script reads `windows-build-tools.json` beside it. Set `WorkRoot` to an administrator-controlled directory on the authorized volume. For the reference VM, its system disk, package cache, and logs are backed by the external SSD. Run the VM mount and chain checks from the [baseline plan](../documentation/PSUB1-BASELINE-PLAN.md) before provisioning.

```powershell
.\provisioning\Provision-WindowsBuildEnvironment.ps1 -WorkRoot C:\PSUB-Provisioning -Stage Toolchain
```

The toolchain stage verifies Windows tar and .NET Framework 4.8 or later, installs missing VS 2022 and Git, checks compiler and SDK files, caches the CPython packaging archives, and exercises the existing PSUB CLI's discovery and environment import functions. It does this by parsing and loading those function definitions without invoking the build pipeline. Every acquired file is checked against its pinned SHA-256. The Microsoft and Git installers also require a valid Windows Authenticode signature and the expected publisher.

Run the full script twice with the same work root to provision and then verify the installed tools. Add `-TestCompatibility` to run the source-level compatibility checks.

```powershell
.\provisioning\Provision-WindowsBuildEnvironment.ps1 -WorkRoot C:\PSUB-Provisioning
.\provisioning\Provision-WindowsBuildEnvironment.ps1 -WorkRoot C:\PSUB-Provisioning -TestCompatibility
```

The full stage installs the pinned Python.org x64 binary machine-wide in `%ProgramFiles%\Python314` and exposes the explicit interpreter path in `evidence.json` for later use as PSUB's `-BootstrapPython`. GitHub-hosted preflight supplies `-HostedBootstrap` to reuse a signed interpreter with the pinned identity from the installation path or the runner tool cache. If neither candidate qualifies, this mode verifies the SHA-256 of CPython's official NuGet package, extracts it into the job work root, and verifies the executable's publisher signature and identity before use. The hosted mode leaves the runner's machine-wide Python installation alone. [CPython NuGet package](https://www.nuget.org/packages/python/3.14.10)

Both paths verify the version, x64 runtime, venv creation, pip in the venv, and certificate- and hostname-verified HTTPS to python.org. Use the same command after a requested restart. Exit code `3010` means restart and rerun. Exit `0` requires all selected stage probes to pass. Each run writes evidence and setup logs under `runs/`. A repeat run should show existing tools as already compliant and verify cached artifacts again.

## Dependency manifest

| Dependency | Pin and origin |
|---|---|
| Visual Studio 2022 Build Tools | Fixed Microsoft bootstrapper for 17.14.47, installation version 17.14.38010.16. An existing complete 17.14 instance at or above the floor is reusable if it contains every declared component and PSUB selects it. [Microsoft release history](https://learn.microsoft.com/en-us/visualstudio/releases/2022/release-history) |
| MSVC and Windows SDK | C++ Build Tools, MSVC v143 x64/x86 and ARM64, and SDK 10.0.26100.0. [Microsoft component catalog](https://learn.microsoft.com/en-us/visualstudio/install/workload-component-id-vs-build-tools?view=vs-2022) |
| Git for Windows | 2.56.1.windows.2, x64. [Official release](https://github.com/git-for-windows/git/releases/tag/v2.56.1.windows.2) |
| Bootstrap Python | Official Python.org Python 3.14.10 x64 Windows installer, pinned to its published SHA-256 and Python Software Foundation Authenticode publisher. The version is the requested compatibility candidate. [Python.org release](https://www.python.org/downloads/release/python-31410/) |
| CPython packaging | .NET 4.8+, Windows tar, and commit-pinned CPython 3.12.16 installer archives for WiX, NuGet, redistributables, binutils, HTML Help, and GPG. The archive digests were recorded from the exact upstream commit downloads. Source-local layout and release-specific dependencies, including a fresh venv with `Doc\requirements.txt`, are materialized during release qualification. Legacy 3.10 .NET 3.5 qualification is separate. [CPython installer externals](https://github.com/python/cpython/blob/v3.12.16/Tools/msi/get_externals.bat) |

The optional compatibility probes use SHA-256-pinned official source releases 3.11.18, 3.12.16, and 3.13.18. They exercise the command-line initialization of the external-dependency and Windows layout helpers with `--help`. Each release gets a fresh venv for installing its actual documentation requirements, checking the engine's `setuptools<81` compatibility dependency, and running the Sphinx dummy builder against the upstream documentation tree. The dummy builder parses the documentation without generating HTML or compiling CPython. Package resolutions and probe output are retained for review. These are compatibility probes rather than end-to-end release qualification.

For CI, use an elevated Windows runner with enterprise-approved package access and an explicit work root. Review newly published fixes before refreshing pins. Preserve evidence and installer logs privately and publish only a sanitized summary. Build and release promotion are separate workflow stages.
