# PSUB4-D commercial storage plan

## Authoritative scope

Private Amazon S3 Standard in Stockholm (`eu-north-1`) is reserved for future commercial distribution. PSUB remains open source in a public GitHub repository. Internal operators and colleagues build installers, obtain approvals, retrieve encrypted evidence and verify it locally using the GitHub Actions path, independently of AWS.

Commercial customers purchase and download prebuilt, verified and signed installers through a separate commercial channel. Purchase, entitlement and download require no GitHub Actions access. Customer publication requires a separately approved commercial release bound to the final signed digest and destination. [Authoritative architecture](../HANDOVER.md#authoritative-architecture) · [PSUB4 signing and distribution](PSUB4-IMPLEMENTATION-PLAN.md#e-signing-and-release-approval)

## Shelved synthetic pilot

[PR #28](https://github.com/patrikkarlsson72/psub/pull/28) added the pilot templates and provider comparison. [PR #29](https://github.com/patrikkarlsson72/psub/pull/29) added the separate protected Actions transfer of an independently promoted synthetic fixture into S3. The pilot would put AWS into internal operator acceptance if used to qualify that path. It remains shelved. Keep `PSUB4_D_ENABLE_STORAGE_PILOT` unset or disabled. Treat the [previous deployment sequence and cost comparison](https://github.com/patrikkarlsson72/psub/blob/01477ade34115d373a98a19fb281a3dd0aec72f2/documentation/PSUB4-D-STORAGE-PLAN.md) and [draft readiness PR #30](https://github.com/patrikkarlsson72/psub/pull/30) as historical records.

The previous read-only readiness check found no pilot stack or GitHub OIDC provider. It verified the existing USD 5 monthly AWS Budgets alert and active email contacts. Billing is separate from the internal build and retrieval path. The architecture decision does not authorize changes to that budget.

## Reusable controls for commercial design

| Component | Reuse after separate commercial review |
|---|---|
| [Storage and audit template](../infrastructure/psub4-d/pilot.yaml) | Private versioned buckets, Block Public Access, TLS, encryption, create-only writes, scoped roles and CloudTrail data events. Review commercial retention, recovery and access against the customer contract. |
| [Protected transfer workflow](../.github/workflows/psub4-d-storage-pilot.yml) and [transfer helper](../.github/psub/storage_pilot.py) | Immutable source and destination binding, scoped short-lived credentials for the publishing identity, checksum verification, exact version read-back and private transfer receipts. A conditional retry requires a matching verified receipt for that exact version. |
| [Regression evidence](../tests/test_psub4_storage_pilot.py) | Reuse the existing local test cases for approval binding, receipt persistence and fail-closed retries. The synthetic workflow accepts only its approved fixture. Commercial release inputs, signing, roles and entitlement policies need their own review. |

Keep signing keys, entitlement records, paid-download credentials and raw evidence private. A future delivery service should check purchase entitlement and revocation before issuing a short-lived download for the approved object version. Customers receive the signed installer, SHA-256, release notes and the agreed provenance and support information. Review release withdrawal, retention and audit requirements before commissioning commercial infrastructure. [S3 presigned downloads](https://docs.aws.amazon.com/AmazonS3/latest/userguide/using-presigned-url.html)
