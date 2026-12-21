# PSUB modernization handover

## Status

PSUB0-A and PSUB0-B are complete on development branch `codex/psub-modernization`, based on reviewed main commit `41122ce2ce37478a8517015539cf121659e80a4f`. **PSUB1 is closed.** The baseline, provisioning, static artifact validation and PSUB1-C2 installer validation have been approved.

**PSUB2 is closed.** Steps A through E are approved, including the final regression review. The qualified 3.12.16 x64 reference and standard 3.13.18 x64 build both used Python.org CPython 3.14.10 x64. Python 3.10 is legacy/EOL and outside mandatory qualification. [PSUB2 plan](documentation/PSUB2-IMPLEMENTATION-PLAN.md) · [PSUB2-B/C qualification](documentation/PSUB2-BC-WINDOWS-QUALIFICATION.md) · [PSUB2-D results](documentation/PSUB2-D-RESULTS.md) · [PSUB2-E final review](documentation/PSUB2-E-FINAL-REVIEW.md) · [Python version status](https://devguide.python.org/versions/)

**PSUB3-C is approved.** Hosted run 50810109686 built the standard CPython 3.13.18 x64 candidate with the approved 3.14.10 x64 NuGet bootstrap. Encrypted evidence retrieval and disk reserve checks passed. The same candidate upgraded signed 3.13.17 in a disposable Windows installer guest, matched both installed app-local CRT SHA-256 pins, and uninstalled cleanly. The hosted sentinel is disabled. The separate CPython 3.14.11 bootstrap security review remains open. [PSUB3-C qualification](documentation/PSUB3-C-SENTINEL.md) · [Bootstrap follow-up](documentation/PSUB3-C-SENTINEL.md#separate-cpython-31411-bootstrap-security-follow-up)

The [PSUB0 technical audit](documentation/PSUB0-TECHNICAL-AUDIT.md) is the baseline for review. It includes the audited checkout and commit, complete Windows build flow, prioritized findings, execution options, proposed regression tests, and decisions still needed. Enterprise deployment qualification remains pending.

The [PSUB1 Windows baseline plan](documentation/PSUB1-BASELINE-PLAN.md) records the original guest's toolchain and recovery state. The [PSUB1-B1 results](documentation/PSUB1-B1-RESULTS.md) record guest verification, updates, evaluation expiry, and the media-free `PSUB-Windows-Clean` disk checkpoint on the external SSD. Windows booted successfully from the new chain. Firmware and TPM state export and independent restore remain unverified. The original `PSUBmachine` and `LatestSnapshot1` remain the recovery environment.

The [PSUB1-B2 results](documentation/PSUB1-B2-RESULTS.md) record installation, idempotency, and source-level compatibility for 3.11.18, 3.12.16 and 3.13.18. The candidate booted without installation media from `PSUB-Build-Provisioned`, the external child checkpoint of `PSUB-Windows-Clean`. The [provisioning instructions](provisioning/README.md) describe the pinned installer and verification procedure. PSUB2-C accepts the 3.14.10 x64 reference bootstrap for supported target pairs.

The [PSUB1-C1 results](documentation/PSUB1-C1-RESULTS.md) record the signature-verified source, 37-minute CLI build, guest disk usage, Build Evidence, and static validation of the unsigned Windows bundle and 47 other collected files. The artifacts and raw evidence stay on the external SSD. Signing and publication require separate approval.

The [PSUB1-C2 results](documentation/PSUB1-C2-RESULTS.md) record checksum verification and successful interactive, silent and offline installation on the disposable `PSUBmachine-installer-test` VM. The x64 runtime and offline pip checks passed. The unsigned bundle upgraded official Python 3.12.10 in place. The tested Python installations and the separately installed launcher were removed successfully. Raw evidence remains private on the external SSD.

## Architecture and review priorities

- The existing PowerShell CLI drives CPython's Windows compiler and packaging steps. The PowerShell operator UI launches the same CLI. The public landing page has its own build and test path.
- Use the approved PSUB2-E review as the acceptance baseline for future Windows build changes. [PSUB2-E final review](documentation/PSUB2-E-FINAL-REVIEW.md)
- Use the PSUB3-C hosted measurements alongside the PSUB1-C1 and PSUB2 Windows qualification records when selecting a hosted runner.
- The technical review needs the enterprise artifact and signing policy, upgrade and target Windows requirements, and approved egress and package sources. [Audit open questions](documentation/PSUB0-TECHNICAL-AUDIT.md#open-questions-and-blockers)

Use the [release runbook](documentation/release_runbook.md), [secure build checklist](documentation/secure_build_checklist.md), and [PSUB release-ops skill](skills/psub-release-ops/SKILL.md) when planning authorized Windows qualification.

## Future backlog

**Standalone MSI installer** — Assess a separately distributable MSI for enterprise deployment. Define the installable scope, version and upgrade identity, silent installation and removal behavior, signing, and dependencies on the existing CPython bundle or component MSIs. Schedule this after the release artifact contract is agreed. This item is pending scope and approval.

**Bootstrap and target support** — Qualify future bootstrap updates against each target's helpers, documentation, and end-to-end release build. Free-threaded builds and additional architectures require separate qualification.

**Release operator workflow** — Add a manually triggered GitHub Actions workflow. An authorized colleague should be able to initiate and retrieve a validated build independently, with no more than five minutes of active operator effort. Publish an English `RELEASE-OPERATOR-GUIDE.md`. Require separate approval to build and to release the validated artifacts.
