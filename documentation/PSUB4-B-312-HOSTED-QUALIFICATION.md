# CPython 3.12.16 hosted qualification

The standard 3.12.16 x64 build with the approved 3.14.11 x64 NuGet bootstrap completed hosted qualification on its first attempt. The operator catalog enables this exact pair through the existing PSUB4 build workflow. It binds the approved run and qualification profile digest `d50f76dfb9c37480060ab681fe9eed5ab0a2520697032eb1f6421114847cca04`. The local 3.14.10 approvals and the 3.13.18 operator entry retain their existing scope. [PSUB2-B/C Windows qualification](PSUB2-BC-WINDOWS-QUALIFICATION.md#cpython-31216-x64-reference-build) · [Approved 3.13.18 hosted result](PSUB4-B-HOSTED-QUALIFICATION.md#approved-hosted-result)

## Hosted result

[Run 50913298772](https://github.com/patrikkarlsson72/psub/actions/runs/50913298772) succeeded on attempt 1 after manual Solo approval on protected `main` at commit `cd91d7c8b07c51df7a15283a07c38e08b4c66a72`. The approved request SHA-256 was `f071149afc7b20f799c0fb284c91c4043be1a71ff29e12dd905a284a9226fa61`. Provisioning verified HTTPS and matched the NuGet package, executable and DLL pins. The `windows-2022` image was `20261213.394.1`. MSVC `14.44.35207` and SDK `10.0.26100.0` matched PSUB2. The CLI completed in 1,480 seconds.

The [encrypted evidence artifact](https://github.com/patrikkarlsson72/psub/actions/runs/50913298772/artifacts/17488942215) matched the published archive digest and decrypted locally to the approved request. All 48 candidate ZIP members matched their recorded hashes and the artifact and 12 external payload names matched PSUB2. The source signature, Visual Studio CRT input and produced MSI CRT checks passed. The minimum free space sampled during the build was 72.83 GiB on the OS volume and 217.29 GiB on the work volume. The post-upload reserve step passed. Sphinx 8.2.3 generated HTML successfully. The only resolved documentation package change from PSUB2 was pip 26.2.2 to 26.3.

| Retained item | SHA-256 |
|---|---|
| Downloaded Actions artifact | `8c8d3e6711eaba0df2ced54ab6b2388563783427d6fb47073f750da7e6a0f3f5` |
| Candidate ZIP | `2d585bdbba05a5a785ec253484906bd198582574a0127b0fd851975caf79a13c` |
| Candidate bundle | `654711e9f87e7be23bea6f9da691d9efeae804907ddcc5d03a258d4c1bf4e97c` |

The qualification switch was disabled after the run. Raw evidence stays in private local storage.

## Focused upgrade

The first media lookup stopped before any installer ran because Windows shortened the ISO label. The launcher was adjusted to the label Windows reported. The same read-only media and verified candidate were used for the installer check.

On the offline disposable Windows x64 VM, the Python.org 3.12.10 predecessor matched the retained digest and passed Authenticode verification. Its installation exited 0 in 55.1 seconds. The candidate upgrade exited 0 in 280.5 seconds, Burn recorded `MajorUpgrade`, and the x64 registration retained the original install path. The MSI package names and versions matched the PSUB2 installer evidence. The upgraded interpreter reported `3.12.16 AMD64 64`. A fresh venv reinstalled bundled pip 25.0.1 offline and passed `pip check`.

Both installed CRT DLLs reported `14.44.35211.0` and matched the qualification profile SHA-256 pins. Uninstall exited 0 in 76.4 seconds and removed the executable, CRT DLLs and Python registrations. The reference guest definition and backing disk metadata matched the preflight records. The private upgrade evidence ZIP matched on guest and host with SHA-256 `45ddbc8984a793112f9ccb066cbb78149ff89103d9f50c5c640f2f3933c0c704`. [CRT pins](../.github/psub/qualification-3.12.16.json) · [Retained PSUB2 installer evidence](PSUB2-BC-WINDOWS-QUALIFICATION.md#installer-validation)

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

The producing run and focused installer evidence above support the 3.12.16 operator entry. A change to the pinned qualification inputs requires review before updating that entry.
