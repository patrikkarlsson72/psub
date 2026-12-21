# PSUB2-A — Unattended execution and exit codes

PSUB2-A covers step 1 of the approved implementation plan. Source and artifact validation, shared CLI/GUI version handling and Python 3.13 qualification are separate steps. [PSUB2 implementation plan](PSUB2-IMPLEMENTATION-PLAN.md)

## Execution contract

Run the existing CLI with Windows PowerShell 5.1, `-NoProfile -NonInteractive -File`, `-Unattended`, an explicit source path and an explicit bootstrap executable. The CLI writes a main log, per-command stdout and stderr logs, and a terminal JSON receipt. The receipt gives the failing stage and raw native exit code when available. A native timeout defaults to 7200 seconds per command. Unattended builds require successful Build Evidence capture and a written success receipt before the CLI returns `0`. The MSI failure-text check still rejects a batch that exits `0` after reporting a build failure. [Release runbook](release_runbook.md#unattended-windows-powershell-51-build)

The GUI observes the PowerShell child directly and checks its exit code against the receipt. An interrupted child or one that exits without a matching result is shown as failed. Completed runs retain their diagnostics in the build logs. The external console closes when the child exits.

CPython's documentation batch runs with the venv interpreter and Sphinx. Its helper installs inherit the venv and non-interactive pip settings. Build Evidence records the venv interpreter, pip, Sphinx and the installed package versions, including setuptools.

## Windows execution tests

The checks ran under Windows PowerShell `5.1.26100.10248`. The execution fixtures use the real CLI and Visual Studio environment with short stand-ins for the compiler and packaging batches. They exercise source, release and log paths containing spaces. [Test script](../tests/psub2-execution.tests.ps1)

| Case | Observed result |
|---|---|
| Successful HTML and CHM fixtures | Child exit `0`, receipt `success` at `complete` and Build Evidence written |
| Native failure | Child exit `1`, raw `37` at `pcbuild-externals`, both output streams retained |
| MSI failure text on stderr | Child exit `1`, raw `0` at `msi` |
| Timeout | Child exit `1`, receipt `timeout` at `pcbuild-externals`, partial output retained and the fixture's descendant stopped |
| Evidence write failure | Child exit `1` and failure at `evidence` |
| GUI child interrupted or missing a receipt | Failed status with the observed child exit code, including rejection of exit `0` without a receipt |
| GUI launch and polling through HTTP | Success with child exit `0`, and native failure with child exit `1` and stage exit `37` |

A documentation probe ran CPython 3.11.18's `Doc\make.bat html` with Python.org 3.14.10 x64 and a fresh venv. Sphinx 7.2.6 produced `Doc\build\html\index.html`. The probe stopped at fixture packaging after verifying the documentation output. [CPython 3.11.18 provisioning record](PSUB1-B2-RESULTS.md#bootstrap-compatibility-findings)

Additional CLI checks passed for a relative release path, manual evidence opt-out and missing mandatory unattended inputs.

## CPython 3.12.16 x64 reference run

The reference build used a disposable libvirt overlay backed by the approved `PSUB-Build-Provisioned` checkpoint. Both the overlay and build workspace were on the external SSD. The run freshly extracted the same Python.org archive used in PSUB1-C1 and checked its SHA-256 against the PSUB1 signature-verification record. It used Python.org Python `3.14.10` x64, Visual Studio 2022 Build Tools `17.14.47`, MSVC `14.44.35207`, Windows SDK `10.0.26100.0` and WiX `3.14.1.8722`. [Provisioned toolchain](PSUB1-B2-RESULTS.md) · [PSUB1 reference build and source identity](PSUB1-C1-RESULTS.md)

The Windows PowerShell child ran with `-NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File`, `-Unattended`, build ID `PSUB2-A-reference`, source `C:\PSUB2A\Python-3.12.16`, release root `C:\PSUB2A\release` and main log `C:\PSUB2A\logs\reference-run.log`. It used a fresh documentation venv under the source tree.

The child process returned `0` and the receipt reported `success` at `complete` after 48 min 43 sec. Both PGO passes completed all 43 selected test files. Training took 11 min 24 sec and 10 min 44 sec. Guest free space fell from 111.49 GiB at the first in-run sample to a sampled low of 108.23 GiB. The 3.11 documentation and short execution tests shared the guest during part of this run, so the disk and elapsed-time measurements include their impact.

Build Evidence recorded Sphinx 8.2.3, pip 26.2.2, setuptools 80.10.2, blurb 2.3.0, python-docs-theme 2026.9.1 and sphinx-lint 1.1.0 from the documentation venv. The before and after inventories of the machine-wide bootstrap packages matched byte for byte.

The 64-bit runtime reported 3.12.16. All 48 collected files matched the PSUB1-C1 inventory by name. Their types were the unsigned bundle, 22 component MSIs, 23 WiX symbol databases, an embeddable ZIP and a NuGet package. The bundle and component product versions matched `3.12.16150.0` and every component MSI reported `x64;1033`. An independent post-build check matched each current file to its source output, release ZIP member and Build Evidence hash. The archive is `Python-3.12.16_20261220_110346.zip` with SHA-256 `14382ef01aec7eb8d85754a975d61c14921883cb6f66df38dd1f21f6038caee7`. [PSUB1-C1 artifact comparison](PSUB1-C1-RESULTS.md#artifact-verification)

The long run used scripts staged outside a Git checkout and started before the final preflight and receipt refinements. The final execution fixtures, relative-output and manual-mode checks exercised those paths separately.

## Installer preservation

The installer tests used a disposable overlay of the PSUB1-C2 installer guest. The release ZIP travelled on a read-only ISO. The guest checked the transfer hash and the extracted bundle hash before running setup. [PSUB1-C2 comparison cases](PSUB1-C2-RESULTS.md)

Offline installation and removal both returned `0` with no active network adapters. Setup installed the debug executable and PDB from local payloads. Runtime probes confirmed 3.12.16 x64, SSL, SQLite, Tcl/Tk, ctypes and venv. The test reinstalled bundled pip 25.0.1 with `--no-index`, passed `pip check` and removed the executable and registration. The install and uninstall took 48.9 and 78.5 seconds respectively.

With the network link up, silent installation and removal returned `0` in 102.1 and 46.8 seconds. The runtime and bundled-pip checks passed again. The executable and registration were absent after removal.

The official 3.12.10 installer returned `0` in 42.0 seconds. The PSUB bundle detected a related `MajorUpgrade`, returned `0` in 179.2 seconds and upgraded the existing install directory to 3.12.16. Removing the upgraded bundle returned `0` in 55.6 seconds. Neither interpreter nor either bundle registration remained.

The interactive test used a temporary standard user on the installer overlay. **Install Now** completed one WiX Burn apply and setup returned `0`. The user-scoped runtime reported 3.12.16 and pip 25.0.1. The launcher resolved `py -3.12` to 3.12.16. Bundle removal and the separate launcher removal returned `0`, and both executables were absent afterward.

## Evidence and retained environments

The verification overlays, release ZIP, stage logs and installer receipts are retained privately at `/mnt/VMDISK/VMs/PSUB2-A/` on the external SSD. The original, build reference and installer reference guests stayed shut down. Their persistent definitions, the checked snapshot XML and the reference disk sizes and modification times matched the preflight records.
