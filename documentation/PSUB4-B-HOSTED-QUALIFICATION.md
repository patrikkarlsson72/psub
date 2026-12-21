# PSUB4-B hosted qualification plan

Standard CPython 3.13.18 x64 with the official CPython 3.14.11 x64 NuGet bootstrap is approved for the PSUB4 operator workflow on `windows-2022`. The [PSUB3-C run 50810109686](PSUB3-C-SENTINEL.md#approved-hosted-result) remains the 3.14.10 hosted baseline, and [PSUB2-D](PSUB2-D-RESULTS.md) retains the Windows build and installer matrix.

## Approved hosted result

[Run 50896971070](https://github.com/patrikkarlsson72/psub/actions/runs/50896971070) succeeded on attempt 1 after manual Solo approval on protected `main` at commit `09c84d62d40dd7f7296db45da8f02f3c610bb306`. The exact request SHA-256 was `3c6e2dc5a3239c531778eb882c65768ea1e0d6042dbd8f8f6e7c0da66716d6f3`. Provisioning matched the NuGet package, executable and DLL pins and passed verified HTTPS. The runner used image `20261213.394.1`, MSVC `14.44.35207` and SDK `10.0.26100.0`, matching the retained hosted baseline. The build receipt reported success at `complete` in 1,769 seconds.

The [encrypted evidence artifact](https://github.com/patrikkarlsson72/psub/actions/runs/50896971070/artifacts/17482166829) matched the published archive digest and decrypted locally to the approved request. All 48 release members matched their recorded SHA-256 values, and the 12 external payload names matched PSUB3-C. Source signature and CRT checks passed. Minimum free space during the build was 72.88 GiB on the OS volume and 217.05 GiB on the work volume. The post-upload reserve step passed. Sphinx 8.2.3 generated HTML successfully. Pip changed from 26.2.2 to 26.3 in the documentation venv, and the rest of the resolved inventory matched. The initial local probe TLS failures and successful retries are recorded separately. [Windows probe results](PSUB4-B-WINDOWS-RESULTS.md#initial-tls-failure-and-retry)

| Retained item | SHA-256 |
|---|---|
| Downloaded Actions artifact | `76915b53edc24bc55d36f9454c325a6950b435dadb35180292c5efec900d1980` |
| Candidate ZIP | `e6fe5b87b53e3e60c628e175268c8ddbc7dc4bafb2ecbd32e6d6cd88599a1ef9` |
| Candidate Windows bundle | `b9b34aa32025ef9aaf8b7a6062c729233b40a6bf495d8f3d17628177c0c6bf67` |
| Private upgrade evidence ZIP | `e4d2c38d855a650d21fe40727845e32e8df2849ca7e9574a15de855f74fa2870` |

The exact candidate upgraded the Authenticode-verified Python.org 3.13.17 x64 bundle in place on an offline disposable Windows overlay. Burn recorded `MajorUpgrade` and the installed MSI names and versions matched PSUB3-C. The upgraded runtime reported 3.13.18 AMD64 with 64-bit pointers. Offline reinstall of the target's bundled pip 26.2.2 wheel and `pip check` passed. Both installed app-local CRT DLLs reported `14.52.37029.0` and matched the PSUB3-C SHA-256 pins. Predecessor install, upgrade and uninstall each exited 0. Uninstall removed the interpreter, CRT DLLs and Python registrations. The reference guest definition and backing disk metadata matched the preflight records. Raw evidence stays in private local storage. [PSUB3-C CRT pins](PSUB3-C-SENTINEL.md#approved-focused-upgrade-result)

The operator catalog binds the approved run and exact bootstrap manifest digest to 3.13.18. Provisioning reuses the qualification path's fresh NuGet extraction. Local CLI and GUI admission and earlier target approvals retain their existing scope. The dedicated qualification switch was disabled after the run. [Operator guide](../RELEASE-OPERATOR-GUIDE.md#build-a-qualified-cpython-version)

## Qualification run procedure

1. Review the [bootstrap provenance](PSUB4-B-BOOTSTRAP-REVIEW.md) and [Windows probe results](PSUB4-B-WINDOWS-RESULTS.md). Carry forward the verified NuGet package, executable and DLL digests in the [candidate pins](../provisioning/bootstrap-3.14.11-candidate.json), file SHA-256 `5d895c38204699334eada52bb9fa8f01f3fca7ca53f151fb21fe6cda345c2243`. Both probe routes matched PSUB2-D for all 31 shared packages. Compare full HTML dependency resolution during qualification, including the three packages added by the HTML stage.
2. Use **PSUB4 bootstrap qualification** on protected `main` when separately authorized. Select the target and approval mode. This record covers 3.13.18, and 3.12.16 has its own qualification procedure. The repository variable `PSUB4_ENABLE_BOOTSTRAP_QUALIFICATION` must be `true` for the authorized run. Reset it afterward. The workflow reuses the existing `psub3-build` and `psub3-build-solo` approval environments and the Windows evidence recipient configured for PSUB3. [Qualification workflow](../.github/workflows/psub4-bootstrap-qualification.yml) · [3.12.16 qualification](PSUB4-B-312-HOSTED-QUALIFICATION.md)
3. Review the immutable `psub4-bootstrap-qualification-request-<run-id>-1` artifact before approving. It records the commit, target SHA-256 and signer, runner, base manifest and candidate manifest digests, NuGet package and runtime digests, SDK, CRT, disk limits, recipient and attempt. The approval comment must bind the exact request. Independent review is the default. Solo requires explicit authorization and the named operator. Use a fresh dispatch for an authorized retry.
4. The qualification job validates the same request before provisioning. Provisioning uses the existing toolchain manifest with the reviewed bootstrap candidate pins and extracts the verified NuGet package into a fresh workspace. Installed and runner-cache interpreters are outside this route. The PowerShell engine accepts the exact pair through a bound request from either enabled hosted workflow. The shared CLI/GUI policy and 3.14.10 manifest keep their existing scope.

The initial disposable VM attempts stopped at HTTPS certificate validation for both routes. The approved retries passed after ordinary Windows TLS requests succeeded, with certificate and hostname verification still enabled. This implementation preserves the default TLS check and carries forward those Windows results. [Initial failure and retry evidence](PSUB4-B-WINDOWS-RESULTS.md#initial-tls-failure-and-retry)

## Acceptance evidence

| Check | Expected evidence |
|---|---|
| Inputs and tooling | The producing receipt identifies 3.14.11 x64 from the pinned NuGet package. The 3.13.18 XZ archive SHA-256 and OpenPGP signer, SDK `10.0.26100.0`, and app-local CRT `14.52.37029.0` match the reviewed PSUB3-C inputs. Record the actual runner image and MSVC version. |
| TLS preflight | The fresh bootstrap venv completes verified HTTPS before installing documentation dependencies. For a certificate-chain error, retain encrypted diagnostics and inspect the runner's default Windows trust store and Schannel result. |
| Capacity | Distinct OS and work volumes. OS/work minimums are 10/12 GiB before provisioning, 5/10 GiB before compilation and 2/4 GiB reserved through build, packaging, encryption and upload. |
| Build and documentation | CLI exit 0 and matching `success` receipt at `complete`. Compare dependency acquisition, venv versions and inventory, generated HTML, package identities, 48 collected artifacts and 12 external payloads with the retained record. Check both CRT DLLs in `exe.msi` and update the evidence comparison for any material differences. |
| Evidence handoff | Retrieve `psub4-bootstrap-qualification-<run-id>-1`, which contains `windows-build.zip.gpg`. Verify the run and attempt, artifact ID, archive digest, local decryption, embedded request and release ZIP and member hashes. Check post-upload disk reserves. |
| Focused upgrade | Use the same candidate in a disposable Windows guest. Verify and install the signed 3.13.17 predecessor, upgrade in place, confirm x64 runtime, offline pip and both installed CRT SHA-256 values, then uninstall. Reuse the retained installer matrix for unaffected behavior. |

A later catalog change requires review of the exact producing run, bootstrap route, manifest digest, installer evidence and any material changes.
