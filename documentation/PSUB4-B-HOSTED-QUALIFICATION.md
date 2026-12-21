# PSUB4-B hosted qualification plan

The proposed run qualifies standard CPython 3.13.18 x64 with the official CPython 3.14.11 x64 NuGet bootstrap on `windows-2022`. The current operator build continues to resolve 3.13.18 to the approved 3.14.10 bootstrap. Use the existing [PSUB3-C run 50810109686](PSUB3-C-SENTINEL.md#approved-hosted-result) as the hosted baseline and [PSUB2-D](PSUB2-D-RESULTS.md) for the Windows build and installer comparison.

## Before requesting a dispatch

1. Review the [bootstrap provenance](PSUB4-B-BOOTSTRAP-REVIEW.md) and [Windows probe results](PSUB4-B-WINDOWS-RESULTS.md). Carry forward the verified NuGet package, executable and DLL digests in the [candidate pins](../provisioning/bootstrap-3.14.11-candidate.json), file SHA-256 `5d895c38204699334eada52bb9fa8f01f3fca7ca53f151fb21fe6cda345c2243`. Both probe routes matched PSUB2-D for all 31 shared packages. Compare full HTML dependency resolution during qualification, including the three packages added by the HTML stage.
2. Use **PSUB4 bootstrap qualification** on protected `main` when separately authorized. Its only dispatch input is approval mode. The repository variable `PSUB4_ENABLE_BOOTSTRAP_QUALIFICATION` must be `true` for the authorized run. Reset it afterward. The workflow reuses the existing `psub3-build` and `psub3-build-solo` approval environments and the Windows evidence recipient configured for PSUB3. [Qualification workflow](../.github/workflows/psub4-bootstrap-qualification.yml)
3. Review the immutable `psub4-bootstrap-qualification-request-<run-id>-1` artifact before approving. It records the commit, target SHA-256 and signer, runner, base manifest and candidate manifest digests, NuGet package and runtime digests, SDK, CRT, disk limits, recipient and attempt. The approval comment must bind the exact request. Independent review is the default. Solo requires explicit authorization and the named operator. Use a fresh dispatch for an authorized retry.
4. The qualification job validates the same request before provisioning. Provisioning uses the existing toolchain manifest with the reviewed bootstrap candidate pins and extracts the verified NuGet package into a fresh workspace. Installed and runner-cache interpreters are outside this route. The PowerShell engine accepts the exact candidate pair only with the request bound to the approved hosted invocation. The operator catalog, shared CLI/GUI policy and 3.14.10 manifest keep their existing scope.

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

Review the candidate result separately from the authorized build. Keep the existing approvals and catalog active while the new evidence is reviewed. A later catalog change requires review of the exact producing run, bootstrap route, manifest digest, installer evidence and any material changes.
