# PSUB1-C1 — CPython 3.12.16 x64 reference build

The existing PSUB CLI completed the reference build with Python 3.14.10 as bootstrap. The unsigned installer and its release artifacts passed static validation and are retained privately on the candidate VM. Installer execution and publication await technical review.

## Environment and source verification

The approved `PSUBmachine-baseline` guest was running Windows 11 Enterprise Evaluation 26H2 build `26300.10251` from the external `PSUB-Build-Provisioned` overlay with both optical drives empty. The guest agent responded and the USB SSD mounted at `/mnt/VMDISK` had approximately 444 GiB free. The checkout matched `7873dc7bffd4a37dd8af1708fa43ae6d2ee127b1` on `codex/psub-modernization`.

The official [Python 3.12.16 XZ source archive](https://www.python.org/ftp/python/3.12.16/Python-3.12.16.tar.xz) matched the published SHA-256 `b5796915dc45ff745cfb4e990a7e7c93d6f546328a102ce31448d69ebc37575c`. GnuPG verified the detached OpenPGP signature against Thomas Wouters's published key fingerprint `7169605F62C751356D054A26A821E680E5FA6305`. The archive copied into the guest matched the same SHA-256 before extraction. [Published archive details](https://www.python.org/downloads/release/python-31216/#files) · [PSF release signing keys](https://www.python.org/downloads/metadata/pgp/)

The fresh guest workspace is `C:\PSUB-C1\20261219T175337Z`, on the system disk backed by the external SSD. The extracted tree was checked for the expected version and build inputs and was clear of previous build outputs and externals. The documentation venv used the installed Python.org Python `3.14.10` x64 and the extracted source's `Doc\requirements.txt`. Its initial `pip check` passed. The CLI then acquired the release's externals.

## Invocation

The existing [PSUB CLI](../Script/Build-PythonRelease.ps1) ran with `-BootstrapPython 'C:\Program Files\Python314\python.exe'`, `-VenvName doc-venv`, `-WinSdkVersion 10.0.26100.0`, `-FailOnEvidenceError $true` and an empty release root inside the run directory. The build identifier was `PSUB1-C1-20261219T175337Z`. The build shell used process-scoped `RemoteSigned`. The [B2 toolchain](PSUB1-B2-RESULTS.md#implementation-and-dependency-verification) provided Visual Studio 2022 Build Tools, MSVC v143 and MSBuild. The build engine and UI were unchanged.

## Compilation and documentation

The CLI resolved SDK `10.0.26100.0`, fetched the CPython build externals, and completed `PCbuild\build.bat -p x64 --pgo`. The profile-guided training job reported success after 7 minutes 26 seconds. It ran all 43 selected test files and reported 9,116 tests run and 262 skipped. MSBuild reported Git metadata warnings because the official source archive has no `.git` directory, and a missing profile-data warning for `_zoneinfo`. The optimized binary build still completed.

The CLI fetched the MSI externals, installed the existing `setuptools<81` compatibility requirement, and built the HTML documentation with Sphinx 8.2.3. It confirmed the new `Doc\build\html\index.html` before invoking `Tools\msi\buildrelease.bat -x64 --skip-doc`. The packaging batch re-runs the x64 profile-guided build and builds debug binaries for packaging. [PSUB documentation dispatch](../Script/Build-PythonRelease.ps1#L848) · [PSUB packaging invocation](../Script/Build-PythonRelease.ps1#L1006) · [CPython 3.12.16 packaging batch](https://github.com/python/cpython/blob/v3.12.16/Tools/msi/buildrelease.bat)

The second training pass also reported success, with all 43 selected test files run in 7 minutes 1 second. WiX 3.14.1 built the installer and component MSIs, and the batch produced the embeddable ZIP and NuGet package. The CLI collected the outputs, created the release ZIP and completed its Build Evidence stage. Its final structured result was `success` with `durationSeconds: 2228`.

## Artifact verification

The release is under `release\Python-3.12.16_20261219_193302` within the guest workspace, with the ZIP beside it. The fresh `PCbuild\amd64\en-us` output and the collected release contain the same 48 nonempty files with matching SHA-256 values. The release includes the bundle, the embeddable ZIP, the NuGet package, 22 component MSIs and 23 WiX symbol databases. Each file in the release ZIP was read and rehashed and matched the collected copy. The Build Evidence manifest matched the independently calculated SHA-256 for all 48 release files and the release ZIP.

| Artifact | Bytes | SHA-256 |
|---|---:|---|
| `python-3.12.16-amd64.exe` | 26,999,045 | `1f333910f4b9d69c9cb72857855070fd68f1c50337448e9a80409e39f657261f` |
| `python-3.12.16-embed-amd64.zip` | 10,720,882 | `01545a8dabe8162f9d13f9b75ba3a1e30cc7d45b3657746e091698ac3408d860` |
| `python.3.12.16.nupkg` | 14,031,028 | `35a6c09d127237fbf1fa9fa6ccfa0ecc81cf8645cb6292862eb0279a1151f667` |
| `Python-3.12.16_20261219_193302.zip` | 104,297,140 | `4b8edfea3d18ef749e6988450bf2fddc72af0b8ef92ea7085debea1ea0e29579` |

- The built interpreter reported Python `3.12.16` and 64-bit pointers. The embeddable ZIP and NuGet package passed archive reads. The embedded interpreter and DLL and the NuGet interpreter had AMD64 PE headers. The NuGet manifest reported version `3.12.16`.
- Windows reported bundle file and product version `3.12.16150.0` and Authenticode status `NotSigned`. All 22 component MSIs opened in read-only mode and reported product version `3.12.16150.0` and template `x64;1033`. CPython encodes the final-release patch number in the third version field. [CPython version properties](https://github.com/python/cpython/blob/v3.12.16/PCbuild/python.props)
- WiX extracted 11 embedded MSIs from the bundle without running it. Their hashes matched the corresponding build files, including the x86 launcher from `PCbuild\win32\en-us`. All 23 distinct MSI names in the Burn manifest matched the local build outputs by size and manifest hash. The other 12 MSIs are marked as external and have download URLs. They are present in the release directory and ZIP. Setup's retrieval behavior for those packages remains untested.

## Duration, disk usage and evidence

| Measurement | Result |
|---|---:|
| CLI wall time, excluding workspace and venv preparation | 37 min 12 sec |
| Guest free space at CLI start | 114.00 GiB |
| Minimum sampled guest free space and free space at exit | 111.65 GiB |
| Peak sampled reduction in guest free space during the CLI run | 2.35 GiB |
| External SSD free space at the first in-run sample and at CLI exit | 442.56 GiB → 440.18 GiB |
| Active overlay allocation growth between those host samples | 2.37 GiB |
| Total bytes in the 48 collected artifact files | 119,962,755 |

Guest free space was sampled every five seconds. The host samples bracket most of the CLI run and measure allocated QCOW2 blocks. After validation, libvirt still reported `PSUB-Build-Provisioned` as the current checkpoint, the active disk was on the external SSD and both optical drives were empty.

The release's `_evidence` directory contains `build-metadata.json`, `pip-freeze.txt`, `artifact-sha256.txt`, `summary.txt` and `summary.html`. The metadata records the clean checkout commit, CPython `3.12.16`, bootstrap `3.14.10` and Sphinx `8.2.3`. Private copies of the logs, timing and disk samples, source signature check, Build Evidence and artifact validation receipts are under `/mnt/VMDISK/VMs/PSUBmachine-baseline/reference-builds/20261219T175337Z/`. The installer and release ZIP remain in the guest workspace.

## Technical review notes

- The monitoring wrapper returned `0` and its timing receipt recorded a null value for the native PowerShell child exit code. The success marker from the CLI, completed Build Evidence and independently verified outputs establish the result. The raw child exit code remains unverified.
- The existing CLI points `SPHINXBUILD` at the documentation venv and sets `PYTHON` to the machine-wide bootstrap. CPython's `Doc\make.bat` used that bootstrap to install missing theme, blurb and sphinx-lint packages into the machine-wide Python. Post-build checks found those packages there and the bootstrap stayed at `3.14.10`. The venv's Build Evidence freeze covers only the venv. This side effect matters for the next repeatability review. [CLI environment variables](../Script/Build-PythonRelease.ps1#L488) · [CPython documentation setup](https://github.com/python/cpython/blob/v3.12.16/Doc/make.bat)
- The archive signature and digest were verified before extraction and recorded separately from Build Evidence. The CLI still accepts a source tree as input. Signing, installer execution, download behavior, upgrade and removal tests remain pending.
