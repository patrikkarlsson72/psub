# PSUB modernization handover

## Status

PSUB0-A and PSUB0-B are complete on development branch `codex/psub-modernization`, based on reviewed main commit `41122ce2ce37478a8517015539cf121659e80a4f`. PSUB1-A has inspected the existing Windows build environment and documented a replacement plan. VM installation and provisioning await explicit approval. The proposed release-build qualification remains a separate approval.

The [PSUB0 technical audit](documentation/PSUB0-TECHNICAL-AUDIT.md) is the baseline for review. It includes the audited checkout and commit, complete Windows build flow, prioritized findings, execution options, proposed regression tests, and decisions still needed. PSUB0-A was a static audit. A clean Windows build, installer qualification, and runner capacity measurements are still pending.

The [PSUB1 Windows baseline plan](documentation/PSUB1-BASELINE-PLAN.md) records the verified Windows ISO digest, existing VirtIO media and guest toolchain, and the disk and snapshot recovery state. It proposes a separate candidate VM on a standalone disk, with licensed Windows for durable use and two checkpoints taken with installation media disconnected. The current installation and `LatestSnapshot1` are the recovery environment. Review the Windows edition and licensing path, VirtIO provenance, and proposed storage allocation before approving installation.

## Architecture and review priorities

- The existing PowerShell CLI drives CPython's Windows compiler and packaging steps. The PowerShell operator UI launches the same CLI. The public landing page has its own build and test path.
- Resolve the two P0 findings before promoting automated release output. Bind the verified archive to the source actually built, and require a complete artifact set produced by the current run.
- Proposed first milestone is one verifiable standard x64 Python 3.12 security-release build on an approved clean Windows VM. Capture source and artifact provenance, actual tooling and dependencies, elapsed time, and peak disk use. Use those results to assess later hosted automation and Python 3.13 qualification.
- The technical review needs the enterprise artifact and signing policy, upgrade and target Windows requirements, approved egress and package sources, and the scope of legacy 3.10 support. [Audit open questions](documentation/PSUB0-TECHNICAL-AUDIT.md#open-questions-and-blockers)

Use the [release runbook](documentation/release_runbook.md), [secure build checklist](documentation/secure_build_checklist.md), and [PSUB release-ops skill](skills/psub-release-ops/SKILL.md) when planning authorized Windows qualification.

## Future backlog

**Standalone MSI installer** — Assess a separately distributable MSI for enterprise deployment. Define the installable scope, version and upgrade identity, silent installation and removal behavior, signing, and dependencies on the existing CPython bundle or component MSIs. Schedule this after the release artifact contract is agreed. This item is pending scope and approval.
