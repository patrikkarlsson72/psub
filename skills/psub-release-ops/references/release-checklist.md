# Release Checklist (PSUB)

## 1. Confirm release target

- Confirm requested minor line. Python 3.10 is legacy/EOL and follows the manual source-directory workflow.
- Check latest patch version on python.org.
- Confirm if release is source-only or includes binaries.

## 2. Download source files

- Create `C:\src\Python-<version>\`.
- Download source archive (`.tar.xz` preferred).
- Download signature file (`.asc`).
- Optional: download `.sigstore` if available.

## 3. Verify integrity

- Validate against official release metadata.
- Verify signature if GPG and keys are available.
- Stop immediately on mismatch.

## 4. Select source intake

- For an unattended build, keep the archive and its independently obtained expected SHA-256. PSUB verifies and extracts its own copy.
- For a manual build, extract into a clean folder and confirm the presence of `PCbuild`, `Tools\msi` and `Doc\requirements.txt`.

## 5. Preflight before build

- `git --version`
- bootstrap Python available (3.10 or 3.12)
- Visual Studio C++ toolchain installed
- Windows 10 SDK installed (10.0.19041.0+)

## 6. Build

- Run the selected [Windows build workflow](../../../documentation/release_runbook.md).
- Keep the raw child exit code, terminal receipt and log.

## 7. Validate outputs

- For unattended builds, confirm that the matching success receipt identifies the promoted ZIP and artifact directory.
- Review installer and payload validation from Build Evidence. Inspect the release inventory separately for manual builds.

## 8. Record evidence

- Version, source URLs, hash/signature results.
- Build start/end time and total duration.
- Log file path.
- Any warnings and remediation notes.
