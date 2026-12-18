# PSUB1-B1 — Clean Windows reference VM

**Status:** Windows installation, guest verification, and the media-free disk checkpoint are complete. Windows booted successfully with both ISO drives empty. Clean Windows acceptance is pending.

## Host and storage evidence

Before creating candidate files, `findmnt`, `lsblk` and `df` confirmed that `/mnt/VMDISK` was backed by ext4 on the external USB-attached Samsung SSD 870 EVO 1 TB, with approximately 507 GiB available. Approximately 500 GiB remained after staging the media and firmware. The mount also has a systemd automount entry, so the storage check used the underlying ext4 mount and block device.

| Purpose | Actual or planned location |
|---|---|
| Candidate disk | `/mnt/VMDISK/VMs/PSUBmachine-baseline/PSUBmachine-baseline.qcow2` |
| Windows installation ISO | `/mnt/VMDISK/VMs/PSUBmachine-baseline/media/Windows11-EnterpriseEval-26H2-x64-en-us.iso` |
| VirtIO ISO | `/mnt/VMDISK/ISO/virtio-win.iso` |
| Secure Boot template and staging | `/mnt/VMDISK/VMs/PSUBmachine-baseline/OVMF_VARS.secboot.template.fd` and `firmware-staging/` in the same candidate directory |
| Clean checkpoint overlay | `/mnt/VMDISK/VMs/PSUBmachine-baseline/PSUB-Windows-Clean.qcow2` |
| Checkpoint metadata export | `/mnt/VMDISK/VMs/PSUBmachine-baseline/checkpoint-metadata/` |
| Candidate config and mutable firmware/TPM state | Managed by libvirt. Candidate UEFI variables are at `/var/lib/libvirt/qemu/nvram/PSUBmachine-baseline_VARS.fd`. |

The original `PSUBmachine` persistent definition and `LatestSnapshot1` metadata matched their preflight digests after candidate creation. The original disk and snapshot chain were excluded from the candidate definition and all write operations.

## Verified installation media

- **Windows 11 Enterprise 26H2 Evaluation x64 en-US.** SHA-256 `bc3f24086ebadc94489066b5ad78089e2cf5c3491e90e790bb81a2b199c10e38` on the exact attached copy matches Microsoft's published digest. The candidate copy was staged from the readable verified download because the pre-existing copy on the SSD could not be hashed with the audit account. [Microsoft ISO verification](https://support.microsoft.com/en-us/servicing/os/windows/docs/2026/09/verify-the-authenticity-of-a-windows-11-enterprise-evaluation-iso-file)
- **VirtIO 0.1.285.** SHA-256 `e14cf2b94492c3e925f0070ba7fdfedeb2048c91eea9c5a5afb30232a3976331`. All 789,645,312 bytes of the exact attached file were compared with the official versioned Fedora-hosted archive over HTTPS. Both optical drives were read-only during setup. [VirtIO ISO archive](https://fedorapeople.org/groups/virt/virtio-win/direct-downloads/archive-virtio/virtio-win-0.1.285-1/virtio-win-0.1.285.iso)

## Candidate configuration

- `PSUBmachine-baseline` is a separate persistent KVM domain on `qemu:///system` with Q35 x64, 4 vCPU, 16 GiB RAM, VirtIO block and network, a dedicated guest-agent channel, and emulated TPM 2.0. The virtual disk reported 160 GiB and had no backing file before start. It occupied about 196 KiB when created.
- The host's OVMF package provides Secure Boot-capable code and a blank variable-store template. A candidate-only template was prepared with a generated platform certificate, Microsoft Windows 2011 and 2023 trust certificates and exchange keys, and Microsoft's x64 revocation database. The template reported Secure Boot enabled and standard mode. [libvirt Secure Boot](https://libvirt.org/kbase/secureboot.html) · [Microsoft revocation data](https://github.com/microsoft/secureboot_objects/tree/main/PostSignedObjects/DBX/amd64)

## Guest verification

The operator completed Windows Setup and OOBE. The following evidence was collected on the candidate through Windows PowerShell and the libvirt guest-agent channel.

| Check | Evidence |
|---|---|
| Windows and licensing | Enterprise Evaluation 26H2, build 26300.10251. Windows reported licensed status for the evaluation. `slmgr.vbs /xpr` reported expiry on 18 March 2027. |
| UEFI and TPM | `Confirm-SecureBootUEFI` returned `True`. The emulated TPM reported specification 2.0 and was present, enabled, activated and ready. |
| Storage and network | The system disk is attached as VirtIO block in libvirt and uses the `viostor` boot driver. Windows reported a healthy NTFS system volume and IPv4 Internet connectivity. The configured Windows Update service returned a successful scan. |
| VirtIO drivers | Storage, Ethernet and serial drivers reported version `100.101.104.28500` and signed status. Windows lists Microsoft Windows Hardware Compatibility Publisher as signer. The serial driver was installed using Windows PnPUtil from the verified VirtIO ISO. |
| QEMU Guest Agent | The x64 MSI from the verified VirtIO ISO installed through Windows Installer with standard UAC elevation. Windows reported the MSI as unsigned. Its provenance was established by the full ISO comparison with the upstream release. Windows reported the service running with automatic startup, and libvirt `guest-ping` succeeded. The guest agent reported version `110.0.2`. |
| Updates | Build 26300.10251 already included KB5143579. Windows Update installed KB890830, KB5007651, KB4052623 and KB5137299 successfully. After the required restart, the configured service reported zero applicable non-optional software updates, and Windows Update and Component-Based Servicing reported no pending reboot. |

## Clean checkpoint and media-free boot

1. Shut down the candidate through the guest agent and confirmed libvirt reported `shut off (shutdown)`.
2. Ejected both installation ISOs from the persistent definition, confirmed both drives were empty, and created `PSUB-Windows-Clean` as a cold, disk-only external snapshot. Saved snapshot XML confirms both optical sources are empty and no RAM was captured.
3. Verified the persistent domain references `PSUB-Windows-Clean.qcow2`. The running domain reports that overlay backed by `PSUBmachine-baseline.qcow2`, with no additional backing layer. Both are on the external SSD. Direct `qemu-img` inspection of the overlay was blocked by file permissions, so the chain evidence comes from the live domain and snapshot metadata.
4. Booted from the overlay with empty optical drives. Windows reported zero optical drives with media, Secure Boot enabled, TPM ready, IPv4 Internet connectivity, and no pending Windows Update restart. The guest agent responded. The candidate is running. The system volume had about 125 GiB free before checkpointing and the host SSD had about 473 GiB free after the boot.
5. Rechecked the original `PSUBmachine` definition and `LatestSnapshot1` metadata against their preflight digests. Both matched.

The external checkpoint captures the Windows disk state. The saved domain and snapshot XML are retained privately on the external SSD. The mutable UEFI and vTPM state stays in libvirt's managed locations. This account could not export those protected files. Independent restore and firmware/TPM recovery remain untested. Windows reported device encryption at about 98%, with protection off and no key protectors configured. No encryption settings were changed.

The [baseline plan](PSUB1-BASELINE-PLAN.md) contains the installation and recovery procedure. Visual Studio and the PSUB toolchain are outside this phase.
