"""Orchestrate the separately approved Windows x64 qualification build."""

import ctypes
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from urllib.request import urlopen
from zipfile import ZipFile

from approval import digest, request_record, verified_record
from payload import gpg, import_recipient
from preflight import (PreflightError, check_disk, measured_command, preflight,
                       sample_disk, stage, windows_command, windows_environment)


def download(url, destination):
    with urlopen(url, timeout=60) as response, destination.open("xb") as stream:
        shutil.copyfileobj(response, stream)


class MemoryStatus(ctypes.Structure):
    _fields_ = [
        ("length", ctypes.c_uint32), ("load", ctypes.c_uint32),
        ("total_physical", ctypes.c_uint64), ("available_physical", ctypes.c_uint64),
        ("total_page", ctypes.c_uint64), ("available_page", ctypes.c_uint64),
        ("total_virtual", ctypes.c_uint64), ("available_virtual", ctypes.c_uint64),
        ("available_extended_virtual", ctypes.c_uint64),
    ]


def available_memory():
    status = MemoryStatus(length=ctypes.sizeof(MemoryStatus))
    return status.available_physical if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)) else 0


def verify_source(request, root):
    config = request["sentinel"]
    source = root / f'Python-{request["targetVersion"]}.tar.xz'
    signature = root / "source.asc"
    key = root / "source-key.asc"
    download(request["sourceUrl"], source)
    if digest(source) != request["sourceSha256"]:
        raise PreflightError("source archive SHA-256 mismatch")
    download(config["sourceSignatureUrl"], signature)
    download(config["sourceKeyUrl"], key)
    home = root / "source-gpg"
    home.mkdir()
    import_recipient(home, key.read_text(encoding="ascii"), config["sourceSigner"])
    status = gpg(home, "--status-fd", "1", "--verify", signature, source, operation="source signature")
    signatures = [line.split() for line in status.decode("ascii").splitlines()
                  if line.startswith("[GNUPG:] VALIDSIG ")]
    if len(signatures) != 1 or config["sourceSigner"] not in (signatures[0][2], signatures[0][-1]):
        raise PreflightError("source signature did not match the approved signer")
    return source


def extract_crt(request, root):
    crt = request["sentinel"]["crt"]
    package = root / "runtime.vsix"
    download(crt["url"], package)
    if digest(package) != crt["sha256"]:
        raise PreflightError("CRT package SHA-256 mismatch")
    directory = root / "crt" / "x64" / "Microsoft.VC145.CRT"
    directory.mkdir(parents=True)
    with ZipFile(package) as archive:
        for name, checksum in crt["files"].items():
            dll = directory / name
            dll.write_bytes(archive.read(crt["memberRoot"] + name))
            if digest(dll) != checksum:
                raise PreflightError("CRT file SHA-256 mismatch")
    return directory


def verify_crt(request_path, log, option, target):
    script = Path(".github/psub/Verify-SentinelCrt.ps1")
    with log.open("xb") as stream:
        result = subprocess.run(windows_command(script) + ["-RequestPath", str(request_path), option, str(target)],
                                env=windows_environment(), stdout=stream, stderr=subprocess.STDOUT, check=False)
    if result.returncode:
        raise PreflightError("CRT signature or version verification failed")


def validate_candidate(request, release_root, receipt_path):
    receipt = json.loads(receipt_path.read_text(encoding="utf-8-sig"))
    expected = {"buildId": request["id"], "targetVersion": request["targetVersion"],
                "bootstrapVersion": f'Python {request["bootstrap"]}',
                "result": "success", "stage": "complete", "exitCode": 0}
    if any(receipt.get(key) != value for key, value in expected.items()):
        raise PreflightError("terminal receipt did not match the approved successful build")
    release = Path(receipt["releaseDirectory"]).resolve(strict=True)
    release_zip = Path(receipt["releaseZip"]).resolve(strict=True)
    if (release.name != "artifacts" or release.parent.parent != release_root.resolve()
            or release_zip.parent != release.parent or release_zip.suffix.lower() != ".zip"):
        raise PreflightError("candidate paths do not identify the staged release")
    evidence = release / "_evidence"
    metadata = json.loads((evidence / "build-metadata.json").read_text(encoding="utf-8-sig"))
    validation = metadata["ArtifactValidation"]
    artifacts = validation["artifactSha256"]
    payloads = validation["externalPayloads"]
    inventory = request["sentinel"].get("inventory")
    if (metadata["RepoCommit"] != request["commit"] or metadata["RepoDirty"] is not False
            or metadata["SourceVersion"] != request["targetVersion"]
            or metadata["SourceVerification"]["actualSha256"] != request["sourceSha256"]
            or validation["targetVersion"] != request["targetVersion"]
            or validation["architecture"] != request["architecture"]
            or not set(payloads) <= artifacts.keys()
            or validation["zipSha256"].lower() != digest(release_zip)):
        raise PreflightError("candidate evidence did not match the approved source or qualification inventory")
    if inventory:
        if (set(artifacts) != set(inventory["artifactNames"])
                or set(payloads) != set(inventory["externalPayloads"])):
            raise PreflightError("candidate inventory differs from the reviewed target profile")
    elif len(artifacts) != 48 or len(set(payloads)) != 12:
        raise PreflightError("candidate evidence did not match the qualification inventory")
    for name in ("artifact-sha256.txt", "pip-freeze.txt", "summary.html", "summary.txt"):
        if (evidence / name).stat().st_size == 0:
            raise PreflightError("candidate evidence file is empty")
    return release_zip, evidence


def build_candidate(request, root, report, volumes, provisioned):
    logs = root / "logs"
    request_path = logs / "sentinel-request.json"
    request_path.write_text(json.dumps(request), encoding="utf-8")
    config = request["sentinel"]
    with stage("bootstrap validation"):
        bootstrap = provisioned["bootstrapPython"]
        python = Path(bootstrap["path"])
        if (bootstrap["version"] != request["bootstrap"]
                or bootstrap["architecture"] != request["bootstrapArchitecture"]
                or bootstrap["source"] not in ("installed", "runner-tool-cache", "nuget")
                or digest(python) != bootstrap["sha256"].lower()
                or provisioned["sdkVersion"] != config["sdk"]):
            raise PreflightError("provisioned bootstrap or SDK did not match the approved request")
        if "bootstrapQualification" in request:
            pins = request["bootstrapQualification"]
            if (bootstrap["source"] != "nuget" or bootstrap["sha256"].lower() != pins["pythonExeSha256"]
                    or digest(python.with_name("python314.dll")) != pins["pythonDllSha256"]
                    or bootstrap.get("dllSha256", "").lower() != pins["pythonDllSha256"]
                    or provisioned.get("bootstrapQualificationSha256", "").lower() != pins["candidateSha256"]
                    or not any(item["sha256"].lower() == pins["package"]["sha256"]
                               and item["file"] == pins["package"]["file"]
                               for item in provisioned["artifacts"])):
                raise PreflightError("provisioning did not use the approved NuGet qualification bootstrap")
    with stage("source and CRT verification"):
        source = verify_source(request, root)
        crt_directory = None
        if config["crt"].get("source") != "visual-studio":
            crt_directory = extract_crt(request, root)
            verify_crt(request_path, logs / "crt-input.log", "-CrtDirectory", crt_directory)
        report["verifiedInputs"] = {"sourceSha256": request["sourceSha256"],
                                    "sourceSigner": config["sourceSigner"]}
        if crt_directory is not None:
            report["verifiedInputs"]["crt"] = config["crt"]
    with stage("pre-compilation disk check"):
        report["beforeCompilation"] = sample_disk(volumes)
        check_disk(report["beforeCompilation"], report, "beforeCompilation")
    with stage("unattended sentinel build"):
        release_root = root / "r"
        temp = root / "tmp"
        temp.mkdir()
        log = logs / "build.log"
        receipt = logs / "build.result.log"
        env = windows_environment()
        env.update(TEMP=str(temp), TMP=str(temp))
        if crt_directory is not None:
            env["VCREDISTDIR"] = str(crt_directory.parent.parent)
        env["PATH"] = str(Path(os.environ["ProgramFiles"]) / "Git" / "cmd") + os.pathsep + os.environ["PATH"]
        command = windows_command(Path("Script/Build-PythonRelease.ps1")) + [
            "-Unattended", "-ArchivePath", str(source), "-ExpectedSha256", request["sourceSha256"],
            "-BootstrapPython", str(python), "-WinSdkVersion", config["sdk"], "-VenvName", "doc-venv",
            "-ReleaseRoot", str(release_root), "-BuildId", request["id"], "-LogPath", str(log),
            "-StatusPath", str(receipt),
        ]
        if "bootstrapQualification" in request:
            command += ["-BootstrapQualificationRequest", str(logs / "bootstrap-qualification.json")]
        report["build"] = measured_command(command, env, logs / "build-console.log", volumes,
                                           sample_memory=available_memory)
        if report["build"]["exitCode"]:
            raise PreflightError(f'build process exited {report["build"]["exitCode"]}')
        if crt_directory is None:
            report["verifiedInputs"]["crt"] = config["crt"]
        check_disk(report["build"]["minimum"], report, "reserve")
    with stage("candidate and installer verification"):
        candidate = validate_candidate(request, release_root, receipt)
        verify_crt(request_path, logs / "crt-msi.log", "-InstallerPath", candidate[1].parent / "exe.msi")
        report["candidateZipSha256"] = digest(candidate[0])
    return candidate


if __name__ == "__main__":
    try:
        approval, encrypted = map(Path, sys.argv[1:])
        record = verified_record(approval, os.environ["PSUB_REQUEST_SHA"], request_record(os.environ, "build"))
        preflight(record, encrypted, build_candidate=build_candidate)
        print("Sentinel candidate validated and encrypted for qualification.")
    except Exception:
        sys.exit("Windows sentinel failed. Check stage diagnostics and encrypted evidence availability.")
