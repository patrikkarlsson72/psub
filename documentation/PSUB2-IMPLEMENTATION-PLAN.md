# PSUB2 — Unattended builds and Python 3.13

**Status** · Approved. PSUB2-A covers step 1 and its applicable review gates. [PSUB2-A results](PSUB2-A-RESULTS.md)

## Baseline and scope

Keep the existing PowerShell CLI and GUI, build stages, and working entry points. Use the approved Windows VM and Python.org Python `3.14.10` x64 bootstrap for qualification. PSUB1 built CPython 3.12.16 x64 with this bootstrap, VS 2022 Build Tools and SDK `10.0.26100.0`. The resulting unsigned bundle passed interactive, silent, offline and upgrade tests. Python 3.13.18 passed helper and documentation compatibility probes. Its complete Windows build and installer remain to be qualified. [Provisioning](PSUB1-B2-RESULTS.md) · [Reference build](PSUB1-C1-RESULTS.md) · [Installer validation](PSUB1-C2-RESULTS.md)

## Implementation order

1. **Unattended execution and exit codes.** Make the existing CLI runnable from Windows PowerShell 5.1 with explicit inputs and no prompts. Capture the native exit code and logs for each stage and the final PowerShell child process. Return `0` only after all required stages and evidence checks pass. Preserve the existing MSI failure-text guard. Record a terminal result with the failing stage and raw exit code where available. Treat timeout, interruption or a missing exit result as failure, and surface it in the GUI. Keep documentation helper installs inside the build venv and record the versions actually used.
2. **Source and output validation.** Require verified archive intake for unattended builds. Validate archive path and link containment, extract into a fresh per-run workspace, and record the source digest and verification result in Build Evidence. Isolate workspaces and stage output until validation succeeds. Verify the current run's version, architecture, expected artifacts and external MSI payloads referenced by the bundle. Rehash the release ZIP contents against the staged files, and require complete evidence before reporting success. This addresses both audit P0 findings. [Audit findings](PSUB0-TECHNICAL-AUDIT.md#prioritized-findings)
3. **Shared CLI and GUI version handling.** Use one PowerShell validator for executable discovery, tested bootstrap/target pairs and compatibility messages. Keep target version separate from bootstrap version. Accept the approved 3.14.10 path for qualified targets, preserve explicit CLI paths and existing working combinations, and reject WindowsApps aliases. Update GUI readiness, labels and errors to use the same policy. Keep the existing source-directory entry point for manual builds.
4. **Standard CPython 3.13 x64.** Qualify 3.13.18 first, using the B2 compatibility evidence. Verify dependency acquisition, optimized compilation, HTML documentation, WiX packaging and the target-specific artifact inventory. On a disposable Windows guest, validate the unsigned installer, runtime, pip, applicable upgrade and uninstall. Record the tested bootstrap/target pair before enabling it in the shared policy. Free-threaded builds and additional architectures require separate qualification.

## Review gates

- **Execution and evidence.** Test success, native nonzero exit, MSI failure text with exit `0`, timeout, interrupted GUI child and missing status. Exercise digest mismatch, stale output, missing payload, ZIP mismatch and evidence-write failure. A failed run must leave logs available and no release marked complete.
- **Preservation.** Rerun the verified 3.12.16 x64 build and compare artifact types, metadata and installer behavior with PSUB1. Check CLI/GUI version decisions agree and exercise existing 3.11 HTML and legacy 3.10 CHM paths when their prerequisites are available. Confirm that documentation steps leave machine-wide bootstrap packages intact.
- **3.13 readiness.** Require the same unattended build and disposable-guest checks for standard 3.13 x64. Record elapsed time, peak disk use and the actual toolchain for both reference runs. [Audit regression cases](PSUB0-TECHNICAL-AUDIT.md#proposed-regression-tests)

Hosted runner selection, the manual GitHub Actions workflow, the release operator guide, standalone MSI, signing and publication remain backlog items. Build and release approval stay separate. [Handover backlog](../HANDOVER.md#future-backlog)
