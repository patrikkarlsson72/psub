# PSUB1-C2 — Python 3.12.16 x64 installer validation

## Status

The operator approved C1 static artifact validation and creation of a separate disposable Windows test VM. VM creation and host-side artifact verification are complete. Windows Setup, OOBE and guest-agent installation are pending operator confirmation. Installer execution and exit codes are pending.

## Test environment and artifact identity

- `PSUBmachine-installer-test` is a separate libvirt domain with 4 vCPU, 8 GiB RAM, Secure Boot-capable UEFI, its own firmware variables and virtual TPM 2.0. Its new standalone 100 GiB sparse QCOW2 is in `/mnt/VMDISK/VMs/PSUBmachine-installer-test/`. SATA storage and an emulated Ethernet adapter allow Windows Setup to proceed with inbox drivers. The external USB SSD had about 441 GiB free before VM creation.
- Windows 11 Enterprise Evaluation x64 and VirtIO 0.1.285 were attached as read-only media. Both ISO hashes matched the exact values recorded in [PSUB1-B1](PSUB1-B1-RESULTS.md#verified-installation-media). The disposable VM booted to Windows Setup.
- With separate operator approval, `PSUBmachine-baseline` was briefly booted to export the release ZIP through a read-only guest-agent handle and then shut down cleanly. The persistent definitions and saved snapshot metadata for both reference and original PSUB domains matched their preflight digests.
- The exported ZIP matched the [PSUB1-C1](PSUB1-C1-RESULTS.md#artifact-verification) SHA-256 `4b8edfea3d18ef749e6988450bf2fddc72af0b8ef92ea7085debea1ea0e29579`. All 48 archive members matched the C1 verification inventory by name, size and SHA-256. The bundle SHA-256 is `1f333910f4b9d69c9cb72857855070fd68f1c50337448e9a80409e39f657261f`. The external SSD holds the tested ZIP, manifest and read-only transfer ISO. Rehash the expanded files inside the disposable guest before executing the installer.
- The official Python 3.12.10 x64 installer is staged for the same-series upgrade comparison. The download matched the release page's MD5 and measured SHA-256 `67b5635e80ea51072b87941312d00ec8927c4db9ba18938f7ad2d27b328b95fb`. Windows Authenticode validation is required before execution. [Python 3.12.10 release](https://www.python.org/downloads/release/python-31210/#files)

## Pending tests

| Case | Evidence to collect |
|---|---|
| Interactive installation | Setup UI outcome, bundle log and exit code, installation scope and registration. |
| Silent installation | Use Python's `/quiet` and `/log` options, record the exact arguments, native exit code and resulting installation. |
| Offline installation | Disconnect only the disposable VM network link. Use a fresh installation state and the complete verified release folder. Exercise an optional external payload and verify whether it can be resolved locally. |
| Runtime and pip | Check Python `3.12.16`, 64-bit pointers, extension imports, `python -m pip --version`, and an offline pip operation in a fresh venv. |
| Upgrade behavior | Verify the official predecessor signature, install it in the disposable guest, and observe whether the PSUB bundle detects or replaces it. Record any installer identity or scope limits. |
| Uninstallation | Record the bundle's uninstall exit code, verify Python registration and runtime removal, and check the launcher's separate registration. |

Installer tests use the published [Python 3.12 Windows setup options](https://docs.python.org/3.12/using/windows.html#installing-without-ui). Signing and publication are outside the validation scope.
