# PSUB release operator guide

Use the [PSUB Actions workflow](https://github.com/patrikkarlsson72/psub/actions/workflows/psub3-preflight.yml) for manually authorized qualification on protected `main`. PSUB3 can promote a synthetic fixture within Actions. The Windows profiles hand off encrypted qualification evidence. Private commercial storage, signing and customer distribution are PSUB4 work. [PSUB3 implementation plan](documentation/PSUB3-IMPLEMENTATION-PLAN.md)

## Build a qualified CPython version

For an authorized build, open **Actions → PSUB4 build → Run workflow**, select protected `main`, and enter the exact final version. The catalog enables standard CPython 3.11.18, 3.12.16 and 3.13.18 x64 on `windows-2022` with the pinned CPython 3.14.11 x64 NuGet bootstrap. The maintainer enables `PSUB3_ENABLE_WINDOWS_SENTINEL` for the authorized run and configures the Windows recipient below. Reset the enable variable when the run ends. [Build target catalog](.github/psub/build-targets.json)

- **Independent** is the default. A reviewer other than the dispatcher approves in `psub3-build`.
- **Solo** requires individual authorization for the build. The maintainer sets `PSUB3_SOLO_OPERATOR` to the authorized operator's GitHub login. That operator explicitly selects `solo` and approves in `psub3-build-solo`. Configure that environment with the named operator as required reviewer, self-review enabled, administrator bypass disabled and deployments restricted to protected `main`. Clear `PSUB3_SOLO_OPERATOR` when the authorized build ends.

Open the **Build approval** summary and the linked `psub4-build-request-<run-id>-1` artifact. Hash the downloaded `build.json` and compare it with the summary. Check the approval mode and environment, version and build mode, runner, source SHA-256 and signer, bootstrap package, executable and DLL hashes, manifest digests, qualification run and profile digest where present, SDK, CRT pins, disk limits, recipient and catalog digest. The eligible reviewer selects the matching environment in **Review deployments** and pastes the exact `approve <request-id> <sha256>` comment. Use a fresh dispatch for an authorized retry. [3.11.18 qualification](documentation/PSUB4-B-311-HOSTED-QUALIFICATION.md#hosted-result) · [3.12.16 qualification](documentation/PSUB4-B-312-HOSTED-QUALIFICATION.md#hosted-result) · [3.13.18 qualification](documentation/PSUB4-B-HOSTED-QUALIFICATION.md#approved-hosted-result)

Follow `build-windows` and retrieve `psub4-build-<run-id>-1` using the evidence procedure below. It contains `windows-build.zip.gpg`. Accept the candidate after workflow success and the receipt, inventory, CRT and evidence checks described below. The operator workflow ends at encrypted evidence handoff.

## Before dispatch

Have the authorization, reviewed commit, profile and reviewer assignments ready. Use a GitHub account with write access for dispatch and sign in to download artifacts. For local verification, use a private directory and an authenticated GitHub CLI, a SHA-256 tool, a ZIP tool and GnuPG for Windows evidence. Treat Actions logs, summaries and artifacts as public data.

| Profile | Use | Approval gates |
|---|---|---|
| `synthetic` | Linux fixture, encryption round trip and synthetic promotion | Build and then release |
| `windows-preflight` | `windows-2022` provisioning, discovery and disk measurements | Build |

- **Independent** is the default. The maintainer configures `psub3-build` and `psub3-release` with required reviewers, prevention of self-review, administrator bypass disabled and deployments restricted to protected `main`. Assign a dispatcher, a different build reviewer, and a release reviewer distinct from both.
- **Solo** is for a separately authorized pilot. Use only `psub3-build-solo` and `psub3-release-solo` with the named operator as required reviewer and self-review enabled in those environments. `PSUB3_SOLO_OPERATOR` must match that person's GitHub login. The operator must select `solo` explicitly and still approve each applicable gate separately. Clear the variable after the authorized pilot.
- **Windows setup** requires the recipient's ASCII-armored OpenPGP public key in the Actions repository secret `PSUB3_RECIPIENT_PUBLIC_KEY` and its full uppercase primary fingerprint in the repository variable `PSUB3_RECIPIENT_FINGERPRINT`. Verify that the recipient can decrypt with the matching local key. Keep the private key local. For a separately authorized Windows run, enable only the selected profile by setting its variable to `true`. Reset that variable to `false` once the run ends. [Settings and approval policy](documentation/PSUB3-B-PREFLIGHT.md#review-the-repository-settings)

| Windows profile | Enable variable |
|---|---|
| `windows-preflight` | `PSUB3_ENABLE_WINDOWS_PREFLIGHT` |

## Onboard a colleague

Start with read-only access. Open [synthetic run 50769023679](https://github.com/patrikkarlsson72/psub/actions/runs/50769023679), find its conclusion, then download the candidate, promoted fixture and release request. Extract each artifact to its own directory. Hash each `fixture.zip` with `shasum -a 256 fixture.zip` and compare both values with `zipSha256` in `release.json`. [Candidate](https://github.com/patrikkarlsson72/psub/actions/runs/50769023679/artifacts/17424270742) · [Promoted fixture](https://github.com/patrikkarlsson72/psub/actions/runs/50769023679/artifacts/17424840674) · [Release request](https://github.com/patrikkarlsson72/psub/actions/runs/50769023679/artifacts/17423414980)

For Windows, use [run 51064589136 and its recorded digests](documentation/PSUB4-B-311-HOSTED-QUALIFICATION.md#hosted-result). The colleague locates the encrypted artifact and checks the outer archive digest. Its authorized recipient demonstrates local decryption and verifies the candidate ZIP digest. Use retained copies if the hosted artifacts have expired.

For an authorized live team pilot, follow the role and settings checklist first. [PSUB4-C plan](documentation/PSUB4-IMPLEMENTATION-PLAN.md#c-team-operation-and-synthetic-reliability)

1. Ask for the colleague's GitHub login. The colleague signs in with their own account and authenticates GitHub CLI locally if needed. Keep passwords, tokens, SSH keys and OpenPGP private keys with their owners.
2. A colleague observing a run or downloading retained artifacts can use their own signed-in account with read access to public PSUB. A colleague dispatching a workflow needs write access. For this personal-account repository, the owner invites an approved colleague under **Settings → Collaborators**, and the colleague accepts using their own account. A collaborator can write to the repository, so grant that role only to trusted operators who need it. Keep settings, rulesets and secrets under owner control. [Personal repository permissions](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/repository-access-and-collaboration/permission-levels-for-a-personal-account-repository) · [Collaborator invitations](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/repository-access-and-collaboration/inviting-collaborators-to-a-personal-repository) · [Artifact download access](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/download-workflow-artifacts)
3. Before the independent exercise, assign the dispatcher, build reviewer and release reviewer to separate people. The owner configures the two independent environments with the named eligible reviewers, protected `main` only, prevention of self-review and administrator bypass disabled. Keep these environment assignments separate from the solo environments. Verify the reviewed workflow and PR protections before introducing write access for team operation. [GitHub environment settings](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments)
4. For synthetic promotion, share the run URL and artifact IDs. The colleague downloads using their own account and verifies checksums locally. For retained Windows evidence encrypted to the original operator, the authorized recipient keeps their local key and performs decryption and verification. A colleague can follow that verification using the run, archive digest and public-safe result. If a colleague needs direct decryption for a future authorized Windows run, register the colleague's own approved public key and fingerprint in that run's request. Keep decrypted evidence on approved private storage with access granted only to authorized recipients.

## Dispatch, approve and monitor

1. In **Actions → PSUB3-B preflight → Run workflow**, select branch `main`, the authorized profile and the approval mode. Confirm that there is no active PSUB3 run, then dispatch once. Open the new run and record its URL, run ID and commit. [GitHub manual workflow instructions](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow)
2. After `prepare-build` succeeds, open the run's **Build approval** summary and the environment's linked request artifact. Record the artifact ID and hash the downloaded `build.json` bytes before editing or formatting them. Compare the digest with the summary. Check the request ID, commit, run, attempt `1`, profile, operator, mode and environment. For Windows, also compare the target, runner, source URL and SHA-256, bootstrap, provisioning manifest digest, and recipient fingerprint and public-key digest with the approved inputs.
3. If all fields match, the eligible reviewer opens **Review deployments**, selects the matching build environment, pastes the `approve <request-id> <sha256>` line from that run, and clicks **Approve and deploy**. The build request ID ends in `-1-build`. Both gates ignore only leading and trailing spaces, tabs and line breaks around the comment. The text between those boundaries must match exactly. Reject a mismatch and record the reason. The gated job checks the immutable request and GitHub's review history before doing work. [GitHub deployment review instructions](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/review-deployments)
4. Follow `build-preflight` from the run page. For live status in a terminal, use `gh run watch RUN_ID --repo patrikkarlsson72/psub --compact --exit-status`. A waiting approval or a queued runner needs time. Review the terminal conclusion, the failed stage if any, and the artifact upload status. Windows runs finish at evidence handoff with the release jobs skipped. A synthetic run pauses again for release review. [GitHub CLI run monitoring](https://cli.github.com/manual/gh_run_watch)

## Retrieve and verify encrypted Windows evidence

Use `psub4-build-<run-id>-1` for a PSUB4 build, `psub4-bootstrap-qualification-<run-id>-1` for PSUB4 bootstrap qualification, or `psub3-<profile>-<run-id>-1` for a PSUB3 qualification run. Check its numeric ID, run, attempt in the name, expiration and GitHub archive digest. Successful Windows evidence is configured for 30-day retention and encrypted failure diagnostics for 14 days, subject to repository settings. [GitHub artifact metadata and download API](https://docs.github.com/en/rest/actions/artifacts)

In a private local directory, replace `RUN_ID` and `ARTIFACT_ID` with values from the run. The commands below use the PSUB4 build artifact name and ZIP member. For PSUB4 bootstrap qualification, set `artifact_prefix=psub4-bootstrap-qualification` and keep `evidence_member=windows-build.zip.gpg`. For retained PSUB3 evidence, set `artifact_prefix` to `psub3-windows-preflight` or `psub3-windows-sentinel`, and set `evidence_member` to `windows-preflight.zip.gpg` or `windows-sentinel.zip.gpg` accordingly. Run the second block after confirming the list entry belongs to that run and attempt.

```sh
repo=patrikkarlsson72/psub
run=RUN_ID
artifact_prefix=psub4-build
evidence_member=windows-build.zip.gpg

gh api "repos/$repo/actions/runs/$run/artifacts" \
  --jq '.artifacts[] | [.id, .name, .expired, .digest] | @tsv'
```

```sh
artifact=ARTIFACT_ID
(
  set -eu
  umask 077
  path="repos/$repo/actions/artifacts/$artifact"
  expected_name="$artifact_prefix-$run-1"
  metadata=$(gh api "$path" --jq '[.workflow_run.id, .name, .expired] | join(" ")')
  test "$metadata" = "$run $expected_name false"
  digest=$(gh api "$path" --jq '.digest | select(startswith("sha256:"))')
  test "${#digest}" -eq 71
  gh api "$path/zip" > actions.zip
  printf '%s  actions.zip\n' "${digest#sha256:}" | shasum -a 256 -c -
  test "$(unzip -Z1 actions.zip)" = "$evidence_member"
  unzip -p actions.zip "$evidence_member" > evidence.zip.gpg
  gpg --output evidence.zip --decrypt evidence.zip.gpg
  unzip -t evidence.zip
)
```

Use your local GnuPG keyring. Add `--homedir /path/to/local/keyring` after `gpg` if you use a dedicated keyring. Stop on any nonzero exit. The outer `actions.zip` digest verifies the downloaded bytes against GitHub's metadata. It is separate from the digest of the candidate ZIP inside the decrypted evidence.

1. Open `disk-and-image.json` from the decrypted ZIP. Compare its request with the approved `build.json` from the same attempt. Check run, commit, build ID, target, bootstrap and recipient. Require workflow success and evidence status `passed` to accept a result.
2. Check provisioning receipts under `provisioning/` for the expected toolchain, bootstrap provenance, discovery and package SHA-256 checks. Review the runner image, volume mapping, and free space at baseline, during provisioning and during any build. For a CPython build, compare each volume with the approved floors and reserves, and confirm the post-upload check passed in the job summary. [Disk thresholds](documentation/PSUB3-B-PREFLIGHT.md#psub3-c-disk-thresholds)
3. For a successful CPython build, check `logs/build.result.log` for the approved build ID, `success`, stage `complete` and exit code `0`. Extract the single ZIP under `candidate/` into the private directory and compute its SHA-256 with `shasum -a 256 CANDIDATE_ZIP`. Match it against `candidateZipSha256` in the disk report and `ArtifactValidation.zipSha256` in `build-evidence/build-metadata.json`. Check the candidate inventory against the approved target. Standard 3.11.18 has 50 files, including `tools.msi` and `tools.wixpdb`. Standard 3.12.16 and 3.13.18 have 48 files each. All three have 12 external Burn payloads. Compare the archived filenames and member hashes with `ArtifactValidation`, and the profile inventory when present. Verify the Build Evidence source and commit and the pinned CRT verification. Preserve the encrypted evidence, the reviewed request and the verification record.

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

Further workflow runs and retries are paused. The earlier synthetic Solo pilot passed both manual gates, the encryption round trip and promotion with matching fixture and ciphertext digests. The approved PSUB3-C run verified encrypted Windows artifact retrieval, local decryption, candidate integrity and disk headroom. It also supplied the candidate for the successful disposable-VM upgrade and installed CRT checks. These records remain the qualification evidence for those results. [Synthetic pilot 50769023679](documentation/PSUB3-B-PREFLIGHT.md#hosted-synthetic-solo-pilot) · [PSUB3-C run 50810109686](documentation/PSUB3-C-SENTINEL.md)

| Solo walkthrough run | Result |
|---|---|
| [50824965110](https://github.com/patrikkarlsson72/psub/actions/runs/50824965110) | GitHub recorded approval in `psub3-build-solo`. Two trailing whitespace characters in the comment caused the exact request-binding check to fail. Synthetic generation and promotion were skipped. |
| [50825752907](https://github.com/patrikkarlsson72/psub/actions/runs/50825752907) | The exact build approval passed. **Generate and round-trip encrypted synthetic evidence** exited `1` with `PSUB synthetic artifact validation failed.` The available output does not identify the failing operation. No synthetic candidate was uploaded, and both release jobs were skipped. |

- **Synthetic reliability remains pending.** Local tests verify the approval comment handling and fixed per-operation diagnostic messages for synthetic evidence. Those messages identify where the synthetic step failed without printing tool output or key material. The cause of run 50825752907 remains unknown, and the diagnostic change has yet to be verified on a hosted runner. The earlier pilot provides an end-to-end success record. The current walkthrough has reached a verified build approval. Its release gate and promoted fixture digest remain unverified.
- **Live independent team validation is pending until reviewers are available.** At PSUB3-D closeout, only the Solo environments were configured. Track current independent environment readiness and reviewer assignments in the PSUB4-C plan. The independent promotion and five-minute active-effort target have yet to be demonstrated. Use retained Windows evidence for the retrieval, decryption and checksum portion.

The Solo preparation check confirmed that `main` has an active ruleset requiring pull requests and blocking deletion and force pushes. The ruleset currently requires zero approving PR reviews. Both solo environments restrict deployment to `main`, require the named operator, allow that operator's self-review and disable administrator bypass. Both Windows profile switches are `false`.

Record the dispatcher, both reviewers, profile, run IDs and attempt, request and artifact IDs, verification outcome, and links to public-safe summaries and the private record. Measure active operator time for dispatch, finding status, retrieval, decryption and checksum verification. The target is at most five minutes of active effort, excluding build time and reviewer wait. Record recovery steps for a rejected or expired candidate. [PSUB3-D acceptance criteria](documentation/PSUB3-IMPLEMENTATION-PLAN.md#targeted-qualification-and-handoff)

PSUB4-B closed the [CPython 3.14.11 bootstrap follow-up](documentation/PSUB4-IMPLEMENTATION-PLAN.md#b-bootstrap-qualification) for the three standard x64 operator targets.
