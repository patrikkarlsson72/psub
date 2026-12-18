# PSUB1-B1 — Clean Windows reference VM

**Status:** Candidate created and booted from verified Windows media. The console reached Windows Setup's **Select language settings** screen. Interactive installation and OOBE are pending. Guest verification and the clean checkpoint follow after setup.

## Host and storage evidence

Before creating candidate files, `findmnt`, `lsblk` and `df` confirmed that `/mnt/VMDISK` was backed by ext4 on the external USB-attached Samsung SSD 870 EVO 1 TB, with approximately 507 GiB available. Approximately 500 GiB remained after staging the media and firmware. The mount also has a systemd automount entry, so the storage check used the underlying ext4 mount and block device.

| Purpose | Actual or planned location |
|---|---|
| Candidate disk | `/mnt/VMDISK/VMs/PSUBmachine-baseline/PSUBmachine-baseline.qcow2` |
| Windows installation ISO | `/mnt/VMDISK/VMs/PSUBmachine-baseline/media/Windows11-EnterpriseEval-26H2-x64-en-us.iso` |
| VirtIO ISO | `/mnt/VMDISK/ISO/virtio-win.iso` |
| Secure Boot template and staging | `/mnt/VMDISK/VMs/PSUBmachine-baseline/OVMF_VARS.secboot.template.fd` and `firmware-staging/` in the same candidate directory |
| Clean checkpoint overlay | Planned at `/mnt/VMDISK/VMs/PSUBmachine-baseline/PSUB-Windows-Clean.qcow2` |
| Candidate config and mutable firmware/TPM state | Managed by libvirt. Candidate UEFI variables are at `/var/lib/libvirt/qemu/nvram/PSUBmachine-baseline_VARS.fd`. |

The original `PSUBmachine` persistent definition and `LatestSnapshot1` metadata matched their preflight digests after candidate creation. The original disk and snapshot chain were excluded from the candidate definition and all write operations.

## Verified installation media

- **Windows 11 Enterprise 26H2 Evaluation x64 en-US.** SHA-256 `bc3f24086ebadc94489066b5ad78089e2cf5c3491e90e790bb81a2b199c10e38` on the exact attached copy matches Microsoft's published digest. The candidate copy was staged from the readable verified download because the pre-existing copy on the SSD could not be hashed with the audit account. [Microsoft ISO verification](https://support.microsoft.com/en-us/servicing/os/windows/docs/2026/09/verify-the-authenticity-of-a-windows-11-enterprise-evaluation-iso-file)
- **VirtIO 0.1.285.** SHA-256 `e14cf2b94492c3e925f0070ba7fdfedeb2048c91eea9c5a5afb30232a3976331`. All 789,645,312 bytes of the exact attached file were compared with the official versioned Fedora-hosted archive over HTTPS. Both optical drives are read-only. Signature and installed driver checks inside Windows are pending. [VirtIO ISO archive](https://fedorapeople.org/groups/virt/virtio-win/direct-downloads/archive-virtio/virtio-win-0.1.285-1/virtio-win-0.1.285.iso)

## Candidate configuration and remaining checks

- `PSUBmachine-baseline` is a separate persistent KVM domain on `qemu:///system` with Q35 x64, 4 vCPU, 16 GiB RAM, VirtIO block and network, a dedicated guest-agent channel, and emulated TPM 2.0. The virtual disk reported 160 GiB and had no backing file before start. It occupied about 196 KiB when created.
- The host's OVMF package provides Secure Boot-capable code and a blank variable-store template. A candidate-only template was prepared with a generated platform certificate, Microsoft Windows 2011 and 2023 trust certificates and exchange keys, and Microsoft's x64 revocation database. The template reported Secure Boot enabled and standard mode. The guest confirmation and TPM readiness check remain pending. [libvirt Secure Boot](https://libvirt.org/kbase/secureboot.html) · [Microsoft revocation data](https://github.com/microsoft/secureboot_objects/tree/main/PostSignedObjects/DBX/amd64)
- After Windows Setup and OOBE, complete signed VirtIO and QEMU Guest Agent installation, verify licensing and updates, then check disk, network, Secure Boot, TPM, and host-to-agent communication. Cleanly shut down, disconnect both ISOs, take `PSUB-Windows-Clean` on the external SSD and verify the saved media-free configuration, backing chain, and Windows boot. No checkpoint exists yet.

The [baseline plan](PSUB1-BASELINE-PLAN.md) contains the installation and recovery procedure. Visual Studio and the PSUB toolchain are outside this phase.
