# Windows build environment provisioning

Run `Provision-WindowsBuildEnvironment.ps1` from an elevated 64-bit Windows PowerShell session with an approved script execution policy. The script reads `windows-build-tools.json` beside it. Set `WorkRoot` to an administrator-controlled directory on the authorized volume. For the reference VM, its system disk, package cache, and logs are backed by the external SSD. Run the VM mount and chain checks from the [baseline plan](../documentation/PSUB1-BASELINE-PLAN.md) before provisioning.

```powershell
.\provisioning\Provision-WindowsBuildEnvironment.ps1 -WorkRoot C:\PSUB-Provisioning -Stage Toolchain
```

The toolchain stage verifies Windows tar and .NET Framework 4.8 or later, installs missing VS 2022 and Git, checks compiler and SDK files, caches the CPython packaging archives, and exercises the existing PSUB CLI's discovery and environment import functions. It does this by parsing and loading those function definitions without invoking the build pipeline. Every acquired file is checked against its pinned SHA-256. The Microsoft and Git installers also require a valid Windows Authenticode signature and the expected publisher.

When the enterprise-approved Python package is available, put its manifest in protected local storage and run the full script twice with the same work root.

```powershell
.\provisioning\Provision-WindowsBuildEnvironment.ps1 -WorkRoot C:\PSUB-Provisioning -BootstrapManifest C:\PSUB-Provisioning\approved-python.json
```

The full stage exposes the explicit path to the installed Python interpreter in `evidence.json` for later use as PSUB's `-BootstrapPython`. It verifies the version, x64 runtime, documentation venv creation, and pip in the venv. The packaged interpreter is retained under the work root. Use the same command after a requested restart. Exit code `3010` means restart and rerun. Exit `0` requires all selected stage probes to pass. Each run writes an evidence JSON and setup logs under `runs/`. A repeat run should show existing tools as already compliant and verify cached archives again.

## Dependency manifest

| Dependency | Pin and origin |
|---|---|
| Visual Studio 2022 Build Tools | Fixed Microsoft bootstrapper for 17.14.47, installation version 17.14.38010.16. An existing complete 17.14 instance at or above the floor is reusable if it contains every declared component and PSUB selects it. [Microsoft release history](https://learn.microsoft.com/en-us/visualstudio/releases/2022/release-history) |
| MSVC and Windows SDK | C++ Build Tools, MSVC v143 x64/x86 and ARM64, and SDK 10.0.26100.0. [Microsoft component catalog](https://learn.microsoft.com/en-us/visualstudio/install/workload-component-id-vs-build-tools?view=vs-2022) |
| Git for Windows | 2.56.1.windows.2, x64. [Official release](https://github.com/git-for-windows/git/releases/tag/v2.56.1.windows.2) |
| Bootstrap Python | Enterprise-approved CPython 3.12 x64 at 3.12.16 or later. Python.org ships 3.12.16 as source only, and its last 3.12 Windows installer is 3.12.10. The full stage requires the separate approved package manifest. [Python.org release](https://www.python.org/downloads/release/python-31216/) |
| CPython packaging | .NET 4.8+, Windows tar, and commit-pinned CPython 3.12.16 installer archives for WiX, NuGet, redistributables, binutils, HTML Help, and GPG. The archive digests were recorded from the exact upstream commit downloads. Source-local layout and release-specific dependencies, including a fresh venv with `Doc\requirements.txt`, are materialized during release qualification. Legacy 3.10 .NET 3.5 qualification is separate. [CPython installer externals](https://github.com/python/cpython/blob/v3.12.16/Tools/msi/get_externals.bat) |

The local Python manifest uses `version` for the exact patch version, `kind` for `archive`, `exe`, or `msi`, and `pythonRelativePath` for the path to `python.exe` within the version-specific install directory. Its `package` object records `file`, `sha256`, the expected `publisher` for an installer, and an HTTPS `uri` when downloading. An approved offline file must already be under `WorkRoot\cache` with that filename. For installers, supply the vendor-supported quiet `arguments` as an array, using `{InstallRoot}` for the script's version-specific destination. The MSI path already adds standard quiet, logging, and no-restart options. Archives must contain a complete self-contained runtime with venv and bundled pip. Keep enterprise URLs and local manifests out of Git.

For CI, use an elevated Windows runner with enterprise-approved package access, an explicit work root, and the approved bootstrap manifest. Review newly published fixes before refreshing pins. Preserve evidence and installer logs privately and publish only a sanitized summary. The script provisions and verifies the environment. Build and release promotion are separate workflow stages.
