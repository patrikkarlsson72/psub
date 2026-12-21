# PSUB3-C hosted sentinel

The implementation is ready for local review. A separately authorized Windows run, evidence retrieval, and the focused installer upgrade check are required to qualify the sentinel. Use [the PSUB3 plan](PSUB3-IMPLEMENTATION-PLAN.md) and [PSUB2-E approval](PSUB2-E-FINAL-REVIEW.md) as the baseline.

## Scope and approvals

The manual PSUB workflow offers `windows-sentinel` on protected `main`. It defaults to `synthetic`. The sentinel also requires `PSUB3_ENABLE_WINDOWS_SENTINEL=true`, which is independent of the PSUB3-B preflight switch. Dispatch and the build environment review are separate. The approval comment binds the run, commit, CPython 3.13.18 source and digest, CPython 3.14.10 x64 bootstrap, recipient key, SDK, CRT inputs, and disk limits. Use the existing independent reviewer mode by default. Solo review requires the existing explicit authorization.

The candidate is for qualification. The existing synthetic promotion job accepts only the synthetic profile. The profile does not sign installers or create a release. [Approval workflow](../.github/workflows/psub3-preflight.yml) · [PSUB3-B review rules](PSUB3-B-PREFLIGHT.md#review-the-repository-settings)

## Build and evidence

1. Reuse PSUB3-B's hosted provisioner and use its recorded executable. The exact final CPython 3.14.10 x64 identity and executable hash are checked before use. This single job provisions once, relying on the approved PSUB3-B idempotency run.
2. Check the distinct OS and build volumes against the approved preflight-derived floors of 10/12 GiB before provisioning and 5/10 GiB before compilation. Keep build temp, workspace, and staging on the build volume. Require reserves of 2/4 GiB on the OS/build volumes. Record two-second disk and available-memory samples during the build as minima, check disk after packaging and encryption, and report a post-upload disk check. Use the actual runner allocation for the qualification record. [Threshold basis](PSUB3-B-PREFLIGHT.md#psub3-c-disk-thresholds)
3. Verify the official source archive SHA-256 and detached OpenPGP signature against the release-manager fingerprint used in PSUB2-D. Verify the Microsoft VSIX and its two DLLs against their approved SHA-256 pins, publisher signature, and file version `14.52.37029.0`. Set `VCRedistDir` for the unattended Windows PowerShell 5.1 build only. [Release runbook](release_runbook.md) · [PSUB2-D results](PSUB2-D-RESULTS.md)
4. Require the matching successful terminal receipt and Build Evidence for the approved source and commit. Check the 48-file inventory, 12 external payloads, release ZIP digest, and exact CRT versions in `exe.msi`. Encrypt the ZIP, Build Evidence, and logs with the approved public recipient key. A reserve breach after packaging or encryption fails the job and replaces the candidate bundle with encrypted diagnostics. The private key remains with the operator.
5. After an authorized run, verify the downloaded Actions archive digest, decrypt locally, bind the record to the approved request, and recheck the candidate ZIP digest. Compare package identities and recorded toolchain against PSUB2-D and run the planned focused upgrade check from signed CPython 3.13.17. Require the installed `vcruntime140.dll` and `vcruntime140_1.dll` SHA-256 digests to match the approved CRT pins before accepting the sentinel. Reuse the PSUB0–PSUB2 evidence for the existing installer matrix and earlier checks.

The source-signature verification needs access to python.org and the release-manager key endpoint on keys.openpgp.org. The pinned CRT comes from Microsoft's catalog download endpoint. The runner also needs the existing approved provisioning and build dependency sources. [Sentinel pins](../.github/psub/sentinel.json)

## Separate follow-up — CPython 3.14.11 bootstrap security review

Status: pending separate review. Check official release notes and security advisories, assess changes relevant to the PSUB bootstrap and documentation toolchain, and review distribution provenance and pins. If a change is approved, agree targeted compatibility and qualification evidence before changing the version policy or manifest. The sentinel uses the approved CPython 3.14.10 x64 bootstrap.
