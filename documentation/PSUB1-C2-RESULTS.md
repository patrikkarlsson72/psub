# PSUB1-C2 — Python 3.12.16 x64 installer validation

## Status

Interactive, silent and offline installation passed. Runtime and pip checks passed, the official Python 3.12.10 installation upgraded in place, and the tested runtimes and launcher were removed. The unsigned installer is awaiting technical review.

The test guest reported Windows 11 Enterprise Evaluation 26H2 build `26300.10251`, licensed evaluation status, Secure Boot enabled and TPM ready. The host verified guest-agent connectivity.

## Test environment and artifact identity

- `PSUBmachine-installer-test` is a separate libvirt domain with 4 vCPU, 8 GiB RAM, Secure Boot-capable UEFI, its own firmware variables and virtual TPM 2.0. Its new standalone 100 GiB sparse QCOW2 is in `/mnt/VMDISK/VMs/PSUBmachine-installer-test/`. SATA storage and an emulated Ethernet adapter allow Windows Setup to proceed with inbox drivers. The external USB SSD had about 441 GiB free before VM creation.
- Windows 11 Enterprise Evaluation x64 and VirtIO 0.1.285 were attached as read-only media. Both ISO hashes matched the exact values recorded in [PSUB1-B1](PSUB1-B1-RESULTS.md#verified-installation-media). The disposable VM booted to Windows Setup.
- With separate operator approval, `PSUBmachine-baseline` was briefly booted to export the release ZIP through a read-only guest-agent handle and then shut down cleanly. The persistent definitions and saved snapshot metadata for both reference and original PSUB domains matched their preflight digests.
- The exported ZIP matched the [PSUB1-C1](PSUB1-C1-RESULTS.md#artifact-verification) SHA-256 `4b8edfea3d18ef749e6988450bf2fddc72af0b8ef92ea7085debea1ea0e29579`. All 48 archive members matched the C1 verification inventory by name, size and SHA-256 on the host. The disposable guest independently rehashed the ZIP and every expanded file before first execution and confirmed the bundle SHA-256 `1f333910f4b9d69c9cb72857855070fd68f1c50337448e9a80409e39f657261f` and Authenticode status `NotSigned`. The external SSD holds the tested ZIP, manifest and read-only transfer ISO.
- The official Python 3.12.10 x64 installer is staged for the same-series upgrade comparison. The download matched the release page's MD5 and measured SHA-256 `67b5635e80ea51072b87941312d00ec8927c4db9ba18938f7ad2d27b328b95fb`. Windows validated its Authenticode signature and publisher, Python Software Foundation. [Python 3.12.10 release](https://www.python.org/downloads/release/python-31210/#files)

## Offline installation

The first install in the disposable guest used the complete verified release folder with the libvirt NIC link down and zero guest network adapters up. The machine-wide bundle ran with `/quiet /norestart InstallAllUsers=1 TargetDir=C:\PSUB-C2\offline-python Include_launcher=0 Include_debug=1 Include_symbols=1 Include_pip=1 Include_doc=1 Include_test=1 PrependPath=0` and a dedicated `/log` path. It exited `0` in 49 seconds. The Burn log recorded local file copies for optional debug and symbol MSIs, and the installed debug executable and PDB were present. The Windows 11 test did not require the external UCRT MSI.

The installed runtime reported Python `3.12.16` with 64-bit pointers. Imports of SSL, SQLite, Tcl/Tk, ctypes and venv passed. Pip `25.0.1` reinstalled its bundled wheel into a fresh venv with `--no-index --no-deps`, and `pip check` passed. The separate offline uninstall returned `0` in 76.3 seconds. The Python executable and registration were absent afterward. This case excluded the launcher.

## Silent installation

With the guest NIC link restored, a separate machine-wide install with `/quiet /norestart InstallAllUsers=1 TargetDir=C:\PSUB-C2\silent-python Include_launcher=0 Include_pip=1 PrependPath=0` and a dedicated `/log` path returned `0` in 45.1 seconds. Windows registered the Python 3.12.16 x64 bundle and eight components. The same runtime, venv and pip checks passed. Silent uninstallation with `/quiet /uninstall /norestart` returned `0` in 55.9 seconds. The Python executable and registrations were absent afterward.

## Interactive installation

The bundle ran in the logged-in Windows console with `/norestart InstallAllUsers=0 Include_launcher=1 InstallLauncherAllUsers=0 Include_pip=1 PrependPath=0`, a target under the test profile's local app data and a dedicated `/log` path. The console test selected **Install Now**, observed **Setup was successful** and selected **Close**. The process returned `0`. The user-scoped Python registration and executable reported `3.12.16`, and the Burn log confirmed successful installation of the per-user launcher package. Screenshots remain in private local evidence.

The per-user `py -3.12 --version` command resolved to Python `3.12.16`. Bundle uninstallation returned `0` and removed the executable and user-scoped bundle registration. The launcher executable remained, consistent with the separate launcher lifecycle documented by Python. The test identified its product code from the cached MSI referenced in the Burn log and ran `msiexec /x <ProductCode> /qn /norestart /l*v <log>` in the same user session. That command returned `0`, and the launcher executable was absent afterward. [Python uninstall behavior](https://docs.python.org/3.12/using/windows.html#modifying-an-install)

## Upgrade from official Python 3.12.10

The verified Python.org x64 predecessor ran offline with `/quiet /norestart InstallAllUsers=1 TargetDir=C:\PSUB-C2\upgrade-official Include_launcher=0 Include_pip=1 PrependPath=0` and a dedicated log. It returned `0` and the installed interpreter reported `3.12.10`. The PSUB bundle then ran with the same options and a different requested target, `C:\PSUB-C2\upgrade-psub`, to verify which directory it chose.

WiX Burn detected the official bundle as a related `MajorUpgrade`. Setup returned `0` in 134.7 seconds and reused `C:\PSUB-C2\upgrade-official`. The interpreter at that path reported `3.12.16`, and the x64 machine-wide Python registration pointed there. The 3.12.10 entries were gone and there was no Python executable at the separately requested path. Uninstalling the upgraded bundle returned `0` in 60.6 seconds. Neither interpreter nor either bundle registration remained, and the previous 3.12.10 installation did not reappear.

## Evidence and final state

The tests captured the native process exit codes. The private host archive `/mnt/VMDISK/VMs/PSUBmachine-installer-test/evidence/PSUB-C2-logs-20261219-212332.zip` contains 176 Burn and MSI logs, test receipts and supporting files. Its SHA-256 `7bfe3fd4d4a5fb37afad5ac45a88d064867450b8250f0d804b65564ad78e51ba` matched the guest archive, and all entries passed a ZIP integrity check. Console screenshots are in the same private evidence directory.

The disposable guest's network link was restored after the offline cases. The final guest check found one active adapter, zero Python 3.12 install-path registrations in the tested scopes, no per-user launcher executable, and a running guest agent. The original and reference domains' persistent definitions and snapshot metadata still matched preflight. The reference guest remained shut down after the approved artifact export.

## Scope and limitations

The tests cover the unsigned C1 bundle on one Windows 11 x64 evaluation guest. The silent and upgrade cases exercised the machine-wide install with the launcher disabled. The interactive case exercised the per-user console and launcher. Remaining validation covers other Windows versions or architectures, enterprise application-control policies, package and application retention during upgrade, repair and rollback, PyPI access, and standalone MSI behavior. Signing and publication were outside scope. [Python 3.12 Windows setup options](https://docs.python.org/3.12/using/windows.html#installing-without-ui)
