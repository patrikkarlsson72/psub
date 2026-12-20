# PSUB2-B — Verified source and validated release output

PSUB2-B implements step 2 of the approved plan. The manual `-SourcePath` workflow remains available with its existing output layout and evidence options. Python 3.10 is legacy/EOL and excluded from mandatory qualification. [PSUB2 plan](PSUB2-IMPLEMENTATION-PLAN.md) · [Python version status](https://devguide.python.org/versions/)

## Release validation

An unattended build requires an archive and an independently obtained expected SHA-256. PSUB verifies the private archive copy before extraction and uses that copy to create the run's source tree. The accepted formats are XZ or gzip tarballs and ZIP files with one final CPython 3.11, 3.12 or 3.13 source root. The extractor accepts ordinary files and directories and rejects links, special entries, Windows path conflicts and known build-output paths. Each build has its own source tree, documentation venv, temporary directory and staging directory.

The release checks use the version from the verified source. They check that the AMD64 executables and DLLs in the embeddable and NuGet packages match the built runtime. They check bundle and MSI metadata and use the build's WiX Dark tool to read the Burn manifest without executing setup. The external payloads must be present in the staged files and match the sizes and hashes in the bundle manifest. The release ZIP must contain exactly the staged inventory and every member is read and hashed. Build Evidence checks that the files and ZIP still match the validated hashes and records the source digest, version, architecture and external payloads. Promotion moves the validated artifacts, ZIP and evidence together. The terminal success receipt identifies the promoted paths. [Release runbook](release_runbook.md)

## Verification

| Check | Result |
|---|---|
| Archive intake | Verified and extracted the pinned CPython 3.11.18, 3.12.16 and 3.13.18 source archives independently on the external SSD |
| Source rejection fixtures | Digest mismatch, unsafe paths, links, special entries, duplicate paths, mismatched versions, pre-existing workspace and stale build output refused |
| Artifact fixtures | Wrong runtime-package version or architecture, missing or altered external MSI, unresolved MSI reference and ZIP inventory or content mismatch refused |
| PowerShell integration fixtures | CLI returned nonzero with retained logs for a digest mismatch. Evidence recorded successful validation and failed when the evidence file could not be written or the ZIP had changed |
| Preserved reference artifact | Rechecked the PSUB2-A 3.12.16 x64 reference archive and a ZIP rebuilt from its 48 files. Confirmed the embeddable and NuGet package identities, matching runtime binaries and all 12 external payloads against the manifest extracted from its bundle |
| Local operator UI | Exercised archive and manual-source routing and checked JavaScript syntax |

An independent review identified a GUI regression that blocked the manual source path. The corrected archive and manual routes both passed the local JavaScript checks.

The initial checks used PowerShell 7.4 and Python on Linux and inspected the preserved Windows artifact statically. The subsequent Windows qualification exercised PowerShell 5.1, the live GUI and a fresh unattended 3.12.16 x64 build through Windows Installer COM, WiX Dark, ZIP validation and release promotion. Python 3.13 archive intake passed. Its end-to-end Windows build remains part of step 4. [PSUB2-B/C Windows qualification](PSUB2-BC-WINDOWS-QUALIFICATION.md)

Run the portable checks with `python -m unittest discover -s tests -p test_psub_validation.py`. Use `tests/psub2-validation.tests.ps1` for the PowerShell CLI and evidence fixtures. On Windows, pass an existing documentation venv with `-PreparedDocVenv`. The existing `tests/psub2-execution.tests.ps1` batch fixtures exercise the manual entry point and support an optional `-IncludeLegacy` CHM case.

The local verification workspaces and reference artifact copies remain on the external SSD under `/mnt/VMDISK/VMs/PSUB2-B/`.
