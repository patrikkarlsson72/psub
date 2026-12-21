"""Measure and provision a hosted Windows runner without entering the CPython build."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile

from approval import output
from payload import GpgError, import_recipient, seal


class PreflightError(ValueError):
    """A fixed diagnostic that is safe to show in a public log."""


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


def provision(work, logs, volumes, report, pass_number):
    before = set(work.glob("runs/*/evidence.json"))
    script = Path("provisioning/Provision-WindowsBuildEnvironment.ps1").resolve(strict=True)
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    # Python inherits the workflow's PowerShell 7 module paths. Let Windows
    # PowerShell build its own defaults so it loads the 5.1 utility module.
    child_env = {name: value for name, value in os.environ.items() if name.casefold() != "psmodulepath"}
    initial = sample_disk(volumes)
    minimum = initial.copy()

    with (logs / f"provision-{pass_number}.log").open("xb") as log:
        process = subprocess.Popen(
            [str(powershell), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned",
             "-File", str(script), "-Stage", "All", "-WorkRoot", str(work), "-HostedBootstrap"],
            env=child_env, stdout=log, stderr=subprocess.STDOUT,
        )
        while True:
            try:
                code = process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                code = None
            current = sample_disk(volumes)
            minimum = {drive: min(minimum[drive], current[drive]) for drive in volumes}
            if code is not None:
                break

    report["passes"].append({"exitCode": code, "initial": initial, "minimum": minimum, "after": current})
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


def gather(root, report):
    bundle = root / "preflight.zip"
    with ZipFile(bundle, "x", compression=ZIP_DEFLATED) as archive:
        archive.writestr("disk-and-image.json", json.dumps(report, indent=2))
        for path in sorted((root / "logs").glob("*.log")):
            archive.write(path, f"logs/{path.name}")
        for run in sorted((root / "work" / "runs").glob("*")):
            for path in sorted(run.iterdir()):
                if path.is_file() and (path.name == "evidence.json" or path.suffix == ".log"):
                    archive.write(path, f"provisioning/{run.name}/{path.name}")
    return bundle


def run_workspace(request, destination, root, report, volumes):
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
    try:
        with stage("disk baseline"):
            report["baseline"] = sample_disk(volumes)
        with stage("provisioning pass 1"):
            logs = root / "logs"
            logs.mkdir()
            result = provision(root / "work", logs, volumes, report, 1)
        if any(action["action"] != "already-compliant" for action in result["actions"]):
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
        with stage("evidence packaging"):
            bundle = gather(root, report)
        with stage("evidence encryption"):
            seal(home, fingerprint, bundle, destination)
            output("encrypted_evidence", "true")


def preflight(request, destination):
    with stage("runner setup"):
        if os.name != "nt" or request["profile"] != "windows-preflight":
            raise PreflightError("Windows preflight profile required")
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
