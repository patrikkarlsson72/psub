# PSUB modernization handover

## Status

PSUB0-A and PSUB0-B are complete on development branch `codex/psub-modernization`, based on reviewed main commit `41122ce2ce37478a8517015539cf121659e80a4f`. PSUB1-A and the four PSUB1-B1 acceptance checks are approved. PSUB1-B2 is complete and awaiting build environment acceptance. Python 3.14.10 x64 from Python.org is the installed compatibility candidate.

The [PSUB0 technical audit](documentation/PSUB0-TECHNICAL-AUDIT.md) is the baseline for review. It includes the audited checkout and commit, complete Windows build flow, prioritized findings, execution options, proposed regression tests, and decisions still needed. PSUB0-A was a static audit. A clean Windows build, installer qualification, and runner capacity measurements are still pending.

The [PSUB1 Windows baseline plan](documentation/PSUB1-BASELINE-PLAN.md) records the original guest's toolchain and recovery state. The [PSUB1-B1 results](documentation/PSUB1-B1-RESULTS.md) record guest verification, updates, evaluation expiry, and the media-free `PSUB-Windows-Clean` disk checkpoint on the external SSD. Windows booted successfully from the new chain. Firmware and TPM state export and independent restore remain unverified. The original `PSUBmachine` and `LatestSnapshot1` remain the recovery environment.

The [PSUB1-B2 results](documentation/PSUB1-B2-RESULTS.md) record installation, idempotency, and source-level compatibility for 3.11.18, 3.12.16 and 3.13.18. The candidate booted without installation media from `PSUB-Build-Provisioned`, the external child checkpoint of `PSUB-Windows-Clean`. The [provisioning instructions](provisioning/README.md) describe the pinned installer and verification procedure. The existing UI rejects 3.14 under its current allowlist. End-to-end release qualification and any changes to the build engine or UI require separate approval.

## Architecture and review priorities

- The existing PowerShell CLI drives CPython's Windows compiler and packaging steps. The PowerShell operator UI launches the same CLI. The public landing page has its own build and test path.
- Resolve the two P0 findings before promoting automated release output. Bind the verified archive to the source actually built, and require a complete artifact set produced by the current run.
- Proposed first milestone is one verifiable standard x64 Python 3.12 security-release build on an approved clean Windows VM. Capture source and artifact provenance, actual tooling and dependencies, elapsed time, and peak disk use. Use those results to assess later hosted automation and Python 3.13 qualification.
- The technical review needs the enterprise artifact and signing policy, upgrade and target Windows requirements, approved egress and package sources, and the scope of legacy 3.10 support. [Audit open questions](documentation/PSUB0-TECHNICAL-AUDIT.md#open-questions-and-blockers)

Use the [release runbook](documentation/release_runbook.md), [secure build checklist](documentation/secure_build_checklist.md), and [PSUB release-ops skill](skills/psub-release-ops/SKILL.md) when planning authorized Windows qualification.

## Future backlog

**Standalone MSI installer** — Assess a separately distributable MSI for enterprise deployment. Define the installable scope, version and upgrade identity, silent installation and removal behavior, signing, and dependencies on the existing CPython bundle or component MSIs. Schedule this after the release artifact contract is agreed. This item is pending scope and approval.

**Bootstrap and target support** — Add support for official Python.org Windows bootstrap binaries with flexible, validated version selection shared by the CLI and local UI. Qualify bootstraps against each target's helpers, documentation, and end-to-end release build. Add support for Python 3.13 security release builds.

**Release operator workflow** — Add a manually triggered GitHub Actions workflow. An authorized colleague should be able to initiate and retrieve a validated build independently, with no more than five minutes of active operator effort. Publish an English `RELEASE-OPERATOR-GUIDE.md`. Require separate approval to build and to release the validated artifacts.
