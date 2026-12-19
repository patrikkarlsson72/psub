# PSUB1-B2 — Windows build environment provisioning

**Status:** Windows toolchain provisioning and its repeat run passed. Full qualification and the provisioned checkpoint require the enterprise-approved patched Python package.

## Preflight

The operator approved all four PSUB1-B1 acceptance checks. The `PSUBmachine-baseline` domain was running from `PSUB-Windows-Clean` with both optical drives empty and the guest agent responding. The live chain was the clean overlay backed by the standalone candidate disk. The external Samsung USB SSD was mounted as ext4 at `/mnt/VMDISK` and had approximately 469 GiB free before provisioning. The candidate had approximately 124.3 GiB free on its system volume. Both existing snapshot records were retained. No release build was run.

The script and guest-side artifacts are staged under `C:\PSUB-Provisioning`. This path is inside the candidate's system disk, backed by the external SSD. Host staging for archive verification is under `/mnt/VMDISK/VMs/PSUBmachine-baseline/provisioning/`. Installer logs and detailed run evidence are retained locally.

## Implementation and dependency verification

The [provisioning script and manifest](../provisioning/README.md) pin the VS and Git installers, require their Windows Authenticode signatures and expected publishers, and verify the SHA-256 of every staged installer and packaging archive. The initial native installers were started while PowerShell execution authorization was pending. The operator approved process-only `RemoteSigned` for script execution. The guest's machine, user, and Group Policy values were left intact.

| Dependency | Evidence |
|---|---|
| Visual Studio 2022 Build Tools | Fixed Microsoft installer for 17.14.47. SHA-256 matched the published Microsoft download identity, and Windows reported a valid Microsoft Corporation signature. Installer exit `0`. Installed version `17.14.38010.16`, MSVC `14.44.35207` for x64, x86 and ARM64, MSBuild `17.14.60.43110`, and SDK `10.0.26100.0`. |
| Git for Windows | 2.56.1.windows.2, x64. Release hash matched, Windows reported a valid Johannes Schindelin signature, and the installer returned `0`. |
| Windows prerequisites | .NET Framework Release `534296` is installed. Secure Boot and TPM readiness passed preflight. |
| CPython packaging archives | WiX 3.14, NuGet, redistributables, binutils, HTML Help, and GPG were staged and verified against the manifest. The archives are pinned to commits in CPython's binary dependency repository. Release-specific extraction, dependency configuration and documentation requirements belong to release qualification. |
| Bootstrap Python | Python.org's 3.12.16 release is source-only. The last official Windows installer, 3.12.10, predates later security patches. The operator selected an enterprise-approved patched Python package. The full stage requires its local manifest and validates exact version, x64 architecture, venv creation and pip. [Python 3.12.16 release](https://www.python.org/downloads/release/python-31216/) |

## Execution evidence

- Both `Toolchain` executions returned `0` and detected VS and Git as already compliant after the initial native installer runs. Each checked all eight cached files, including both installer signatures. In both runs, the existing PSUB CLI's discovery selected VS 2022 Build Tools, loaded `vcvars64.bat`, and resolved the requested SDK. The MSVC probes found compiler binaries for all three required targets.
- The native installation logs are retained under `C:\PSUB-Provisioning\initial-install-logs` and the script receipts under `C:\PSUB-Provisioning\runs`. The Windows PowerShell 5.1 parser passed. An omitted enterprise Python manifest and a manifest specifying 3.12.10 each returned exit `1`. The guest's default policy remained `Restricted` after the approved process-only runs. Windows Update reported no restart pending.
- Guest system free space fell from about 124.3 to 116.6 GiB across the stage, including setup and evidence. The guest cache held about 131 MiB. The external SSD had about 459 GiB free after provisioning.
- The VM remains on the existing clean overlay with empty optical drives. The original `PSUBmachine` definition and `LatestSnapshot1` metadata matched their preflight digests at verification.

## Checkpoint and recovery

`PSUB-Build-Provisioned` is pending full provisioning and a second successful full execution. The next checkpoint will be a cold, disk-only external overlay in the candidate directory. It requires a clean shutdown, empty optical drives in the persistent definition, verification of the full chain, and a media-free boot.

The existing `PSUB-Windows-Clean` checkpoint captures disk state. Its saved XML is available on the external SSD. The mutable UEFI and vTPM state stays in libvirt's protected managed locations. Export of that protected state and independent restore have not been tested. There were no restore operations.
