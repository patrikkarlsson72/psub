# PSUB1-B2 — Windows build environment provisioning

**Status:** Windows toolchain provisioning, the repeat run, and all three source-level compatibility checks passed. The media-free `PSUB-Build-Provisioned` checkpoint was created and verified by booting the candidate. End-to-end release qualification remains pending.

## Preflight

The operator approved all four PSUB1-B1 acceptance checks. The `PSUBmachine-baseline` domain was running from `PSUB-Windows-Clean` with both optical drives empty and the guest agent responding. The live chain was the clean overlay backed by the standalone candidate disk. The external Samsung USB SSD was mounted as ext4 at `/mnt/VMDISK` and had approximately 469 GiB free before provisioning. The candidate had approximately 124.3 GiB free on its system volume. Both existing snapshot records were retained. No release build was run.

The script and guest-side artifacts are staged under `C:\PSUB-Provisioning`. This path is inside the candidate's system disk, backed by the external SSD. Host staging for archive verification is under `/mnt/VMDISK/VMs/PSUBmachine-baseline/provisioning/`. Installer logs and detailed run evidence are retained locally.

## Implementation and dependency verification

The [provisioning script and manifest](../provisioning/README.md) pin the VS and Git installers, require their Windows Authenticode signatures and expected publishers, and verify the SHA-256 of every staged installer and packaging archive. The initial native installers were started while PowerShell execution authorization was pending. The operator approved process-only `RemoteSigned` for script execution. The guest's machine, user, and Group Policy values were left intact.

| Dependency | Evidence |
|---|---|
| Visual Studio 2022 Build Tools | Fixed Microsoft installer for 17.14.47. SHA-256 matched the published Microsoft download identity, and Windows reported a valid Microsoft Corporation signature. Installer exit `0`. Installed version `17.14.38010.16`, MSVC `14.44.35207` for x64, x86 and ARM64, MSBuild `17.14.60.43110`, and SDK `10.0.26100.0`. |
| Git for Windows | 2.56.1.windows.2, x64. Release hash matched, Windows reported a valid Johannes Schindelin signature, and the installer returned `0`. |
| Windows prerequisites | .NET Framework Release `534296` is installed. Secure Boot and TPM readiness passed preflight. `NetFx3` is disabled with payload removed. It remains a separate legacy 3.10 requirement. |
| CPython packaging archives | WiX 3.14, NuGet, redistributables, binutils, HTML Help, and GPG were staged and verified against the manifest. The archives are pinned to commits in CPython's binary dependency repository. Confirmed WiX targets, candle and light, NuGet, dlltool, and VC runtime DLLs are present in the expected archives. Their release-specific layout and use remain for release qualification. |
| Bootstrap Python | Official Python 3.14.10 x64 from Python.org, installed machine-wide at `C:\Program Files\Python314\python.exe`. Install exit `0`. The downloaded SHA-256 `92480239264744fe0386a1bd8275786fefa126e3129e56a68e22b52c73329965` matched the release page. Windows reported a valid Authenticode signature from Python Software Foundation. Venv creation, pip 26.2.2, and an HTTPS request to python.org with required certificate and hostname validation passed. [Official installer](https://www.python.org/ftp/python/3.14.10/python-3.14.10-amd64.exe) · [Published checksum](https://www.python.org/downloads/release/python-31410/#files) |

## Execution evidence

- Both `Toolchain` executions returned `0` and detected VS and Git as already compliant after the initial native installer runs. Each checked all eight cached files, including both installer signatures. In both runs, the existing PSUB CLI's discovery selected VS 2022 Build Tools, loaded `vcvars64.bat`, and resolved the requested SDK. The MSVC probes found compiler binaries for all three required targets.
- The native installation logs are retained under `C:\PSUB-Provisioning\initial-install-logs` and the script receipts under `C:\PSUB-Provisioning\runs`. The Windows PowerShell 5.1 parser passed. An omitted enterprise Python manifest and a manifest specifying 3.12.10 each returned exit `1`. The guest's default policy remained `Restricted` after the approved process-only runs. Windows Update reported no restart pending.
- Guest system free space fell from about 124.3 to 116.6 GiB across the stage, including setup and evidence. The guest cache held about 131 MiB. The external SSD had about 459 GiB free after provisioning.
- In the initial toolchain-only phase, the VM remained on the clean overlay with empty optical drives. The original `PSUBmachine` definition and `LatestSnapshot1` metadata matched their preflight digests at that verification.
- In the revised run, provisioning reused VS and Git, installed the official installer, and returned `0` in 51 seconds. The ARM64 compiler's `/arm64EC` probe produced an object with machine type `A641` and exit `0`. The probe compiles a local one-function sample. No CPython compilation or installer build occurred. [Microsoft ARM64EC object type](https://learn.microsoft.com/en-us/windows/arm/arm64ec#identifying-arm64ec-binaries-and-apps)
- The revised work ran only on `PSUBmachine-baseline`. The old VM and its failed build were outside this assessment.
- The revised compatibility run returned `0` in 456 seconds. An identical repeat of the standard full provisioning command returned `0` in 14 seconds, with all three installed tools marked already compliant. There was no pending restart and the guest's default execution policy remained `Restricted`.
- The external USB SSD had about 445 GiB free before and after the revised run. The guest had about 114.1 GiB free at verification, and its verified installer and source cache used about 224 MiB. The active clean overlay was allocated about 18.6 GiB immediately before the provisioned checkpoint. The logs, installer receipts, pip resolutions, and per-probe exit codes are in `C:\PSUB-Provisioning\runs\` on the candidate disk.

## Bootstrap compatibility findings

| Official source release | Helper initialization | Fresh documentation venv | Sphinx documentation parse |
|---|---|---|---|
| [3.11.18](https://www.python.org/downloads/release/python-31118/) | Both helpers exited `0` | Requirements, `pkg_resources` and `pip check` passed | Sphinx 7.2.6, exit `0` |
| [3.12.16](https://www.python.org/downloads/release/python-31216/) | Both helpers exited `0` | Requirements, `pkg_resources` and `pip check` passed | Sphinx 8.2.3, exit `0` |
| [3.13.18](https://www.python.org/downloads/release/python-31318/) | Both helpers exited `0` | Requirements, `pkg_resources` and `pip check` passed | Sphinx 8.2.3, exit `0` |

The manifest pins the published source archive hashes. The probes ran `PCbuild\get_external.py --help` and `PC\layout\main.py --help`, installed each release's `Doc\requirements.txt` in a separate clean venv, and exercised the CLI's `setuptools<81` compatibility step. The Sphinx dummy builder parsed each source tree. The 3.13 rediraffe extension skipped redirect generation for the dummy builder. HTML output, actual dependency acquisition through the helpers, compilation, MSI packaging, and installer behavior remain end-to-end checks.

The CLI accepts an explicit runnable `-BootstrapPython` path and rejects the WindowsApps alias. Its default still points to a Python 3.12 placeholder, and the CLI does not validate minor-version compatibility. The local UI recognized VS 2022 Build Tools, MSVC and SDK `10.0.26100.0`, then rejected the real Python 3.14.10 path because its bootstrap allowlist only includes 3.10 and 3.12. This was reproduced using the existing UI validation functions with the actual installed interpreter. A future change needs a shared validated CLI/UI bootstrap policy and updated defaults, messages, and labels. Application changes require separate approval. [CLI default and version check](../Script/Build-PythonRelease.ps1#L1-L7) · [CLI runnable check](../Script/Build-PythonRelease.ps1#L422-L432) · [UI allowlist](../Script/Build-PythonRelease-UI-Simple.ps1#L944-L967) · [UI input validation](../Script/Build-PythonRelease-UI-Simple.ps1#L1056-L1083)

The 3.14.10 pin follows the requested compatibility experiment. Python.org has since published 3.14.11. Review and qualify the current official servicing release before production adoption. Full Python 3.14 bootstrap support remains subject to successful end-to-end release builds. [Python 3.14.11 release](https://www.python.org/downloads/release/python-31411/)

## Checkpoint and recovery

`PSUB-Build-Provisioned` was created after a clean guest-agent shutdown. Both optical drives were empty in the persistent definition and saved snapshot XML. The current cold, disk-only external snapshot has parent `PSUB-Windows-Clean`. The parent's saved XML matched its preflight digest.

The live chain verified by libvirt starts with `PSUB-Build-Provisioned.qcow2`, backed by `PSUB-Windows-Clean.qcow2` and the standalone base `PSUBmachine-baseline.qcow2`. All three files are in `/mnt/VMDISK/VMs/PSUBmachine-baseline/`. Private snapshot and persistent-domain XML exports are in that directory under `checkpoint-metadata/`. Approximately 445 GiB remained free on the external SSD after starting the candidate.

After boot, Windows reported Enterprise Evaluation 26H2 build `26300.10251`, Secure Boot enabled, TPM ready, zero loaded optical media, IPv4 Internet connectivity, Python `3.14.10`, and no pending Windows Update restart. The guest agent responded from the host. The candidate is running.

The checkpoints capture disk state. The mutable UEFI and vTPM state stays in libvirt's protected managed locations, outside these disk-only snapshots. Export of that protected state and independent restore remain unverified. Windows reported a fully encrypted system volume with protection off and no key protectors. No encryption settings were changed and no restore was performed.
