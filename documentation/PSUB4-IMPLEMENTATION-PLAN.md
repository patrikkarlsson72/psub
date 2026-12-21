# PSUB4 implementation plan

PSUB4-A is implemented for review. The later steps remain draft. Qualify new bootstrap and target pairs explicitly. Add independent team operation before granting access to private promotion, signing or customer delivery.

## Starting point

PSUB3 is closed with limitations. The approved PSUB3-C run built standard CPython 3.13.18 x64 with the CPython 3.14.10 x64 NuGet bootstrap. It verified encrypted retrieval, disk reserves and the focused in-place upgrade from signed 3.13.17, including the installed CRT hashes and uninstall. Use the approved PSUB0–PSUB2 records for the existing installer matrix and the PSUB3-C record for hosted qualification. Preserve the current Windows CLI and provisioning checks. [PSUB3 closeout](PSUB3-IMPLEMENTATION-PLAN.md#psub3-closeout) · [PSUB3-C results](PSUB3-C-SENTINEL.md) · [PSUB2-E approval](PSUB2-E-FINAL-REVIEW.md)

## A. Simple version selection

The [PSUB4 build workflow](../.github/workflows/psub4-build.yml) and [reviewed target catalog](../.github/psub/build-targets.json) implement this scope for standard 3.13.18 x64. The catalog matches the retained PSUB3-C qualification inputs, including the provisioning manifest from the producing commit. The workflow reuses the existing Windows enable variable and build approval environments. Independent review is the default, with an explicit Solo choice for individually authorized builds. The [operator guide](../RELEASE-OPERATOR-GUIDE.md#build-a-qualified-cpython-version) describes dispatch and encrypted evidence retrieval.

Expose one version field in a manual dispatch on protected `main`. The operator enters an exact final version, such as `3.13.18`. Resolve it against one reviewed, version-controlled catalog before scheduling Windows work or requesting approval. Reject unknown, disabled and unqualified entries. Keep standard x64 fixed for the initial scope. Show the resolved target, runner, source and bootstrap in the build request so the operator does not have to supply download URLs, hashes or toolchain arguments.

| Target | Proposed starting eligibility |
|---|---|
| Standard CPython 3.13.18 x64 | First selectable entry, based on PSUB3-C. |
| Standard CPython 3.12.16 x64 | Next candidate. Reuse PSUB2 installer and engine evidence, then review the hosted differences before enabling it. |
| CPython 3.11.18 | Keep its existing manual qualification scope. Hosted eligibility requires separate evidence. |

Each entry identifies the exact target and architecture, official source archive and independently sourced SHA-256, expected signature provenance, exact bootstrap and manifest digest, runner and disk limits, and target-specific SDK and CRT policy. Link the qualification evidence for the entry. New patch versions get reviewed entries and their own immutable requests. The existing PowerShell CLI runs with the resolved values. Keep the 3.13.18 app-local CRT checks and pre-build disk gates in that path. [Release runbook](release_runbook.md) · [Bootstrap policy](setup_bootstrap_python.md)

Acceptance requires local checks that an approved version resolves to the recorded inputs and that an unsupported selection or changed catalog entry cannot reuse an approval. Review the resolved 3.13.18 entry against the retained run. Schedule a new hosted build only when needed to qualify a material change and separately authorized.

## B. Bootstrap qualification

The [3.14.11 bootstrap review](PSUB4-B-BOOTSTRAP-REVIEW.md) records successful local signature verification and the candidate pins. Both official routes passed the approved [native Windows compatibility probes](PSUB4-B-WINDOWS-RESULTS.md). The [candidate-only qualification workflow](../.github/workflows/psub4-bootstrap-qualification.yml) implements the [hosted qualification plan](PSUB4-B-HOSTED-QUALIFICATION.md) and awaits a separately authorized dispatch.

Keep the approved CPython 3.14.10 x64 bootstrap for the initial hosted entry. Track the 3.14.11 bootstrap security review as an open decision. Review official release notes, advisories and distribution provenance, then consider exact interpreter identity, executable and package SHA-256, publisher verification, and the hosted package and local installation routes separately. [Open 3.14.11 follow-up](PSUB3-C-SENTINEL.md#separate-cpython-31411-bootstrap-security-follow-up)

Propose qualification per target, architecture and build mode. Start with existing discovery, helper, venv, pip, TLS and documentation probes. Use an end-to-end build and focused installer checks only where the bootstrap or dependency changes affect an enabled pair. Compare to the approved Build Evidence and record the reason for each new check. Enabling a new pair requires reviewed pins and a qualification record. Keep the prior entry available only while it remains acceptable under the reviewed security policy.

## C. Team operation and synthetic reliability

- **Synthetic reliability.** The earlier Solo pilot passed both approvals and promotion. The later exact approval passed on run 50825752907, then the synthetic encryption round trip failed before candidate upload. The cause remains unknown. Review the fixed diagnostics merged in PR #16 and use targeted local evidence first. Any later hosted validation must be explicitly authorized and use synthetic bytes. Record the operation-specific failure or demonstrate matching fixture and ciphertext digests through both gates. [PSUB3-D record](../RELEASE-OPERATOR-GUIDE.md#psub3-d-operator-validation-record)
- **Independent team validation.** Assign separate accounts for the dispatcher, build reviewer and release reviewer. Use individual GitHub accounts and credentials. Give trusted dispatchers write access and scope reviewers to the appropriate protected-main environments. Verify self-review prevention, disabled bypass, and reviewed workflow and catalog changes before team rollout. The last review found a PR requirement on `main` with zero required approving reviews. Agree on and verify the team PR review policy before giving additional operator write access. [Operator onboarding](../RELEASE-OPERATOR-GUIDE.md#onboard-a-colleague)

Keep separate, request-bound build and release decisions. Bind the release review to one producing run and attempt, exact artifact ID and digest, and destination. Treat a rejected, substituted or expired candidate as ineligible. Use retained Windows evidence for retrieval and local decryption with its authorized recipient. Record independent synthetic promotion and a colleague's active dispatch, monitoring and verification time against the five-minute target, excluding build and reviewer wait.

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

Review the initial version selection and catalog. Resolve the 3.14.11 security follow-up and agree on the team roles before enabling independent operation. Select storage and signing services only after reviewing their access and cost model. Approve the customer artifact contract and delivery controls before any commercial publication. The later draft steps authorize planning only.
