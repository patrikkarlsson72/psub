"""Measure and provision a hosted Windows runner. Preflight alone runs no CPython build."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile

from approval import BOOTSTRAP_QUALIFICATION, WINDOWS_BUILD_PROFILES, output, request_bytes
from payload import GpgError, import_recipient, seal


class PreflightError(ValueError):
    """A fixed diagnostic that is safe to show in a public log."""


class DiskReserveError(PreflightError):
    """The runner crossed a required free-space reserve."""


@contextmanager
def stage(name):
    print(f"Windows preflight: {name} started.", flush=True)
    try:
        yield
    except Exception as exc:
        detail = f" ({exc})" if isinstance(exc, (PreflightError, GpgError)) else ""
        print(f"Windows preflight: {name} failed{detail}.", file=sys.stderr, flush=True)
        raise


def sample_disk(volumes):
    return {drive: shutil.disk_usage(drive).free for drive in volumes}


def windows_command(script):
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    return [str(powershell), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned",
            "-File", str(script.resolve(strict=True))]


def windows_environment():
    # Python inherits the workflow's PowerShell 7 module paths. Let Windows
    # PowerShell build its own defaults so it loads the 5.1 utility module.
    return {name: value for name, value in os.environ.items()
            if name.casefold() not in ("psmodulepath", "psub_recipient_key")}


def measured_command(command, env, log_path, volumes, sample_memory=None):
    initial = sample_disk(volumes)
    minimum = initial.copy()
    available_memory = sample_memory() if sample_memory else None

    with log_path.open("xb") as log:
        process = subprocess.Popen(command, env=env, stdout=log, stderr=subprocess.STDOUT)
        while True:
            try:
                code = process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                code = None
            current = sample_disk(volumes)
            minimum = {drive: min(minimum[drive], current[drive]) for drive in volumes}
            if sample_memory:
                available_memory = min(available_memory, sample_memory())
            if code is not None:
                break

    result = {"exitCode": code, "initial": initial, "minimum": minimum, "after": current}
    if available_memory is not None:
        result["minimumAvailableMemoryBytes"] = available_memory
    return result


def provision(work, logs, volumes, report, pass_number):
    before = set(work.glob("runs/*/evidence.json"))
    command = windows_command(Path("provisioning/Provision-WindowsBuildEnvironment.ps1"))
    command += ["-Stage", "All", "-WorkRoot", str(work), "-HostedBootstrap"]
    request = report.get("request", {})
    if request.get("profile") == BOOTSTRAP_QUALIFICATION:
        bound_request = logs / "bootstrap-qualification.json"
        with bound_request.open("xb") as stream:
            stream.write(request_bytes(request))
        command += ["-BootstrapQualificationRequest", str(bound_request)]
    result = measured_command(command,
                              windows_environment(), logs / f"provision-{pass_number}.log", volumes)
    report["passes"].append(result)
    code = result["exitCode"]
    if code == 3010:
        raise PreflightError("restart required, exit 3010")
    if code != 0:
        raise PreflightError(f"PowerShell exit {code}")
    receipts = set(work.glob("runs/*/evidence.json")) - before
    if len(receipts) != 1:
        raise PreflightError("expected one new provisioning receipt")
    evidence, = receipts
    result = json.loads(evidence.read_text(encoding="utf-8-sig"))
    if result["status"] != "passed" or result["exitCode"] != 0:
        raise PreflightError("provisioning receipt did not pass")
    return result


def gather(root, report, candidate=None):
    profile = report.get("request", {}).get("profile")
    bundle = root / ("qualification.zip" if profile in WINDOWS_BUILD_PROFILES else "preflight.zip")
    with ZipFile(bundle, "x", compression=ZIP_DEFLATED) as archive:
        archive.writestr("disk-and-image.json", json.dumps(report, indent=2))
        for path in sorted((root / "logs").glob("*.log")):
            archive.write(path, f"logs/{path.name}")
        for run in sorted((root / "work" / "runs").glob("*")):
            for path in sorted(run.iterdir()):
                if path.is_file() and (path.name == "evidence.json" or path.suffix == ".log"):
                    archive.write(path, f"provisioning/{run.name}/{path.name}")
        if candidate:
            release_zip, evidence = candidate
            archive.write(release_zip, f"candidate/{release_zip.name}", compress_type=0)
            for path in sorted(evidence.iterdir()):
                archive.write(path, f"build-evidence/{path.name}")
    return bundle


def check_disk(sample, report, phase):
    roles = report["volumes"]
    limits = report["request"]["sentinel"]["diskGiB"][phase]
    for role, gib in limits.items():
        if sample[roles[role]] < gib * 2**30:
            error = DiskReserveError if phase == "reserve" else PreflightError
            raise error(f"{role} volume below {gib} GiB at {phase}")


def seal_workspace_evidence(home, fingerprint, destination, root, report, volumes, candidate=None):
    with stage("evidence packaging"):
        bundle = gather(root, report, candidate) if candidate else gather(root, report)
    try:
        if candidate:
            with stage("post-packaging disk reserve"):
                report["afterPackaging"] = sample_disk(volumes)
                check_disk(report["afterPackaging"], report, "reserve")
        with stage("evidence encryption"):
            seal(home, fingerprint, bundle, destination)
        if candidate:
            with stage("post-encryption disk reserve"):
                report["afterEncryption"] = sample_disk(volumes)
                check_disk(report["afterEncryption"], report, "reserve")
    finally:
        bundle.unlink()
    output("encrypted_evidence", "true")


def run_workspace(request, destination, root, report, volumes, build_candidate=None):
    with stage("recipient workspace"):
        home = root / "gpg"
        home.mkdir()
    with stage("recipient setup"):
        fingerprint = request["recipientFingerprint"]
        import_recipient(home, os.environ["PSUB_RECIPIENT_KEY"], fingerprint)
    with stage("encryption probe"):
        # Verify the recipient can encrypt before generating private evidence.
        probe = root / "probe.txt"
        probe.write_text("PSUB preflight encryption probe", encoding="ascii")
        seal(home, fingerprint, probe, root / "probe.gpg")
    candidate = None
    try:
        with stage("disk baseline"):
            report["baseline"] = sample_disk(volumes)
            if build_candidate:
                check_disk(report["baseline"], report, "beforeProvisioning")
        with stage("provisioning pass 1"):
            logs = root / "logs"
            logs.mkdir()
            result = provision(root / "work", logs, volumes, report, 1)
        if build_candidate:
            with stage("provisioning disk reserve"):
                check_disk(report["passes"][0]["minimum"], report, "reserve")
            candidate = build_candidate(request, root, report, volumes, result)
        elif any(action["action"] != "already-compliant" for action in result["actions"]):
            with stage("provisioning repeat"):
                repeated = provision(root / "work", logs, volumes, report, 2)
                if any(action["action"] != "already-compliant" for action in repeated["actions"]):
                    raise PreflightError("repeat did not reuse the installed tools")
        report["status"] = "passed"
    except Exception as exc:
        report["status"] = "failed"
        # Detailed exceptions belong in the encrypted bundle only.
        report["error"] = str(exc)
        raise
    finally:
        try:
            seal_workspace_evidence(home, fingerprint, destination, root, report, volumes, candidate)
        except DiskReserveError as exc:
            report["status"] = "failed"
            report["error"] = str(exc)
            report["diskReserveFailure"] = "afterEncryption" if "afterEncryption" in report else "afterPackaging"
            # Reclaim the space used by the candidate ciphertext before
            # sealing the smaller diagnostics bundle with the failed result.
            destination.unlink(missing_ok=True)
            seal_workspace_evidence(home, fingerprint, destination, root, report, volumes)
            raise


def preflight(request, destination, build_candidate=None):
    with stage("runner setup"):
        expected_profiles = WINDOWS_BUILD_PROFILES if build_candidate else ("windows-preflight",)
        if os.name != "nt" or request["profile"] not in expected_profiles:
            raise PreflightError("matching Windows profile required")
        runner_temp = Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
        paths = {
            "os": Path(os.environ["SystemRoot"]),
            "checkout": Path.cwd(),
            "runnerTemp": runner_temp,
            "temp": Path(tempfile.gettempdir()),
            "upload": destination.resolve(),
            "work": runner_temp,
        }
        volumes = sorted({path.anchor.upper() for path in paths.values()})
        report = {
            "request": request,
            "imageOS": os.environ.get("ImageOS"),
            "imageVersion": os.environ.get("ImageVersion"),
            "volumes": {name: path.anchor.upper() for name, path in paths.items()},
            "passes": [],
        }
    with stage("runner workspace"):
        workspace = tempfile.TemporaryDirectory(prefix="p3-", dir=runner_temp)
    # GitHub provides a writable temp directory. The drive root has different ACLs.
    with workspace as work:
        if build_candidate:
            roles = report["volumes"]
            if roles["os"] == roles["work"] or any(roles[name] != roles["work"] for name in ("checkout", "upload")):
                raise PreflightError("sentinel requires distinct OS and build volumes with checkout and upload on the build volume")
            run_workspace(request, destination, Path(work), report, volumes, build_candidate)
        else:
            run_workspace(request, destination, Path(work), report, volumes)


if __name__ == "__main__":
    try:
        with stage("approved request"):
            approval, encrypted = map(Path, sys.argv[1:])
            record = json.loads(approval.read_text(encoding="utf-8"))
        preflight(record, encrypted)
        print("Windows provisioning preflight passed. Review the encrypted capacity and toolchain evidence.")
    except Exception:
        sys.exit("Windows preflight failed. Check the stage diagnostics and evidence upload status.")
