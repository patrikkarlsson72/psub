# PSUB modernization handover

## Authoritative architecture

1. PSUB remains open source and its GitHub repository remains public.
2. Internal operators and colleagues build Python installers with GitHub Actions. Build, approval, encrypted retrieval and verification work independently of AWS.
3. Preserve the existing build and release approval controls. Bind decisions to the reviewed request, commit, run, attempt, artifact ID, SHA-256 and destination where applicable. Keep real installer and evidence bundles encrypted in Actions, and decrypt and verify them locally with an authorized key.
4. Reserve private Amazon S3 in Stockholm (`eu-north-1`) exclusively for future commercial distribution.
5. Commercial customers purchase and download prebuilt, verified and signed installers through the commercial delivery channel. Their purchase and download require no GitHub Actions access.

These decisions supersede the PSUB4-D internal synthetic S3 pilot sequence. The merged prototype and its tests are reference material for commercial delivery. The earlier read-only review found no pilot stack or GitHub OIDC provider and verified the existing manual AWS budget. The [draft readiness PR #30](https://github.com/patrikkarlsson72/psub/pull/30) documents the former pilot route and is superseded as an implementation plan. [PSUB4-D storage decision](documentation/PSUB4-D-STORAGE-PLAN.md)

## Handover for a fresh Codex or ChatGPT session

Read this section and [AGENTS.md](AGENTS.md) first, then use the [operator guide](RELEASE-OPERATOR-GUIDE.md), [PSUB3 closeout](documentation/PSUB3-IMPLEMENTATION-PLAN.md#psub3-closeout) and [PSUB4 plan](documentation/PSUB4-IMPLEMENTATION-PLAN.md). A chat session without repository access can start from the five decisions above and request the relevant files. Use the approved Windows evidence and the existing GitHub-only walkthrough. PSUB4-C is paused pending colleague availability. Live independent team validation remains open. The retained successful synthetic run was Solo. PSUB4-D's S3 pilot is shelved, and commercial signing, purchase and downloads are future work. Implementation is paused. Resume only on a new explicit assignment and obtain separate authorization for hosted runs, rebuilds, AWS changes, signing or publication.

## Status

PSUB0-A and PSUB0-B are complete on development branch `codex/psub-modernization`, based on reviewed main commit `41122ce2ce37478a8517015539cf121659e80a4f`. **PSUB1 is closed.** The baseline, provisioning, static artifact validation and PSUB1-C2 installer validation have been approved.

**PSUB2 is closed.** Steps A through E are approved, including the final regression review. The qualified 3.12.16 x64 reference and standard 3.13.18 x64 build both used Python.org CPython 3.14.10 x64. Python 3.10 is legacy/EOL and outside mandatory qualification. [PSUB2 plan](documentation/PSUB2-IMPLEMENTATION-PLAN.md) · [PSUB2-B/C qualification](documentation/PSUB2-BC-WINDOWS-QUALIFICATION.md) · [PSUB2-D results](documentation/PSUB2-D-RESULTS.md) · [PSUB2-E final review](documentation/PSUB2-E-FINAL-REVIEW.md) · [Python version status](https://devguide.python.org/versions/)

**PSUB3 is closed with limitations.** Windows preflight and the original synthetic Solo pilot passed. Hosted run 50810109686 built standard CPython 3.13.18 x64 with the approved 3.14.10 x64 NuGet bootstrap. Encrypted evidence retrieval and disk reserve checks passed. The same candidate upgraded signed 3.13.17 in a disposable Windows installer guest, matched both installed app-local CRT SHA-256 pins, and uninstalled cleanly. The hosted sentinel is disabled. Later Solo attempts stopped before release approval. Hosted synthetic reliability and independent team validation remain open in PSUB4. [PSUB3 closeout](documentation/PSUB3-IMPLEMENTATION-PLAN.md#psub3-closeout) · [Sentinel qualification](documentation/PSUB3-C-SENTINEL.md) · [Operator validation record](RELEASE-OPERATOR-GUIDE.md#psub3-d-operator-validation-record)

**PSUB4-A is merged. PSUB4-B is closed.** The operator catalog enables standard 3.11.18, 3.12.16 and 3.13.18 x64. All three use the pinned 3.14.11 x64 NuGet bootstrap and passed hosted builds and focused Windows upgrades. The 3.11.18 candidate also passed a clean offline install. Earlier approvals retain their scope. [Merged PR #26](https://github.com/patrikkarlsson72/psub/pull/26) · [PSUB4-C plan](documentation/PSUB4-IMPLEMENTATION-PLAN.md#c-team-operation-and-synthetic-reliability) · [3.12.16 evidence](documentation/PSUB4-B-312-HOSTED-QUALIFICATION.md#hosted-result) · [3.13.18 evidence](documentation/PSUB4-B-HOSTED-QUALIFICATION.md#approved-hosted-result) · [3.11.18 evidence](documentation/PSUB4-B-311-HOSTED-QUALIFICATION.md#hosted-result) · [Operator guide](RELEASE-OPERATOR-GUIDE.md#build-a-qualified-cpython-version)

**PSUB4-C is paused pending colleague availability.** The 2026-12-23 review verified owner-only PR merges into protected `main`, the independent build gate and both Solo environments. The release environment still needs a distinct required reviewer and self-review prevention. The owner is the build reviewer. A separate dispatcher and release reviewer are pending. The Solo operator variable is unset, and all Windows switches are off. Retained run 51064589136 supports artifact retrieval and local decryption verification. The owner reported a successful standalone Python 3.11.18 EXE installation in a Windows VM. PSUB4-B independently verified a clean offline installation and focused upgrade using the complete release layout. Confirm the stored recipient public key before granting dispatcher write access. The independent synthetic pilot still needs separate authorization. [PSUB4-C status and blockers](documentation/PSUB4-IMPLEMENTATION-PLAN.md#2026-12-23-readiness-record)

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

**Bootstrap and target support** — Free-threaded builds and additional architectures require separate qualification. [PSUB4 bootstrap qualification](documentation/PSUB4-IMPLEMENTATION-PLAN.md#b-bootstrap-qualification)

**Synthetic reliability and independent operator validation** — Investigate the hosted synthetic failure using the diagnostics merged in PR #16. Configure separate team roles and approval environments under a reviewed repository policy. Demonstrate independent synthetic promotion and a colleague's dispatch, monitoring and evidence checks in at most five minutes of active effort. Reuse the retained Windows evidence. [PSUB4 team operation](documentation/PSUB4-IMPLEMENTATION-PLAN.md#c-team-operation-and-synthetic-reliability) · [Release operator guide](RELEASE-OPERATOR-GUIDE.md)
