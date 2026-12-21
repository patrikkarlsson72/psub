# PSUB3-C hosted sentinel

**PSUB3-C is approved.** Hosted run 50810109686, encrypted evidence retrieval, and the focused Windows upgrade qualification passed. Use [the PSUB3 plan](PSUB3-IMPLEMENTATION-PLAN.md) and [PSUB2-E approval](PSUB2-E-FINAL-REVIEW.md) as the baseline.

## Scope and approvals

The PSUB3 qualification workflow offered `windows-sentinel` on protected `main` and defaulted to `synthetic`. For the PSUB4 build workflow, see the [operator guide](../RELEASE-OPERATOR-GUIDE.md#build-a-qualified-cpython-version). The sentinel also requires `PSUB3_ENABLE_WINDOWS_SENTINEL=true`, which is independent of the PSUB3-B preflight switch. Dispatch and the build environment review are separate. The approval comment binds the run, commit, CPython 3.13.18 source and digest, CPython 3.14.10 x64 bootstrap, recipient key, SDK, CRT inputs, and disk limits. Use the existing independent reviewer mode by default. Solo review requires the existing explicit authorization.

The candidate is for qualification. The existing synthetic promotion job accepts only the synthetic profile. The profile does not sign installers or create a release. [Approval workflow](../.github/workflows/psub3-preflight.yml) · [PSUB3-B review rules](PSUB3-B-PREFLIGHT.md#review-the-repository-settings)

## Build and evidence

1. Reuse PSUB3-B's hosted provisioner and use its recorded executable. The exact final CPython 3.14.10 x64 identity and executable hash are checked before use. This single job provisions once, relying on the approved PSUB3-B idempotency run.
2. Check the distinct OS and build volumes against the approved preflight-derived floors of 10/12 GiB before provisioning and 5/10 GiB before compilation. Keep build temp, workspace, and staging on the build volume. Require reserves of 2/4 GiB on the OS/build volumes. Record two-second disk and available-memory samples during the build as minima, check disk after packaging and encryption, and report a post-upload disk check. Use the actual runner allocation for the qualification record. [Threshold basis](PSUB3-B-PREFLIGHT.md#psub3-c-disk-thresholds)
3. Verify the official source archive SHA-256 and detached OpenPGP signature against the release-manager fingerprint used in PSUB2-D. Verify the Microsoft VSIX and its two DLLs against their approved SHA-256 pins, publisher signature, and file version `14.52.37029.0`. Set `VCRedistDir` for the unattended Windows PowerShell 5.1 build only. [Release runbook](release_runbook.md) · [PSUB2-D results](PSUB2-D-RESULTS.md)
4. Require the matching successful terminal receipt and Build Evidence for the approved source and commit. Check the 48-file inventory, 12 external payloads, release ZIP digest, and exact CRT versions in `exe.msi`. Encrypt the ZIP, Build Evidence, and logs with the approved public recipient key. A reserve breach after packaging or encryption fails the job and replaces the candidate bundle with encrypted diagnostics. The private key remains with the operator.

The source-signature verification needs access to python.org and the release-manager key endpoint on keys.openpgp.org. The pinned CRT comes from Microsoft's catalog download endpoint. The runner also needs the existing approved provisioning and build dependency sources. [Sentinel pins](https://github.com/patrikkarlsson72/psub/blob/79861c32aad62358869c5c9abf93a5de35c127d3/.github/psub/sentinel.json)

## Approved hosted result

[Run 50810109686](https://github.com/patrikkarlsson72/psub/actions/runs/50810109686) passed on attempt 1 after manual solo build approval on protected `main` at commit `79861c32aad62358869c5c9abf93a5de35c127d3`. The `windows-2022` runner used image `20261213.394.1`, MSVC `14.44.35207`, SDK `10.0.26100.0` and the approved NuGet CPython 3.14.10 x64 bootstrap. Provisioning passed with eight package hashes matched to the manifest. The source signature, source SHA-256, pinned CRT inputs and both packaged CRT file versions passed. The CPython 3.13.18 x64 terminal receipt reported `success`, stage `complete`, exit code `0` and 1,915 seconds.

The [Actions evidence artifact](https://github.com/patrikkarlsson72/psub/actions/runs/50810109686/artifacts/17442694736) contained only `windows-sentinel.zip.gpg`. The downloaded archive matched GitHub's SHA-256, decrypted with the operator's local key, and contained the same request as the manual approval. The candidate ZIP and all 48 member SHA-256 values matched Build Evidence, including the 12 external payloads. Retain the local evidence copy because the Actions artifact has a 30-day retention period. Keep the key, decrypted evidence and raw logs private.

| Item | SHA-256 |
|---|---|
| Downloaded Actions archive | `4d86414cd586c1b6371c9076a39aedd4eae28aa0fe1c85b1b98c84c458be711d` |
| Candidate ZIP under `candidate/` | `a31c46d0ed727d2b4f89cd7abeae8b77d6789c0155a988b55281a60cf68f10f5` |
| Unsigned `python-3.13.18-amd64.exe` inside the candidate ZIP | `ed7b4ccaeb423ace6d41f4b319848e7985b386f58dfe1e20e11828dbb404ddc9` |

| Free space (GiB) | OS `C:\` | Build `D:\` | Applicable minimum (OS/build) |
|---|---:|---:|---:|
| Before provisioning | 79.73 | 147.00 | 10 / 12 |
| Lowest sampled during provisioning | 75.71 | 146.85 | 2 / 4 |
| Before compilation | 75.77 | 146.83 | 5 / 10 |
| Lowest sampled during build | 75.73 | 144.19 | 2 / 4 |

The 2/4 GiB reserves also held after packaging, encryption and upload. The encrypted disk report gives the sampled figures above. The later reserve checks are confirmed by the workflow outcome. The sentinel switch was reset to `false` after completion. The release jobs were skipped.

## Approved focused upgrade result

The existing run 50810109686 candidate was tested in the offline Windows x64 guest `PSUB3-C-upgrade`, using a fresh disposable QCOW2 overlay backed by `PSUBmachine-installer-test`. The guest verified the candidate ZIP and bundle SHA-256 from read-only virtual optical media. The Python.org 3.13.17 x64 predecessor passed SHA-256 and Python Software Foundation Authenticode verification. The guest was shut down after qualification. The base domain definition and backing disk metadata matched their preflight records.

The artifact paths, 12 external payload names, and eight installed MSI package names and versions matched PSUB2-D. The eight MSI cache GUIDs differed. The hosted build and PSUB2-D used MSVC `14.44.35207`. The hosted build used the approved NuGet bootstrap. The earlier installer matrix remains covered by PSUB0–PSUB2. [PSUB2-D results](PSUB2-D-RESULTS.md#corrected-installer)

| Check | Result |
|---|---|
| Install signed 3.13.17 x64 | Exit `0` in 56.0 s. The interpreter reported 3.13.17 AMD64 with 64-bit pointers. |
| Upgrade with the hosted candidate | Exit `0` in 216.5 s. Burn recorded `MajorUpgrade`. The 3.13.18 AMD64 interpreter started in the predecessor directory, which the machine-wide Python registration still referenced. The predecessor bundle registration was removed. |
| Uninstall 3.13.18 | Exit `0` in 83.5 s. The interpreter, both app-local CRT DLLs, and the test's Python 3.13 registrations were removed. |

Both DLLs were hashed in the installed runtime directory before uninstall. Windows reported file version `14.52.37029.0` for both files, and both SHA-256 values matched the approved pins. [Sentinel CRT pins](https://github.com/patrikkarlsson72/psub/blob/79861c32aad62358869c5c9abf93a5de35c127d3/.github/psub/sentinel.json)

| Installed DLL | Observed SHA-256 |
|---|---|
| `vcruntime140.dll` | `eb1ee979bf02324712346e5bdbfc59c785388bc50d18cc2688aae4b0734915a0` |
| `vcruntime140_1.dll` | `a14b4a42a2c6df04d6d53a8340816023d953406f7f3d94996c7cab30c414ff63` |

The qualification receipt and Burn/MSI logs remain in the private evidence archive on the external SSD. The archive SHA-256 is `6b2d5f4af0eeec824d7a4d4fad118cfb3d8b2d48adf7f4328652db9ded8f23e0`. The check reused the existing candidate.

### Upgrade procedure

Use the existing run 50810109686 candidate on one disposable supported Windows x64 client. Use the signed Python.org 3.13.17 x64 installer as the predecessor. Compare the candidate package identities, payload inventory and toolchain with the retained PSUB2-D evidence before installation. Record differences and resolve any material change before accepting the sentinel. Reuse PSUB0–PSUB2 evidence for the existing installer matrix. [PSUB2-D upgrade baseline](PSUB2-D-RESULTS.md#corrected-installer) · [Python 3.13.17 release files](https://www.python.org/downloads/release/python-31317/#files)

1. Start a disposable Windows guest from a fresh overlay backed by the installer-test disk. Transfer the verified candidate ZIP and the predecessor installer. On the guest, check the candidate ZIP and bundle SHA-256 against the table above. Extract the full ZIP and keep the bundle beside its companion payloads. Verify the predecessor against the Python.org SHA-256 and confirm that `Get-AuthenticodeSignature` reports a valid Python Software Foundation signature.
2. Install the predecessor all-users from an elevated session using `/quiet /norestart InstallAllUsers=1 Include_launcher=0 PrependPath=0` and a dedicated `/log` path. Require exit code 0. Record the install directory and confirm that the executable at that path reports 3.13.17 x64. Keep the predecessor installed.
3. Run the existing 3.13.18 bundle from the extracted candidate folder with the same scope and a separate log. Require exit code 0 and a related-bundle `MajorUpgrade` in the Burn log. Confirm that the x64 machine-wide Python registration still points to the original install directory. Include the executing account's per-user uninstall registry when checking that only the upgraded Burn bundle remains registered.
4. Start `python.exe` by absolute path in that directory and require exit code 0, version 3.13.18 and x64. Hash both app-local CRT DLLs from that same directory using the check below. Record the installed hashes and require both to match the approved candidate's pins.
5. Uninstall using the candidate bundle with `/quiet /uninstall /norestart` and a separate log. Require exit code 0 and verify that the interpreter, both app-local DLLs and the test's Python 3.13 registrations are gone. Record installer exit codes, Burn upgrade detection, runtime version and architecture, installed CRT hashes and uninstall results. Keep the logs with the private qualification evidence. A failed or missing check leaves installer qualification open.

Set `$installDir` to the recorded predecessor directory before running this verification in Windows PowerShell. These are the exact [sentinel CRT pins](https://github.com/patrikkarlsson72/psub/blob/79861c32aad62358869c5c9abf93a5de35c127d3/.github/psub/sentinel.json).

```powershell
$expected = [ordered]@{
    'vcruntime140.dll'   = 'eb1ee979bf02324712346e5bdbfc59c785388bc50d18cc2688aae4b0734915a0'
    'vcruntime140_1.dll' = 'a14b4a42a2c6df04d6d53a8340816023d953406f7f3d94996c7cab30c414ff63'
}
foreach ($name in $expected.Keys) {
    $path = Join-Path $installDir $name
    $actual = (Get-FileHash -LiteralPath $path -Algorithm SHA256 -ErrorAction Stop).Hash
    if ($actual -ne $expected[$name]) {
        throw "Installed CRT SHA-256 mismatch for $name"
    }
    Write-Output "$name $actual"
}
```

## Separate CPython 3.14.11 bootstrap security follow-up

Status: pending separate review. Check official release notes and security advisories, assess changes relevant to the PSUB bootstrap and documentation toolchain, and review distribution provenance and pins. If a change is approved, agree targeted compatibility and qualification evidence before changing the version policy or manifest. The sentinel uses the approved CPython 3.14.10 x64 bootstrap.
