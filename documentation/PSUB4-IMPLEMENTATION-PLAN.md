# PSUB4 implementation plan

PSUB4-A is merged. PSUB4-B is closed. PSUB4-C is planned, and PSUB4-D through F remain draft. Qualify new bootstrap and target pairs explicitly. Add independent team operation before granting access to private promotion, signing or customer delivery.

## Starting point

PSUB3 is closed with limitations. The approved PSUB3-C run built standard CPython 3.13.18 x64 with the CPython 3.14.10 x64 NuGet bootstrap. It verified encrypted retrieval, disk reserves and the focused in-place upgrade from signed 3.13.17, including the installed CRT hashes and uninstall. Use the approved PSUB0–PSUB2 records for the existing installer matrix and the PSUB3-C record for hosted qualification. Preserve the current Windows CLI and provisioning checks. [PSUB3 closeout](PSUB3-IMPLEMENTATION-PLAN.md#psub3-closeout) · [PSUB3-C results](PSUB3-C-SENTINEL.md) · [PSUB2-E approval](PSUB2-E-FINAL-REVIEW.md)

## A. Simple version selection

The [PSUB4 build workflow](../.github/workflows/psub4-build.yml) and [reviewed target catalog](../.github/psub/build-targets.json) cover standard 3.11.18, 3.12.16 and 3.13.18 x64. The catalog binds each entry to its PSUB4-B qualification evidence. The workflow reuses the existing Windows enable variable and build approval environments. Independent review is the default, with an explicit Solo choice for individually authorized builds. The [operator guide](../RELEASE-OPERATOR-GUIDE.md#build-a-qualified-cpython-version) describes dispatch and encrypted evidence retrieval.

Expose one version field in a manual dispatch on protected `main`. The operator enters an exact final version, such as `3.13.18`. Resolve it against one reviewed, version-controlled catalog before scheduling Windows work or requesting approval. Reject unknown, disabled and unqualified entries. Keep standard x64 fixed for the initial scope. Show the resolved target, runner, source and bootstrap in the build request so the operator does not have to supply download URLs, hashes or toolchain arguments.

| Target | Proposed starting eligibility |
|---|---|
| Standard CPython 3.13.18 x64 | First selectable entry, based on PSUB3-C. |
| Standard CPython 3.12.16 x64 | Selectable based on PSUB4-B and retained PSUB2 installer and engine evidence. |
| Standard CPython 3.11.18 x64 | Selectable based on run 51064589136 and its clean install and focused 3.11.9 upgrade evidence. |

Each entry identifies the exact target and architecture, official source archive and independently sourced SHA-256, expected signature provenance, exact bootstrap and manifest digest, runner and disk limits, and target-specific SDK and CRT policy. Link the qualification evidence for the entry. New patch versions get reviewed entries and their own immutable requests. The existing PowerShell CLI runs with the resolved values. Keep the 3.13.18 app-local CRT checks and pre-build disk gates in that path. [Release runbook](release_runbook.md) · [Bootstrap policy](setup_bootstrap_python.md)

Acceptance requires local checks that an approved version resolves to the recorded inputs and that an unsupported selection or changed catalog entry cannot reuse an approval. Review the resolved 3.13.18 entry against the retained run. Schedule a new hosted build only when needed to qualify a material change and separately authorized.

## B. Bootstrap qualification

PSUB4-B closed with PR #26 merged to `main` at `790a624`. The catalog enables standard 3.11.18, 3.12.16 and 3.13.18 x64 with the pinned 3.14.11 x64 NuGet bootstrap. The operator catalog binds those pairs to runs 51064589136, 50913298772 and 50896971070, respectively. All three passed focused upgrade checks, and 3.11.18 also passed a clean offline installation. Local CLI and GUI policy and earlier target approvals retain their scope. [Merged PR #26](https://github.com/patrikkarlsson72/psub/pull/26) · [Bootstrap review](PSUB4-B-BOOTSTRAP-REVIEW.md) · [Approved hosted result](PSUB4-B-HOSTED-QUALIFICATION.md#approved-hosted-result) · [3.12.16 qualification](PSUB4-B-312-HOSTED-QUALIFICATION.md) · [3.11.18 qualification](PSUB4-B-311-HOSTED-QUALIFICATION.md)

Propose qualification per target, architecture and build mode. Start with existing discovery, helper, venv, pip, TLS and documentation probes. Use an end-to-end build and focused installer checks only where the bootstrap or dependency changes affect an enabled pair. Compare to the approved Build Evidence and record the reason for each new check. Enabling a new pair requires reviewed pins and a qualification record. Keep the prior entry available only while it remains acceptable under the reviewed security policy.

## C. Team operation and synthetic reliability

Live independent team validation is pending until separate build and release reviewers are available. The read-only walkthrough uses retained evidence and can proceed in the meantime.

### Read-only colleague walkthrough

Send one message with the operator guide link, the retained synthetic run, and the task to find its status and match the promoted fixture SHA-256. Use [Solo pilot 50769023679](https://github.com/patrikkarlsson72/psub/actions/runs/50769023679) for the screen flow and artifact checks. For Windows evidence use [3.11.18 run 51064589136](PSUB4-B-311-HOSTED-QUALIFICATION.md#hosted-result). The colleague locates the artifact and compares the outer archive digest. The existing authorized recipient demonstrates local decryption and the inner candidate digest check. If Actions retention has expired, use the retained verified copy or its recorded digests. Give the colleague a run link and artifact IDs up front. [Read-only walkthrough](../RELEASE-OPERATOR-GUIDE.md#onboard-a-colleague)

### Prerequisites for an independent pilot

The settings check at PSUB4-B closeout found `psub3-build` without protection rules, no `psub3-release`, and an active PR rule on `main` requiring zero approving reviews. Before scheduling a pilot or granting collaborator write access, the owner reviews the PR approval policy and verifies the applied rules. The owner assigns three separate GitHub accounts and verifies both independent environments have the named reviewer, prevention of self-review, administrator bypass disabled and deployments restricted to `main`. Keep the existing Solo path for separately authorized builds. GitHub requires repository write access for manual dispatch. The read-only walkthrough can proceed while these settings await separate authorization. [GitHub environment settings](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments) · [GitHub manual dispatch](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow)

| Role | One action during the authorized pilot |
|---|---|
| Colleague as dispatcher | Run **PSUB3-B preflight** on protected `main` with `synthetic` and **Independent**, then share the single run link. |
| Build reviewer | Open **Build approval**, verify the unmodified request and its SHA-256, then approve only `psub3-build` with the exact request-bound comment. |
| Release reviewer | Open **Release approval**, verify the request, successful receipt, run and attempt, exact candidate ID, fixture and ciphertext SHA-256 values, and destination. Approve only `psub3-release` with its exact request-bound comment. |

Use the [dispatch instructions](../RELEASE-OPERATOR-GUIDE.md#dispatch-approve-and-monitor) and [promotion instructions](../RELEASE-OPERATOR-GUIDE.md#approve-and-verify-synthetic-promotion) as the screen-by-screen guide. Pause on a rejected or missing review, a failed step, an expired artifact or any identity or digest mismatch. Record the safe failing stage. Any replacement run needs separate authorization and fresh approvals.

### Synthetic reliability and acceptance

Reuse the successful Solo pilot and the retained local checks for approval comments, immutable requests, promotion integrity and operation-specific GnuPG diagnostics. Run 50824965110 failed at approval comment binding. Run 50825752907 passed approval and failed during synthetic evidence generation. The failing operation remains unknown. Review the diagnostics merged in PR #16 first. Combine hosted reliability and the independent walkthrough in one separately authorized synthetic run. A failed run records the operation named by the safe diagnostic and leaves reliability open. [PSUB3-D evidence](../RELEASE-OPERATOR-GUIDE.md#psub3-d-operator-validation-record) · [Diagnostic change](https://github.com/patrikkarlsson72/psub/pull/16)

- **Independent approvals.** Record the three distinct accounts, protected ref, commit, run and attempt 1, both environment decisions and immutable request IDs and digests.
- **Reliable synthetic promotion.** Record the candidate and promoted artifact IDs, candidate ciphertext digest, and matching approved, candidate and promoted fixture ZIP digests. Require a successful round trip and promotion with the exact approved destination.
- **Five minutes of active operator effort.** Time the colleague’s dispatch, status lookup, artifact retrieval and checksum verification, including the retained Windows evidence walkthrough. Log time spent by the authorized recipient on decryption separately and include it in the walkthrough total. Exclude runner and reviewer waiting. Record where extra help was needed and keep the handoff to the run link, artifact IDs, result and elapsed active time.

The first-pass deliverable is the walkthrough and checklist. Repository settings, the timed exercise and hosted validation require their own authorization.

## D. Private artifact storage

Choose a private durable store with a versioned or immutable object identity, retention and deletion controls, access logs, and tested recovery. Separate internal qualification evidence, unsigned candidates, signed candidates and approved customer artifacts by access policy. Keep Actions staging encrypted for real artifacts. Keep raw logs, keys and decrypted evidence in their authorized locations.

In the design review, compare managed private object storage options against access control, lifecycle rules, egress, storage cost and operational ownership. A promotion identity should be short-lived and scoped to the approved repository, workflow, protected branch and destination. Prefer workload identity where the chosen service supports it. The build job needs no signing or customer-delivery access.

Before any real artifact enters the store, demonstrate a private synthetic transfer, read-back SHA-256 verification, rejection of a destination with different bytes, restricted retrieval and audit logging. Define idempotency as the same object identity and digest. Record run, attempt, commit, receipt, artifact ID, object version, digest and approval record together. [Release record template](release_record_template.md)

## E. Signing and release approval

Select a code-signing and timestamping approach with a managed signing service or protected hardware-backed key. Agree on signer ownership, authorized operators, approved inputs, access logging, rotation and compromise response before acquiring credentials. Scope signing to the reviewed candidate digest and package inventory, with an explicit authorization for the signing job. Define which bundle and component files require signing and how to verify the final installation chain.

Record unsigned and signed digests separately. Verify Authenticode signer identity and timestamp, inspect the signed payload inventory and run the focused installer lifecycle checks warranted by the signed output. The release reviewer approves the final signed digest and its exact delivery destination. Signing and private staging remain internal until that release approval.

## F. Commercial distribution

Agree on the first customer artifact contract before choosing delivery infrastructure. Define the supported Windows versions and architectures, installer identity, upgrade and rollback policy, offline and enterprise requirements, support lifetime, release cadence and entitlement model. Scope a standalone MSI separately if customers need it. Review CPython and third-party licenses, required notices, Microsoft runtime redistribution rights, branding and trademarks before approving distribution. [PSUB3 distribution design notes](PSUB3-IMPLEMENTATION-PLAN.md#psub4--private-commercial-artifact-distribution)

Plan authenticated downloads with entitlement expiry and revocation. Deliver the signed installer, SHA-256, release notes, support information and the agreed provenance and component inventory. Define owners for vulnerability notices, artifact withdrawal, rollback and customer support. Validate access for entitled and unentitled test identities using a synthetic file before approving the first customer release.

## Review decisions

Agree on the team roles and PR review policy before enabling independent operation. Select storage and signing services only after reviewing their access and cost model. Approve the customer artifact contract and delivery controls before any commercial publication. The later draft steps authorize planning only.
