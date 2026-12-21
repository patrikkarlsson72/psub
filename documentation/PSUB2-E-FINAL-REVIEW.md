# PSUB2-E — Final regression review

The approved PSUB2-A through PSUB2-D results cover the implementation plan's acceptance criteria. This review checked the link between the final production code and the Windows qualification, reproduced the Visual C++ build input, and verified the retained evidence. PSUB2-E is approved and PSUB2 is closed. [Approved implementation plan](PSUB2-IMPLEMENTATION-PLAN.md)

## Code and evidence equivalence

The production code reviewed is commit `42491b84fdd5c142d9630171d8e15a834592bec9`. Applying the retained corrected PSUB2-D patch to the baseline bundle at `d1d33089df25006f261389a0712312e832481990` and replaying the recorded Git metadata reproduced commit `95c3ffda802763c8d9bf1cac2811edb11ee0e2a1` from the clean 3.13.18 Build Evidence. That commit and `42491b8` have the same complete `Script/` tree, `ccf91f9c052eb0c9ccd8adc2a25392f1094471ee`. The branch's version-policy test file also matches the file used for the Windows qualification checks.

The 3.12.16 evidence identifies clean commit `8c43234f78a5f9b4edcc6357f6082fbc2950be8e`. The production differences from that commit are confined to the CLI and shared policy. The 3.13.18 policy branch and DLL checks require that exact target. The remaining adjustment in the shared MSI loop initializes and releases the optional runtime view, which is empty for 3.12.16. The GUI, validator and evidence scripts are identical to the 3.12.16 build's tree. [PSUB2-B/C qualification](PSUB2-BC-WINDOWS-QUALIFICATION.md) · [PSUB2-D qualification](PSUB2-D-RESULTS.md)

## Acceptance criteria

| Approved gate | Evidence reviewed |
|---|---|
| Unattended execution and failure reporting | Windows PowerShell 5.1 execution tests on the corrected D candidate cover successful execution, native exit 37, MSI failure text with native exit 0, timeout and descendant cleanup, and failure to write evidence. The same suite checks GUI success, native failure, interrupted child and missing receipt. Live Windows GUI checks show the native failure and retain its logs without promoting artifacts. |
| Source validation, staging and evidence | The Windows 5.1 integration and Python validator checks cover wrong digests, archive path and link containment, stale output, missing MSI payloads, and changed ZIPs. The failed-run cases retain diagnostics and withhold a completed release. Both approved builds have exit 0, a successful terminal receipt and complete evidence for 48 files and 12 external payloads. The saved release ZIPs and the bundles within them matched the approved SHA-256 values on recheck. |
| Existing workflow and version policy | The B/C Windows qualification covers CLI and GUI agreement, discovery, supported manual and unattended decisions, and the 3.11.18 upstream HTML build. The approved 3.12.16 unattended build matches the PSUB1 inventory and installer lifecycle. D's policy and live GUI checks preserve those paths and add the exact 3.13.18 x64 pair with bootstrap 3.14.10 x64. B/C's 3.13 denial was recorded before that pair was enabled. Python 3.10 remains legacy, manual and outside mandatory qualification. |
| Standard 3.13 readiness | Approved D evidence covers verified dependencies, both PGO passes, HTML documentation, WiX packaging, the standard x64 artifact inventory, and interactive, silent, offline and upgrade installation with runtime, pip and uninstall checks. The D report compares the actual toolchains, elapsed times and sampled peak disk use. The retained before and after inventories match byte for byte for both machine-wide 3.14.10 bootstraps. |

[Execution results](PSUB2-A-RESULTS.md) · [Validation results](PSUB2-B-RESULTS.md) · [Version-policy results](PSUB2-C-RESULTS.md) · [Windows regression and 3.12.16 installer evidence](PSUB2-BC-WINDOWS-QUALIFICATION.md) · [3.13.18 build and installer evidence](PSUB2-D-RESULTS.md)

## Visual C++ runtime prerequisite

The exact Microsoft VSIX was fetched again and its SHA-256 matched the retained catalog digest. Both x64 DLLs were extracted into a fresh redistributable root with the documented layout. Each DLL matched the qualified input, optimized output and the files present after the upgrade from the official 3.13.17 installer. Their recorded Windows file versions and the independently read `exe.msi` File table entries all report `14.52.37029.0`. The qualifying Windows run verified the input DLL signatures. The retained negative receipt shows the old default runtime rejected before compilation at `visual-studio`, exit 1, with zero published outputs. The runbook records the pinned input and the separate minimum version enforced by PSUB. [Visual C++ runtime setup](release_runbook.md#visual-c-runtime-for-cpython-31318-x64)

The D evidence includes `checks-final/crt-early-result.json`, `copied-runtime.json`, `package-checks.json` and `installers/upgrade-installed-crt.json`. Both approved builds, their installer receipts and the E verification files are retained privately on the external SSD.

## Targeted checks run for this review

The final branch passed the 12 Python validator tests and the PowerShell version-policy fixture suite on the Linux host. The fixture suite used the real 3.13.18 archive to confirm that the CLI and GUI agree in rejecting an unqualified bootstrap and that the CLI stops at `version-policy`. The approved Windows PowerShell 5.1 runs supply the Windows execution and installer evidence. The review reused both builds and all installers and verified that the reference VM definitions, snapshots and backing-disk metadata match their recorded baseline.

The approved installers remain unsigned and private. Free-threaded targets, other architectures, signing, public distribution, and hosted or enterprise deployment are outside the approved qualification.
