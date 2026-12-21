# PSUB2-D — Standard CPython 3.13.18 x64

Step 4 qualifies the exact standard CPython 3.13.18 x64 target with Python.org CPython 3.14.10 x64 as bootstrap. The approved PSUB2-B/C 3.12.16 result supplies the reference comparison. [Implementation plan](PSUB2-IMPLEMENTATION-PLAN.md) · [3.12.16 Windows qualification](PSUB2-BC-WINDOWS-QUALIFICATION.md)

## Source and build environment

The official 3.13.18 XZ archive matched SHA-256 `abb0102e6d4ae027509bcb82327d9dd85515b44a3ba8ad538cfc5e9847029f68`. GnuPG verified the detached OpenPGP signature against release manager fingerprint `7169605F62C751356D054A26A821E680E5FA6305`. The unattended CLI verified its own private copy before extraction. [Python 3.13.18 release files](https://www.python.org/downloads/release/python-31318/#files) · [Python.org signing keys](https://www.python.org/downloads/metadata/pgp/)

The build used a disposable Windows VM overlay backed by the external SSD and based on the provisioned Windows checkpoint. The CLI ran under Windows PowerShell 5.1 with `-NoProfile`, `-NonInteractive`, process-scoped `RemoteSigned`, and `-Unattended`. It used the verified archive, explicit published digest, explicit 3.14.10 executable, SDK `10.0.26100.0`, a short release root and build ID `PSUB2-D-31318`.

The qualification copies used isolated candidates of the shared policy to admit this exact pair. Both started from development commit `d1d3308`. The development branch retained the previous policy during qualification. Build Evidence identifies the first candidate as `e9919f3008e5ee7bbc0f608c14d07c81a7dca50f` and the corrected candidate as `95c3ffda802763c8d9bf1cac2811edb11ee0e2a1`.

The recorded toolchain was Windows 11 Enterprise Evaluation x64 26H2 build `26300.10251`, Windows PowerShell `5.1.26100.10248`, Visual Studio 2022 Build Tools `17.14.47`, MSVC `14.44.35207`, Git for Windows `2.56.1.windows.2`, and WiX `3.14.1.8722`.

The CLI completed dependency acquisition, including OpenSSL 3.5.9, SQLite 3.50.4, Tcl/Tk 8.6.15 and the upstream Windows installer tools. The first PGO training pass succeeded with 9,710 tests run and 297 skipped. The optimized interpreter reported 3.13.18, 64-bit pointers, an enabled GIL and a false `Py_GIL_DISABLED` build flag. Sphinx 8.2.3 built the HTML documentation in the run's venv and produced a 16,436-byte `index.html`.

The MSI packaging batch completed its own PGO training pass with the same test counts. The PowerShell child exited with code 0 and the terminal receipt recorded `success` at `complete`. The machine-wide 3.14.10 bootstrap package inventories matched byte for byte before and after the build. The documentation venv used pip 26.2.2.

| Measurement | 3.13.18 x64 with corrected VC runtime | First 3.13.18 x64 candidate | Approved 3.12.16 x64 |
|---|---:|---:|---:|
| CLI wall time | 51 min 17 sec | 49 min 36 sec | 53 min 45 sec |
| Peak sampled reduction in guest free space | 2.71 GiB | 2.29 GiB | 2.98 GiB |
| Collected files | 48 | 48 | 48 |
| Release ZIP bytes | 112,381,751 | 112,327,155 | 104,398,882 |

The 3.13.18 release contains the standard x64 bundle, embeddable ZIP, NuGet package, 22 component MSIs and 23 WiX symbol databases. The bundle and component MSIs reported version `3.13.18150.0`, and the MSIs reported template `x64;1033`. PSUB used WiX Dark to extract the Burn manifest, then verified the 12 external payloads. An independent check compared all 48 files and each ZIP member with the packaging output and Build Evidence. The package inventory matched the approved 3.12.16 layout with the 3.13.18 version in the relevant filenames.

| Corrected artifact | SHA-256 |
|---|---|
| Release ZIP | `d701bbe3e3e712895cce3a376a8cc6392f538175cf4df33d217290635e43ba71` |
| Unsigned x64 bundle | `2913e7d18b3e4d1f3d64f248e7765fc912e818cf0b33428d5a8d714f7ca8b752` |

## Windows regression and GUI checks

- The Windows PowerShell 5.1 parser, version-policy fixtures, four source and evidence integration checks, nine execution checks and 12 Python validator tests passed on the candidate. The fixtures covered the new exact pair, rejection of other 3.13 patches, prereleases and alternate bootstrap candidates, and existing manual and unattended decisions.
- The live Windows GUI accepted and discovered the 3.14.10 bootstrap for the verified 3.13.18 archive. It accepted the manual 3.13.18 fixture, rejected 3.13.19 and the wrong source digest, and still reported the previous 3.12.16 reference archive as ready.
- Starting a verified synthetic 3.13.18 archive through the live GUI reached the intended native stage failure and retained the child log without promoting artifacts. Headless Chromium connected to the Windows PowerShell server over a temporary local bridge. It verified archive upload, the disabled build button for a missing or mismatched digest, and the displayed process exit 1 and native stage exit 37.

## First installer trial and the Visual C++ runtime

The installer guest verified the release ZIP and unsigned bundle SHA-256 after transfer on read-only virtual optical media. It ran the installer cases sequentially on an independent disposable Windows overlay. The upgrade predecessor was Python.org's signed 3.13.17 x64 installer. Its published SHA-256 and Windows Authenticode signature matched. [Python 3.13.17 release files](https://www.python.org/downloads/release/python-31317/#files)

| Case | Result |
|---|---|
| Full offline install | Passed with the virtual network link disconnected and no default route on an active adapter. The local bundle payloads installed the documentation, tests, debug executable and PDBs. Install and uninstall exited 0 in 66.1 s and 45.1 s. The runtime and Python registrations were removed. |
| Silent all-users install | Passed with networking enabled. Install and uninstall exited 0 in 54.4 s and 50.9 s. The runtime and Python registrations were removed. |

The installed offline interpreter reported 3.13.18 x64 with the GIL enabled, OpenSSL 3.5.9, SQLite 3.50.4 and Tcl 8.6. A venv reinstalled pip 26.2.2 from the bundled wheel without package index access and passed `pip check`.

The first candidate's in-place upgrade returned 0, but its interpreter failed to start with Windows status `0xc0000135`. The MSI log shows that Windows skipped the candidate's older app-local `vcruntime140.dll` and `vcruntime140_1.dll` because both files in the official 3.13.17 installation were version `14.51.36247.0`. The subsequent removal of the preceding MSI removed those files from the target directory. The clean-install tests did not expose this upgrade failure.

The CLI now checks that the 3.13.18 x64 build uses both Visual C++ runtime DLLs at version `14.51.36247.0` or later. It checks the redistributable folder before compilation and verifies the versions in `exe.msi` before accepting the packaged output. The original candidate's actual MSI failed the new check as expected. A separate CLI fixture with the old toolchain's default runtime exited 1 at `visual-studio` and created no release.

The corrected build `PSUB2-D-31318-retry` used version `14.52.37029.0` Microsoft-signed x64 app-local files from the Visual Studio stable catalog and supplied their root through upstream `VCRedistDir`. The catalog identifies the package as `Microsoft.VC.14.52.CRT.Redist.X64.base`, with SHA-256 `40d09d7e3ee369b84c7fb47cb76e773c54f2614e24d72fbcbf38a3821f67f86b`. The optimized output copied both verified DLLs byte for byte, and a separate read of the final `exe.msi` confirmed both file versions. [Visual Studio stable catalog](https://aka.ms/vs/stable/channel) · [Visual C++ redistributable files](https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files)

## Corrected installer

The corrected bundle ran on a fresh installer overlay without system-wide copies of either VC runtime DLL. The guest verified the ZIP and bundle SHA-256 after transfer.

| Case | Result |
|---|---|
| Offline all-users installation and uninstall | Passed with the network disconnected and local payloads, including debug executables and symbols. Install and uninstall exited 0 in 49.5 s and 36.2 s. The interpreter, offline pip wheel reinstall and `pip check` passed. The Python registrations and runtime were removed. |
| Silent all-users installation and uninstall | Passed with networking enabled. Install and uninstall exited 0 in 156.5 s and 77.9 s. The interpreter and pip checks passed, and the Python registrations and runtime were removed. |
| In-place upgrade from Python.org 3.13.17 x64 | Burn recorded `MajorUpgrade` and installed 3.13.18 in the existing location. The interpreter, offline pip wheel reinstall and `pip check` passed. Both installed VC runtime files matched the Microsoft-signed build inputs byte for byte. Upgrade and uninstall exited 0 in 151.4 s and 65.6 s. Removal left no target runtime or Python 3.13 registrations. |
| Interactive per-user installation and uninstall | The installer reported success under a standard Windows user and exited 0. The installed x64 interpreter, GIL, pip and venv checks passed. The launcher resolved 3.13.18 before uninstall. The bundle uninstalled with exit code 0 and removed the runtime and registration. The separately registered launcher was removed through its verified MSI ProductCode. |

## Policy and retained evidence

The shared policy was enabled after the corrected build and installer lifecycle passed. The new entry allows standard CPython 3.13.18 x64 with final native Windows CPython 3.14.10 x64 in unattended archive and manual source-directory builds. Other 3.13 releases, free-threaded builds and additional architectures require separate qualification.

The approved 3.12.16 build supplied the reference and was not repeated. The build and installer overlays, unsigned artifacts and raw evidence are retained on the external SSD. The qualification guests were shut down after collecting the evidence. The reference VMs, snapshot definitions and backing disk metadata were verified against the recorded baseline. Transient SSD disconnects recovered during qualification. The corrected archive, installer and installed runtime files passed their checksum checks after transfer.
