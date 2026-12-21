"""Encrypt qualification evidence and validate the synthetic promotion fixture."""

import json
import os
from pathlib import Path, PurePath
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile

from approval import digest, output, require


class GpgError(ValueError):
    """Public diagnostic from fixed text and numeric subprocess status only."""


class SyntheticError(ValueError):
    """Public diagnostic naming the failed synthetic operation."""


def gpg(home, *args, data=None, operation="operation"):
    executable = shutil.which("gpg")
    if os.name == "nt" and os.environ.get("ProgramFiles"):
        bundled = Path(os.environ["ProgramFiles"]) / "Git" / "usr" / "bin" / "gpg.exe"
        if bundled.is_file():
            executable = str(bundled)
    if not executable:
        raise GpgError("GnuPG executable unavailable")
    # Git for Windows ships an MSYS GnuPG. Let it resolve the working directory
    # itself instead of passing a native Windows path as its keyring home.
    arguments = [arg.as_posix() if isinstance(arg, PurePath) else str(arg) for arg in args]
    try:
        process = subprocess.run(
            [executable, "--no-options", "--homedir", ".", "--batch", "--no-tty", *arguments],
            cwd=home, input=data, capture_output=True, check=False,
        )
    except OSError as exc:
        raise GpgError(f"GnuPG could not start for {operation}") from exc
    if process.returncode:
        raise GpgError(f"GnuPG {operation} failed with exit {process.returncode}")
    return process.stdout


def primary_fingerprints(listing):
    fingerprints = []
    primary = False
    for line in listing.decode().splitlines():
        fields = line.split(":")
        if fields[0] in ("pub", "sub"):
            primary = fields[0] == "pub"
        elif fields[0] == "fpr" and primary:
            fingerprints.append(fields[9])
            primary = False
    return fingerprints


def import_recipient(home, key, fingerprint):
    lines = key.strip().splitlines()
    markers = [line for line in lines if line.startswith(("-----BEGIN ", "-----END "))]
    if markers != ["-----BEGIN PGP PUBLIC KEY BLOCK-----", "-----END PGP PUBLIC KEY BLOCK-----"]:
        raise GpgError("expected one armored public key block")
    try:
        data = key.encode("ascii")
    except UnicodeEncodeError as exc:
        raise GpgError("public key armor must be ASCII") from exc
    listing = gpg(home, "--with-colons", "--import-options", "show-only", "--dry-run", "--import",
                  data=data, operation="public-key inspection")
    if any(row.startswith((b"sec:", b"ssb:")) for row in listing.splitlines()):
        raise GpgError("recipient contains secret key material")
    try:
        fingerprints = primary_fingerprints(listing)
    except (UnicodeError, IndexError) as exc:
        raise GpgError("GnuPG returned invalid fingerprint metadata") from exc
    if fingerprints != [fingerprint]:
        raise GpgError("recipient fingerprint mismatch")
    gpg(home, "--import", data=data, operation="public-key import")


def seal(home, recipient, source, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    require(not destination.exists(), "Encrypted output already exists.")
    # Keep partial GnuPG output outside the path handed to upload-artifact.
    with tempfile.TemporaryDirectory(dir=destination.parent) as work:
        encrypted = Path(work) / "bundle.gpg"
        gpg(home, "--trust-model", "always", "--recipient", recipient,
            "--output", encrypted.resolve(), "--encrypt", source.resolve(), operation="encryption")
        encrypted.replace(destination)


def create_fixture(request, directory):
    directory.mkdir()
    release_zip = directory / "fixture.zip"
    with ZipFile(release_zip, "w") as archive:
        archive.writestr("fixture.txt", "Synthetic PSUB3-B candidate. No CPython binaries.\n")
    receipt = {"buildId": request["id"], "stage": "complete", "result": "success", "exitCode": 0}
    (directory / "receipt.json").write_text(json.dumps(receipt), encoding="utf-8")
    return release_zip


def validate_fixture(directory, request):
    require(request["profile"] == "synthetic", "Only synthetic promotion is supported.")
    receipt = json.loads((directory / "receipt.json").read_text(encoding="utf-8"))
    require(receipt == {"buildId": request["buildId"], "stage": "complete", "result": "success", "exitCode": 0},
            "Synthetic receipt does not identify a successful build.")
    release_zip = directory / "fixture.zip"
    require(digest(release_zip) == request["zipSha256"], "Synthetic ZIP digest mismatch.")
    return release_zip


def synthetic(request, workspace):
    operation = "fixture creation"
    try:
        candidate = workspace / "candidate"
        release_zip = create_fixture(request, candidate)
        output("zip_sha", digest(release_zip))
        operation = "temporary workspace setup"
        with tempfile.TemporaryDirectory() as work:
            temporary = Path(work)
            home = temporary / "gpg"
            home.mkdir(mode=0o700)
            sender = temporary / "sender"
            sender.mkdir(mode=0o700)
            operation = "recipient key generation"
            gpg(home, "--pinentry-mode", "loopback", "--passphrase", "",
                "--quick-generate-key", "PSUB synthetic fixture", "rsa2048", "encr", "1d")
            operation = "recipient fingerprint lookup"
            recipient, = primary_fingerprints(gpg(home, "--with-colons", "--list-keys"))
            operation = "public key export"
            key = gpg(home, "--armor", "--export", recipient).decode()
            operation = "sender public key import"
            import_recipient(sender, key, recipient)
            operation = "qualification archive creation"
            plaintext = temporary / "qualification.zip"
            with ZipFile(plaintext, "w") as archive:
                archive.write(release_zip, release_zip.name)
                archive.write(candidate / "receipt.json", "receipt.json")
                archive.writestr("diagnostic.txt", "Synthetic private diagnostic marker.\n")
            operation = "fixture encryption"
            encrypted = candidate / "qualification.zip.gpg"
            seal(sender, recipient, plaintext, encrypted)
            operation = "fixture decryption"
            recovered = temporary / "recovered.zip"
            gpg(home, "--output", recovered, "--decrypt", encrypted)
            operation = "round-trip digest verification"
            require(digest(recovered) == digest(plaintext), "Encrypted fixture round trip differs.")
            operation = "ciphertext digest recording"
            output("cipher_sha", digest(encrypted))
            operation = "temporary workspace cleanup"
    except (ValueError, KeyError, IndexError, OSError):
        raise SyntheticError(f"PSUB synthetic evidence failed during {operation}.") from None


def promote(request, workspace):
    candidate = workspace / "candidate"
    release_zip = validate_fixture(candidate, request)
    require(digest(candidate / "qualification.zip.gpg") == request["cipherSha256"],
            "Synthetic ciphertext digest mismatch.")
    destination = workspace / "promoted"
    destination.mkdir()
    promoted = destination / release_zip.name
    shutil.copyfile(release_zip, promoted)
    require(digest(promoted) == request["zipSha256"], "Promoted bytes differ.")


if __name__ == "__main__":
    try:
        operation, filename, workspace = sys.argv[1:]
        request = json.loads(Path(filename).read_text(encoding="utf-8"))
        {"synthetic": synthetic, "promote": promote}[operation](request, Path(workspace))
    except SyntheticError as exc:
        sys.exit(str(exc))
    except (ValueError, KeyError, OSError):
        sys.exit("PSUB synthetic artifact validation failed.")
