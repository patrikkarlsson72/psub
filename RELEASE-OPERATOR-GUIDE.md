# PSUB release operator guide

Use the [PSUB Actions workflow](https://github.com/patrikkarlsson72/psub/actions/workflows/psub3-preflight.yml) for manually authorized qualification on protected `main`. PSUB3 can promote a synthetic fixture within Actions. The Windows profiles hand off encrypted qualification evidence. Private commercial storage, signing and customer distribution are PSUB4 work. [PSUB3 implementation plan](documentation/PSUB3-IMPLEMENTATION-PLAN.md)

## Before dispatch

Have the authorization, reviewed commit, profile and reviewer assignments ready. Use a GitHub account with write access for dispatch and sign in to download artifacts. For local verification, use a private directory and an authenticated GitHub CLI, a SHA-256 tool, a ZIP tool and GnuPG for Windows evidence. Treat Actions logs, summaries and artifacts as public data.

| Profile | Use | Approval gates |
|---|---|---|
| `synthetic` | Linux fixture, encryption round trip and synthetic promotion | Build and then release |
| `windows-preflight` | `windows-2022` provisioning, discovery and disk measurements | Build |
| `windows-sentinel` | `windows-2022` CPython 3.13.18 x64 qualification build with CPython 3.14.10 x64 bootstrap | Build |

- **Independent** is the default. The maintainer configures `psub3-build` and `psub3-release` with required reviewers, prevention of self-review, administrator bypass disabled and deployments restricted to protected `main`. Assign a dispatcher, a different build reviewer, and a release reviewer distinct from both.
- **Solo** is for a separately authorized pilot. Use only `psub3-build-solo` and `psub3-release-solo` with the named operator as required reviewer and self-review enabled in those environments. `PSUB3_SOLO_OPERATOR` must match that person's GitHub login. The operator must select `solo` explicitly and still approve each applicable gate separately. Clear the variable after the authorized pilot.
- **Windows setup** requires the recipient's ASCII-armored OpenPGP public key in the Actions repository secret `PSUB3_RECIPIENT_PUBLIC_KEY` and its full uppercase primary fingerprint in the repository variable `PSUB3_RECIPIENT_FINGERPRINT`. Verify that the recipient can decrypt with the matching local key. Keep the private key local. For a separately authorized Windows run, enable only the selected profile by setting its variable to `true`. Reset that variable to `false` once the run ends. [Settings and approval policy](documentation/PSUB3-B-PREFLIGHT.md#review-the-repository-settings)

| Windows profile | Enable variable |
|---|---|
| `windows-preflight` | `PSUB3_ENABLE_WINDOWS_PREFLIGHT` |
| `windows-sentinel` | `PSUB3_ENABLE_WINDOWS_SENTINEL` |

## Dispatch, approve and monitor

1. In **Actions → PSUB3-B preflight → Run workflow**, select branch `main`, the authorized profile and the approval mode. Confirm that there is no active PSUB3 run, then dispatch once. Open the new run and record its URL, run ID and commit. [GitHub manual workflow instructions](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow)
2. After `prepare-build` succeeds, open the run's **Build approval** summary and the environment's linked request artifact. Record the artifact ID and hash the downloaded `build.json` bytes before editing or formatting them. Compare the digest with the summary. Check the request ID, commit, run, attempt `1`, profile, operator, mode and environment. For Windows, also compare the target, runner, source URL and SHA-256, bootstrap, provisioning manifest digest, and recipient fingerprint and public-key digest with the approved inputs. For the sentinel, check the source signer, SDK, CRT pins and disk limits against the reviewed request and [sentinel configuration](.github/psub/sentinel.json).
3. If all fields match, the eligible reviewer opens **Review deployments**, selects the matching build environment, pastes the exact `approve <request-id> <sha256>` comment from that run, and clicks **Approve and deploy**. The build request ID ends in `-1-build`. Reject a mismatch and record the reason. The gated job checks the immutable request and GitHub's review history before doing work. [GitHub deployment review instructions](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/review-deployments)
4. Follow `build-preflight` from the run page. For live status in a terminal, use `gh run watch RUN_ID --repo patrikkarlsson72/psub --compact --exit-status`. A waiting approval or a queued runner needs time. Review the terminal conclusion, the failed stage if any, and the artifact upload status. Windows runs finish at evidence handoff with the release jobs skipped. A synthetic run pauses again for release review. [GitHub CLI run monitoring](https://cli.github.com/manual/gh_run_watch)

## Retrieve and verify encrypted Windows evidence

Use the artifact named `psub3-<profile>-<run-id>-1` from the selected run. Check its numeric ID, run, attempt in the name, expiration and GitHub archive digest. Successful Windows evidence is configured for 30-day retention and encrypted failure diagnostics for 14 days, subject to repository settings. [GitHub artifact metadata and download API](https://docs.github.com/en/rest/actions/artifacts)

The following POSIX shell commands list artifacts and download the exact ZIP bytes by ID. Start in a private local directory. Replace the three placeholders with the values from the run and its artifact entry, then run the second block only after confirming the list entry belongs to that run and attempt.

```sh
repo=patrikkarlsson72/psub
run=RUN_ID
profile=WINDOWS_PROFILE

gh api "repos/$repo/actions/runs/$run/artifacts" \
  --jq '.artifacts[] | [.id, .name, .expired, .digest] | @tsv'
```

```sh
artifact=ARTIFACT_ID
(
  set -eu
  umask 077
  path="repos/$repo/actions/artifacts/$artifact"
  expected_name="psub3-$profile-$run-1"
  metadata=$(gh api "$path" --jq '[.workflow_run.id, .name, .expired] | join(" ")')
  test "$metadata" = "$run $expected_name false"
  digest=$(gh api "$path" --jq '.digest | select(startswith("sha256:"))')
  test "${#digest}" -eq 71
  gh api "$path/zip" > actions.zip
  printf '%s  actions.zip\n' "${digest#sha256:}" | shasum -a 256 -c -
  test "$(unzip -Z1 actions.zip)" = "$profile.zip.gpg"
  unzip -p actions.zip "$profile.zip.gpg" > evidence.zip.gpg
  gpg --output evidence.zip --decrypt evidence.zip.gpg
  unzip -t evidence.zip
)
```

Use your local GnuPG keyring. Add `--homedir /path/to/local/keyring` after `gpg` if you use a dedicated keyring. Stop on any nonzero exit. The outer `actions.zip` digest verifies the downloaded bytes against GitHub's metadata. It is separate from the digest of the candidate ZIP inside the decrypted evidence.

1. Open `disk-and-image.json` from the decrypted ZIP. Compare its request with the approved `build.json` from the same attempt. Check run, commit, build ID, target, bootstrap and recipient. Require workflow success and evidence status `passed` to accept a result.
2. Check provisioning receipts under `provisioning/` for the expected toolchain, bootstrap provenance, discovery and package SHA-256 checks. Review the runner image, volume mapping, and free space at baseline, during provisioning and during any build. For the sentinel, compare each volume with the approved floors and reserves, and confirm the post-upload check passed in the job summary. [Disk thresholds](documentation/PSUB3-B-PREFLIGHT.md#psub3-c-disk-thresholds)
3. For a successful sentinel, check `logs/build.result.log` for the approved build ID, `success`, stage `complete` and exit code `0`. Extract the single ZIP under `candidate/` into the private directory and compute its SHA-256 with `shasum -a 256 CANDIDATE_ZIP`. Match it against `candidateZipSha256` in the disk report and `ArtifactValidation.zipSha256` in `build-evidence/build-metadata.json`. Check the 48-file inventory and 12 external payloads, Build Evidence source and commit, and the pinned CRT verification. Preserve the encrypted evidence, the reviewed request and the verification record.

Use the retained evidence from [approved Windows preflight 50788986774](documentation/PSUB3-B-PREFLIGHT.md#approved-windows-preflight) and [approved sentinel 50810109686](documentation/PSUB3-C-SENTINEL.md#approved-hosted-result) to rehearse retrieval and verification. Use locally retained copies after Actions retention expires. The sentinel record includes the already approved disposable-VM upgrade and installed CRT evidence. [PSUB2-E approval baseline](documentation/PSUB2-E-FINAL-REVIEW.md)

## Approve and verify synthetic promotion

1. After a successful synthetic build, open **Release approval** from `prepare-release`. Download the linked request artifact and hash the unmodified `release.json`. Check its digest against the summary. Verify the producing run and attempt, `buildId`, exact candidate artifact ID, successful receipt, fixture ZIP and ciphertext SHA-256 values, and destination `psub3-promoted-<run-id>-1`. The unexpired candidate is `psub3-synthetic-<run-id>-1` and contains `fixture.zip`, `receipt.json` and `qualification.zip.gpg`. Hash the two candidate payload files and compare the results with `zipSha256` and `cipherSha256` in the request.
2. The eligible release reviewer selects only the matching release environment in **Review deployments**, enters the exact comment for the new request ID ending in `-1-release`, and clicks **Approve and deploy**. The promotion job validates the review, candidate ID, successful receipt and digests before copying the fixture. The synthetic encryption round trip uses disposable keys. Verify its retained ciphertext by digest.
3. Confirm `promote-fixture` succeeded. Download the named destination artifact from the same run and hash the enclosed `fixture.zip`. Match that digest to the approved `zipSha256` and the candidate fixture digest. Record the candidate and promoted artifact IDs, both review records, and the result. [Approved synthetic solo pilot](documentation/PSUB3-B-PREFLIGHT.md#hosted-synthetic-solo-pilot)

## Stop conditions and recovery

| Condition | Operator action |
|---|---|
| Wrong ref, request, reviewer, comment or candidate | Reject the pending review or record the failed gate. Correct the inputs or reviewer setup. If authorized to continue, dispatch a fresh request and obtain new approvals. |
| Failure, cancellation or disk reserve breach | Record the terminal result and safe failing stage. Retrieve encrypted diagnostics when available and keep them private. Stop qualification for that attempt. |
| Missing encrypted evidence | Record that the result and disk headroom could not be verified. Report the failing stage and upload status from the run summary. |
| Expired artifact or digest mismatch | Stop promotion or qualification. Use a retained verified copy for evidence review only. If a replacement is required and authorized, use a fresh dispatch and fresh approvals. |

Use a fresh dispatch for an authorized retry. GitHub's **Re-run jobs** reuses the run's approval history, and this workflow accepts attempt 1 only. Keep keys, decrypted evidence, raw logs and real installer bytes out of GitHub comments and artifacts. The [release runbook](documentation/release_runbook.md) covers the separately authorized local build path.

## PSUB3-D operator validation record

The hosted synthetic pilot, Windows preflight and sentinel qualification are existing evidence. The independent colleague walkthrough remains pending. Before separately authorizing that walkthrough, confirm the independent environments and reviewer assignments are configured. Exercise manual dispatch, status tracking and independent synthetic promotion. Use retained Windows evidence to rehearse artifact retrieval, decryption and checksum verification without compiling CPython again.

Record the dispatcher, both reviewers, profile, run IDs and attempt, request and artifact IDs, verification outcome, and links to public-safe summaries and the private record. Measure active operator time for dispatch, finding status, retrieval, decryption and checksum verification. The target is at most five minutes of active effort, excluding build time and reviewer wait. Record recovery steps for a rejected or expired candidate. [PSUB3-D acceptance criteria](documentation/PSUB3-IMPLEMENTATION-PLAN.md#targeted-qualification-and-handoff)

The [CPython 3.14.11 bootstrap security review](documentation/PSUB3-C-SENTINEL.md#separate-cpython-31411-bootstrap-security-follow-up) remains open.
