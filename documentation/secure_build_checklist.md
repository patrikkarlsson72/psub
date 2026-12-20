# Secure Build Checklist

Use this checklist when you want a repeatable and inspectable build of a Python release on a private machine.

## 1. Prepare a clean build environment

- Build inside a dedicated Windows VM if possible.
- Take a VM snapshot before installing tools or starting the build.
- Keep the machine focused on release work only while the build is running.
- Avoid reusing an old `doc-venv`; recreate it for each release.

## 2. Verify the source inputs

- Download the CPython source archive and signature from official sources.
- Record the exact version and URL in your release notes.
- Verify SHA256 against official metadata.
- Verify signatures when available.
- For unattended builds, pass the archive and independent expected SHA-256 to PSUB. PSUB verifies the copy it extracts into a fresh workspace. For manual builds, extract into a clean source folder after verification.

## 3. Verify the toolchain

- Confirm the bootstrap Python is a real `python.exe` from a python.org installation.
- Confirm Visual Studio and the Windows SDK versions you plan to use.
- Record the actual versions used in the build.
- If you use Git, record the PSUB commit hash before starting.

## 4. Build from a known state

- Start from a clean PSUB working tree.
- Use explicit `-ArchivePath` and `-ExpectedSha256` for unattended builds, or `-SourcePath` for manual builds. [Release runbook](release_runbook.md)
- Keep the build log.
- Avoid unrelated browsing, downloads, or software installs during the build session.

## 5. Capture evidence after the build

By default, `Build-PythonRelease.ps1` now runs evidence capture automatically after a successful build.

Run it manually to capture evidence for an existing manual build:

```powershell
.\Script\Capture-BuildEvidence.ps1 -SourcePath "C:\src\Python-3.11.14\Python-3.11.14" -ReleaseRoot "C:\python-releases"
```

The script writes evidence into `ReleaseDir\_evidence\`:

- `build-metadata.json`
- `pip-freeze.txt`
- `artifact-sha256.txt`
- `summary.txt`
- `summary.html`

## 6. Review the output artifacts

- For unattended output, confirm the child exit code and matching success receipt before using the release. Review the expected installer files and external MSI payload checks in the evidence.
- Confirm the release zip name matches the intended version.
- Review `artifact-sha256.txt` and keep it with your release notes.
- Run your antivirus or endpoint scan on the final artifacts if that is part of your process.

## 7. Preserve the record

- Copy the evidence bundle into your long-term release record.
- Fill out [release_record_template.md](release_record_template.md).
- Keep the source checksums, build logs, evidence files, and final artifact checksums together.
