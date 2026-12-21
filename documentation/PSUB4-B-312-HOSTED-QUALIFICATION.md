# CPython 3.12.16 hosted qualification

The qualification workflow can prepare an exact standard 3.12.16 x64 request with the approved 3.14.11 x64 NuGet bootstrap. Hosted evidence for this pair is pending. The 3.12.16 operator catalog entry remains absent, and the local 3.14.10 approvals and the 3.13.18 operator entry retain their existing scope. [PSUB2-B/C Windows qualification](PSUB2-BC-WINDOWS-QUALIFICATION.md#cpython-31216-x64-reference-build) · [Approved 3.13.18 hosted result](PSUB4-B-HOSTED-QUALIFICATION.md#approved-hosted-result)

## Reviewed 3.12.16 inputs

| Input | Requirement |
|---|---|
| Source | Python.org XZ archive with SHA-256 `b5796915dc45ff745cfb4e990a7e7c93d6f546328a102ce31448d69ebc37575c`. The retained archive matched the published digest and the detached OpenPGP signature verified locally against Thomas Wouters's pinned fingerprint `7169605F62C751356D054A26A821E680E5FA6305`. The hosted path repeats digest and signature verification before the CLI checks its own archive copy. [Python.org release files](https://www.python.org/downloads/release/python-31216/#files) · [PSUB1 source evidence](PSUB1-C1-RESULTS.md#environment-and-source-verification) |
| Runner and bootstrap | `windows-2022`, SDK `10.0.26100.0`, and fresh extraction of the pinned 3.14.11 NuGet package. The request binds the base manifest, bootstrap manifest, package, interpreter and DLL pins. Provisioning retains verified HTTPS and records actual runner and MSVC versions for comparison with PSUB2. |
| CRT | The retained PSUB2-B/C `exe.msi` contains both app-local CRT DLLs at `14.44.35211.0`. The profile pins their SHA-256 values from the retained MSI payload. Check those exact hashes, file versions and Microsoft signatures in the selected Visual Studio x64 redistributable before compilation. Check both file rows in the produced `exe.msi`. The 3.13.18 VSIX and its newer minimum continue to apply to its own path. A changed Visual Studio CRT requires review before accepting a new qualification input. |
| Installer and evidence | Expect the exact 48 artifact names and 12 Burn external payload names from PSUB2-B/C. The engine checks MSI product version `3.12.16150.0`, x64 template, bundle and payload identity, and release ZIP contents. Keep the existing disk floors and reserves and encrypted-only handoff. |

[Qualification input profile](../.github/psub/qualification-3.12.16.json) · [Source and bootstrap policy](setup_bootstrap_python.md)

## Evidence for a later authorized run

1. Select **PSUB4 bootstrap qualification**, protected `main`, and target `3.12.16`. Follow the existing enable switch and request-bound Independent or authorized Solo approval procedure. Review the qualification profile digest and source, CRT and installer inventory values in the immutable request before approving. [Hosted qualification procedure](PSUB4-B-HOSTED-QUALIFICATION.md#qualification-run-procedure)
2. Verify the encrypted candidate and terminal receipt before installation. Compare the recorded toolchain, actual dependency acquisition, HTML documentation output, package versions, artifact names, external payloads and CRT evidence with PSUB2-B/C. Record any material differences. The source and installer inventory are pinned by name and identity, and a fresh build can produce different artifact hashes.
3. Use that exact candidate on an isolated disposable Windows x64 VM. Verify the official signed 3.12.10 predecessor, perform the in-place upgrade, and confirm Burn reports a related major upgrade and the existing x64 install registration is retained. Verify runtime startup, offline bundled pip and both installed CRT hashes. Uninstall and verify the runtime, both DLLs and registrations are removed. Reuse the PSUB2-B/C interactive, silent and offline matrix for unaffected behavior. [Official 3.12.10 installer](https://www.python.org/downloads/release/python-31210/#files) · [Retained installer evidence](PSUB2-BC-WINDOWS-QUALIFICATION.md#installer-validation)

Enable the normal 3.12.16 operator entry only after the producing run and focused installer evidence are reviewed and approved.
