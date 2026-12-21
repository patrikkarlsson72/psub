"""Measure and provision a hosted Windows runner without entering the CPython build."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile

from approval import require
from payload import import_recipient, seal


def sample_disk(volumes):
    return {drive: shutil.disk_usage(drive).free for drive in volumes}


def provision(work, logs, volumes, report, pass_number):
    before = set(work.glob("runs/*/evidence.json"))
    script = Path("provisioning/Provision-WindowsBuildEnvironment.ps1").resolve(strict=True)
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    initial = sample_disk(volumes)
    minimum = initial.copy()

    with (logs / f"provision-{pass_number}.log").open("xb") as log:
        process = subprocess.Popen(
            [str(powershell), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned",
             "-File", str(script), "-Stage", "All", "-WorkRoot", str(work)],
            stdout=log, stderr=subprocess.STDOUT,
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
        raise ValueError("Provisioning requires a restart.")
    require(code == 0, "Provisioning failed.")
    evidence, = set(work.glob("runs/*/evidence.json")) - before
    result = json.loads(evidence.read_text(encoding="utf-8-sig"))
    require(result["status"] == "passed" and result["exitCode"] == 0, "Provisioning evidence did not pass.")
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


def preflight(request, destination):
    require(os.name == "nt" and request["profile"] == "windows-preflight", "Windows preflight required.")
    paths = {
        "os": Path(os.environ["SystemRoot"]),
        "checkout": Path.cwd(),
        "runnerTemp": Path(os.environ["RUNNER_TEMP"]),
        "temp": Path(tempfile.gettempdir()),
        "upload": destination.resolve(),
    }
    paths["work"] = Path(paths["runnerTemp"].anchor)
    volumes = sorted({path.anchor.upper() for path in paths.values()})
    report = {
        "request": request,
        "imageOS": os.environ.get("ImageOS"),
        "imageVersion": os.environ.get("ImageVersion"),
        "volumes": {name: path.anchor.upper() for name, path in paths.items()},
        "passes": [],
    }
    with tempfile.TemporaryDirectory(prefix="p3-", dir=paths["work"]) as work:
        root = Path(work)
        home = root / "gpg"
        home.mkdir()
        import_recipient(home, os.environ["PSUB_RECIPIENT_KEY"], request["recipientFingerprint"])
        logs = root / "logs"
        logs.mkdir()
        try:
            result = provision(root / "work", logs, volumes, report, 1)
            if any(action["action"] != "already-compliant" for action in result["actions"]):
                repeated = provision(root / "work", logs, volumes, report, 2)
                require(all(action["action"] == "already-compliant" for action in repeated["actions"]),
                        "Provisioning repeat did not reuse the installed tools.")
            report["status"] = "passed"
        except (ValueError, KeyError, OSError):
            report["status"] = "failed"
            raise
        finally:
            seal(home, request["recipientFingerprint"], gather(root, report), destination)


if __name__ == "__main__":
    try:
        approval, encrypted = map(Path, sys.argv[1:])
        record = json.loads(approval.read_text(encoding="utf-8"))
        preflight(record, encrypted)
        print("Windows provisioning preflight passed. Review the encrypted capacity and toolchain evidence.")
    except (ValueError, KeyError, OSError):
        sys.exit("Windows provisioning preflight failed. Review encrypted diagnostics if available.")
