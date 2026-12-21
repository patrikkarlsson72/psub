# PSUB3-B — Preflight and workflow foundations

The [PSUB3 plan](PSUB3-IMPLEMENTATION-PLAN.md) is the approval baseline. This change adds a manual workflow to the public PSUB repository and local synthetic tests. Repository settings, GitHub-hosted dispatches, runner measurements, and installer qualification are pending authorization. The workflow never invokes the CPython build engine. The Windows profile calls the existing provisioning script, including its small ARM64EC toolchain probe. [Provisioning instructions](../provisioning/README.md)

## Local implementation approval

Themis independently reviewed `75bb391`. The review accepted the explicit solo operator check, the independent reviewer path, and the binding of each review comment to the immutable request ID and digest. The review also accepted the synthetic encryption test and the Windows path that uploads only encrypted evidence.

Themis identified one issue before Windows verification. The Linux preparation job and the Windows approval check both hash the manifest's checked-out bytes, so converting LF to CRLF could invalidate a legitimate approval. Commit `8bac93b` pins LF for the manifest without changing its contents. The regression test checks out the manifest with `core.autocrlf=true`, verifies that the approved digest still matches, and confirms that a subsequent byte change fails verification. All 10 local PSUB3-B tests passed after the fix. [Line-ending rule](../.gitattributes) · [Regression test](../tests/test_psub3_preflight.py)

The local implementation is approved. Hosted verification remains pending, including native GitHub environment reviews, Windows runner capacity and provisioning, and encrypted evidence retrieval from a hosted run. The approval covers local workflow foundations. The pilot and any CPython compilation require separate authorization.

## Hosted synthetic solo pilot

The approved synthetic solo pilot ran on protected `main` at `86fc95d`, which includes the artifact extraction fix from PR #5. GitHub recorded separate manual approvals for `psub3-build-solo` and `psub3-release-solo`, each with the exact request ID and SHA-256 in the approval comment. All four jobs passed. The downloaded promoted fixture ZIP matched the candidate byte for byte, and both its digest and the encrypted fixture digest matched the approved release request. This verifies the hosted synthetic handoff and promotion. Windows provisioning and disk capacity are tracked separately. [Artifact extraction fix](https://github.com/patrikkarlsson72/psub/pull/5) · [Approved synthetic run](https://github.com/patrikkarlsson72/psub/actions/runs/50769023679)

## First hosted Windows preflight

The `windows-2022` job passed the bound solo approval check and then failed in **Measure and provision Windows**. The public log reported a generic failure and the upload step found no encrypted evidence file. The failing operation, provisioning outcome, and per-volume disk headroom could not be established. Hosted encrypted evidence retrieval remains unverified. The private key stayed local, the Windows preflight switch was set back to `false`, and the run did not compile CPython. [Windows preflight run](https://github.com/patrikkarlsson72/psub/actions/runs/50770334946)

The wrapper previously tried to create its workspace at the drive root. It now uses GitHub's runner temp directory directly and tests encryption before provisioning. Public messages identify the failed stage and can report the numeric provisioner exit code. Detailed provisioning errors and raw logs go into the encrypted evidence bundle. If no encrypted evidence artifact is uploaded, the workflow reports that explicitly in the run summary and fails. The original run did not retain enough evidence to identify its exact failure, so this correction still needs a hosted retry under separate authorization.

The first retry passed the bound approval and created the runner workspace, then failed during recipient setup before provisioning. The exact approved public key parsed locally and matched the approved fingerprint. The wrapper now starts GnuPG inside its isolated keyring directory, avoiding dependence on how Git for Windows' GnuPG interprets an absolute Windows home path. Fixed diagnostics distinguish executable startup, public-key inspection, fingerprint validation, and import. The hosted result does not establish which of those operations failed. [Windows retry](https://github.com/patrikkarlsson72/psub/actions/runs/50772574704)

## Review the repository settings

Before any separately authorized pilot, put the reviewed workflow on protected `main` through the usual review process. Protect workflow and provisioning changes with review and restrict environment deployment branches to `main`. Use required reviewers and disable administrator bypass for each configured environment.

| Mode | Environment names | Reviewer policy |
|---|---|---|
| Independent | `psub3-build` and `psub3-release` | Select independent reviewers and enable GitHub's prevention of self-review. The code also rejects the dispatcher at either gate and the build reviewer at the release gate. |
| Explicitly authorized solo pilot | `psub3-build-solo` and `psub3-release-solo` | Assign the named pilot operator as the required reviewer. Allow self-review only in these two environments. Set repository variable `PSUB3_SOLO_OPERATOR` to that exact operator's GitHub login for the approved pilot and clear it afterward. The operator must explicitly choose `solo` on dispatch. |

The default mode is `independent`. Each gate requires a separate GitHub environment review. A preparation job records the reviewed values and SHA-256 in the run summary and uploads the request under an immutable artifact ID. Copy its exact `approve <request-id> <sha256>` comment into **Approve and deploy**. The gated job downloads by ID and verifies the request bytes, current run context, and recorded GitHub review. The job fails closed if an environment has no matching approval. Use a fresh dispatch for retries because GitHub's review history is scoped to the run. [GitHub environments](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments) · [GitHub review history](https://docs.github.com/en/rest/actions/workflow-runs#get-the-review-history-for-a-workflow-run)

## Pilot profiles

- **Synthetic** is the default profile and uses Linux runners. It creates a fixture ZIP and success receipt, performs an encrypted round trip with separate throwaway sender and recipient keyrings, and uploads synthetic material. After the second approval, the workflow retrieves that exact artifact, validates its receipt and digests, and stores the approved synthetic ZIP as a test artifact. The throwaway decryption key is discarded after the round trip. The retained encrypted fixture tests transfer integrity.
- **Windows preflight** only becomes eligible when `PSUB3_ENABLE_WINDOWS_PREFLIGHT` is set to `true` after separate authorization. Store the operator's ASCII-armored OpenPGP **public** key in the Actions repository secret `PSUB3_RECIPIENT_PUBLIC_KEY` so GitHub masks its value in step logs. The previous repository variable with the same name is no longer read. Set repository variable `PSUB3_RECIPIENT_FINGERPRINT` to the uppercase full primary-key fingerprint. Keep the private key with the operator outside GitHub. The build request binds the fingerprint and public-key bytes. The runner must have Python 3.11 or newer and GnuPG for orchestration. Neither replaces the pinned CPython bootstrap in the provisioning manifest. The wrapper captures provisioning logs locally, samples free space by volume, repeats provisioning once after installing tools, and encrypts the logs and evidence before upload. A restart request fails the attempt. The Windows profile ends at evidence handoff.

After an authorized Windows preflight, download its encrypted bundle from the run, decrypt it locally with the matching key, and review `disk-and-image.json` alongside provisioning evidence. Compare starting, minimum, and post-provisioning free space by volume and document the proposed sentinel thresholds and reserve before seeking build approval. Review the public workflow output separately for unintended disclosure. Keep approved PSUB0–PSUB2 records as the reference and use the existing PSUB3-C scope for any later CPython build.

## Local verification

From the repository root, run `python3 -B -m unittest discover -s tests -p test_psub3_preflight.py -v` with Python 3.11 or newer and GnuPG. Run `actionlint` to verify the workflow definition. The local fixtures cover approval identity and request binding, stale attempts, artifact integrity, encrypted retrieval and disk sampling with a simulated provisioning child. Native GitHub gate behavior and actual Windows capacity remain pending the separately authorized pilot.
