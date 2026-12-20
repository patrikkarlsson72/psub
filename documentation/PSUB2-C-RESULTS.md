# PSUB2-C — Shared bootstrap and target validation

PSUB2-C implements step 3. The CLI and the local PowerShell GUI use one version policy for executable discovery, interpreter identity and bootstrap/target decisions. The target comes from the source header in an extracted tree or the verified archive. The CLI records bootstrap and target versions separately in the terminal receipt and logs. The manual `-SourcePath` entry point retains explicit executable selection and can discover a compatible bootstrap when a path is omitted. [Bootstrap policy](setup_bootstrap_python.md)

## Compatibility decisions

- Python.org CPython 3.14.10 x64 is accepted for the 3.12.16 reference target. The manual 3.11.18 path is available based on the helper and HTML documentation probes. [Reference build](PSUB2-A-RESULTS.md#cpython-31216-x64-reference-run) · [Helper probes](PSUB1-B2-RESULTS.md#bootstrap-compatibility-findings)
- Installed Windows CPython 3.10 and 3.12 preserve the existing build paths. Python 3.10 as a target remains legacy manual only. WindowsApps aliases are rejected before probing.
- CPython 3.13 sources can be inspected. Both entry points deny building that target before step 4 qualification. The same compatibility message appears in either entry point.

## Verification

- PowerShell fixtures checked the reference and manual pairs, discovery ordering, explicit custom executable paths, wrong patch and architecture, prerelease and non-Windows interpreters, WindowsApps rejection and the 3.13 gate.
- The GUI's manual decision matched the CLI policy. The real CLI inspected the saved 3.13.18 archive and stopped before the toolchain. The GUI helper inspected the same archive without extraction and returned the same target and rejection. Windows interpreter identities in these tests were fixtures.
- The existing source and evidence fixtures and the portable archive validation tests covered digest enforcement, evidence failures and archive inspection without extraction.

The fixtures ran with PowerShell 7.4 and Python on Linux. Windows PowerShell 5.1 and the live GUI remain to be checked on Windows. The GUI checks archives synchronously with a 60-second timeout, so status requests can wait behind a large archive check. The full 3.12.16 reference build and PSUB2-B Windows qualification are deferred until after PSUB2-C review. No Windows build or installation was run for PSUB2-C.

Run the fixture with `tests/psub2-version-policy.tests.ps1`. On Linux, supply `-Python` and `-Archive313` to also exercise the CLI and GUI against a local 3.13 archive. Large fixture files and logs from this review are on the external SSD under `/mnt/VMDISK/VMs/PSUB2-C/`.
