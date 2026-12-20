# PSUB2-B/C — Windows qualification

The PSUB2-C architecture review passed before this run. The build and GUI checks used Windows 11 Enterprise Evaluation x64 26H2 build `26300.10251`, Windows PowerShell `5.1.26100.10248` and the existing Python.org CPython 3.14.10 x64 bootstrap. Separate disposable Windows VM overlays on the external SSD held the build, automated and GUI checks, and installer tests. [PSUB2 implementation plan](PSUB2-IMPLEMENTATION-PLAN.md)

## Automated and live GUI checks

| Acceptance check | Windows result |
|---|---|
| PowerShell 5.1 parsing | All PowerShell scripts in `Script/` and `tests/` parsed. The GUI's auto-detect response now evaluates the optional Python path before creating the response hashtable, so the script loads in PowerShell 5.1. |
| Verified source and staged release | All 12 Python tests passed, including digest, path and link safety, stale output, runtime package identity, external MSI and ZIP checks. The CLI digest mismatch left its failed receipt and logs. Evidence tests accepted intact output and rejected an unwritable evidence path and a changed ZIP. |
| Version decisions | Policy tests passed for the approved pairs, manual versus unattended usage, incompatible patches and architectures, WindowsApps rejection and target-aware discovery. The rejected `3.11.99` manual pair has an explicit policy assertion. |
| Manual execution and failures | All nine execution checks passed with the supported 3.11.18 manual fixtures and the real 3.14.10 bootstrap. Coverage included HTML success, native exit 37, MSI failure text with native exit 0, timeout and child cleanup, evidence-write failure, and GUI success, failure, missing result and interruption. |
| Live PowerShell GUI | The local server verified the real 3.12.16 archive and reported a digest mismatch for the wrong expected hash. It rejected the verified 3.13.18 archive and WindowsApps aliases. It launched and monitored the manual success and native failure fixtures, exposed their logs, and returned the expected native failure for a verified archive fixture without publishing a release. |
| Browser rendering | Headless Chromium connected to the Windows GUI through a temporary loopback bridge. It showed pending readiness, manual 3.11.18 readiness and WindowsApps rejection. It uploaded a 3.12.16 fixture archive, kept Start Build disabled while the expected digest was missing or mismatched, and displayed process exit 1 and stage exit 37 after starting the verified archive fixture. |
| Upstream 3.11 HTML | The CLI ran upstream CPython 3.11.18's `Doc\make.bat` with its documentation venv and produced a 14,608-byte `index.html`. This was a documentation probe with fixture compile and MSI stages. |

The validation test writes portable ZIP member paths and captures expected native stderr under PowerShell 5.1 before asserting the exit code and evidence. The version policy and archive containment checks retain their existing rules. The optional Python 3.10 CHM test remains outside mandatory qualification. [PSUB2-B results](PSUB2-B-RESULTS.md) · [PSUB2-C results](PSUB2-C-RESULTS.md)

The CLI and GUI reported the same policy message for the verified 3.13.18 source archive. The CLI returned 1 at `version-policy` before invoking the toolchain. The GUI denied the build request with HTTP 400. [Bootstrap policy](setup_bootstrap_python.md)

## CPython 3.12.16 x64 reference build

The CLI ran with `-NoProfile`, `-NonInteractive`, process-scoped `RemoteSigned` and `-Unattended`. The inputs specified the pinned source archive and expected SHA-256, an explicit 3.14.10 x64 bootstrap, Windows SDK `10.0.26100.0` and a fresh release root. The build used Visual Studio 2022 Build Tools `17.14.47` with MSVC `14.44.35207`.

The official XZ archive matched SHA-256 `b5796915dc45ff745cfb4e990a7e7c93d6f546328a102ce31448d69ebc37575c`. Its detached OpenPGP signature verified again using the release manager key pinned in PSUB1-C1. PSUB copied and verified the archive before extraction into a fresh per-run workspace. [PSUB1-C1 source verification](PSUB1-C1-RESULTS.md#environment-and-source-verification)

The first attempt, `PSUB2-BC-31216` at commit `f0e54ecd`, completed compilation, HTML documentation, WiX packaging and payload validation. It failed after 41 min 32 sec when the Windows Installer COM objects held `tcltk_d.msi` open during ZIP creation. The child exited with code 1, the terminal receipt identified the `zip` stage, and the staged release stayed private. The fix releases the summary, record, view and database objects before leaving each MSI check, then releases the installer object. A targeted PowerShell 5.1 check could open all 22 MSIs exclusively immediately after the fixed function returned and independently verified a ZIP of the 48 staged artifacts.

The preflight check against those artifacts also found that PowerShell 5.1 wrapped the decoded external payload array during JSON serialization. An early retry was stopped in compilation while the CLI was corrected to record a flat list of payload names. The corrected CLI expression and strict Build Evidence accepted the real ZIP and recorded all 12 payload names in private preflight staging.

The fresh run `PSUB2-BC-31216-final` completed from clean commit `8c43234f78a5f9b4edcc6357f6082fbc2950be8e`. The native PowerShell child exited with code 0, and the terminal receipt recorded `success` at `complete`. Both profile-guided training passes succeeded, each reporting 9,116 tests run and 262 skipped. The documentation venv used Python 3.14.10, pip 26.2.2 and Sphinx 8.2.3. The machine-wide bootstrap package inventories matched byte for byte before and after the build.

| Measurement | Result |
|---|---|
| CLI wall time | 53 min 45 sec |
| Guest free space at start and minimum sampled, every 10 seconds | 108.56 GiB → 105.57 GiB |
| Peak sampled reduction in guest free space | 2.98 GiB |
| Collected artifacts | 48 files, 121,098,392 bytes total |
| Release ZIP | 104,398,882 bytes, SHA-256 `f4a90e3c45dffe95574886fac52d8c8a262df239d0a88204f05b95d6de335fbb` |
| Unsigned x64 installer bundle | SHA-256 `62fdb11ea6979f97189216b06fc364a2d00aebab6a4804665e27e0c2dbe7902d` |

The built interpreter reported Python 3.12.16 with 64-bit pointers. The embeddable ZIP, NuGet package, 22 component MSIs, installer bundle and 23 WiX symbol databases matched the PSUB1 file inventory. The file and product version of the bundle and the product version of all component MSIs were `3.12.16150.0`. The MSIs reported `x64;1033`. WiX Dark extracted the Burn manifest, and the pipeline validated the local payloads, including all 12 external payload names matching PSUB1. The pre-promotion checks verified the ZIP and complete Build Evidence. An independent pass matched the final 48 files and ZIP contents against CPython's packaging output and the evidence hash manifest. [PSUB1-C1 artifact validation](PSUB1-C1-RESULTS.md#artifact-verification)

The upstream compiler emitted the same missing Git metadata and `_zoneinfo` profile-data warnings observed in PSUB1. The reference build confirms the selected toolchain and installer behavior on the disposable Windows guest. [PSUB1-C1 compilation](PSUB1-C1-RESULTS.md#compilation-and-documentation)

## Installer validation

The installer guest verified the release ZIP and bundle SHA-256 after transfer using read-only optical media. Installer cases ran sequentially against that same unsigned bundle on a separate Windows overlay. [PSUB1-C2 installer validation](PSUB1-C2-RESULTS.md)

| Case | Result |
|---|---|
| Full offline install | Passed with the virtual network link disconnected and no default route on an active adapter. The local payloads installed the documentation, tests, debug executable and PDBs. Install and uninstall exited 0 in 178.7 s and 138.4 s. |
| Silent all-users install | Passed with the network link enabled. Install and uninstall exited 0 in 176.0 s and 109.8 s. The runtime and Python 3.12 registrations disappeared after removal. |
| In-place upgrade | The signed official 3.12.10 predecessor installed successfully. Burn recorded `MajorUpgrade` and replaced the runtime with 3.12.16 in the existing directory. The old registrations disappeared. The upgrade and its uninstall exited 0 in 196.5 s and 69.5 s and left no Python 3.12 runtime or registrations. |
| Interactive per-user install | A standard console user selected Install Now. The setup displayed success, and the process exited 0 after 150.4 s, including time on the setup screens. Burn logged a single successful apply. The per-user launcher ran `py -3.12` successfully. The bundle uninstaller and the separate launcher MSI removal both exited 0. |

The silent, offline and interactive runtime probes verified the 64-bit interpreter, OpenSSL 3.0.16, SQLite 3.49.1, Tcl 8.6 and pip 25.0.1. A venv reinstalled pip from the bundled wheel without package index access and passed `pip check`.

## Evidence and scope

The private release ZIP, Build Evidence, native logs, installer receipts, screenshots and VM overlays are on the external SSD under `/mnt/VMDISK/VMs/PSUB2-BC/`. The original VM definitions, recovery and provisioning snapshots, and recorded backing disk sizes and modification times matched the pre-run records. The external USB disk temporarily reset during installer validation. The installer guest recovered and the receipts record the resulting install and removal outcomes.

The validated bundle remains unsigned and private. Standard Python 3.13 x64 still requires step 4 qualification.
