"""Validate release inputs and outputs without running an installer."""

import argparse
import hashlib
import json
import re
import shutil
import stat
import struct
import sys
import tarfile
import xml.etree.ElementTree as ET
import zipfile
from contextlib import contextmanager
from pathlib import Path


VERSION = r"3\.(?:11|12|13)\.\d+"
DEVICE = re.compile(r"(?i)^(?:CON|CONIN\$|CONOUT\$|PRN|AUX|NUL|COM[0-9¹²³]|LPT[0-9¹²³])$")
SOURCE_FILES = (
    "Include/patchlevel.h", "PCbuild/build.bat", "PCbuild/get_externals.bat",
    "Tools/msi/buildrelease.bat", "Tools/msi/get_externals.bat",
    "Doc/make.bat", "Doc/requirements.txt",
)
COMPONENTS = """
appendpath core core_d core_pdb dev dev_d doc exe exe_d exe_pdb lib lib_d
lib_pdb path pip tcltk tcltk_d tcltk_pdb test test_d test_pdb ucrt
""".split()
STALE = {
    ("externals",), ("doc", "build"), ("pcbuild", "obj"),
    ("pcbuild", "amd64"), ("pcbuild", "win32"), ("pcbuild", "arm64"),
    ("pcbuild", "python.exe"), ("pcbuild", "python_d.exe"),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(stream, algorithm="sha256"):
    hasher = hashlib.new(algorithm)
    while chunk := stream.read(1024 * 1024):
        hasher.update(chunk)
    return hasher.hexdigest()


def file_digest(path, algorithm="sha256"):
    with path.open("rb") as stream:
        return digest(stream, algorithm)


def member_parts(name):
    parts = tuple(name.removesuffix("/").split("/"))
    for part in parts:
        require(
            part and part not in {".", ".."} and not part.endswith((" ", "."))
            and not DEVICE.match(part.split(".", 1)[0].rstrip(" "))
            and not re.search(r'[\\:<>"|?*\x00-\x1f]', part),
            f"Unsafe path: {name!r}",
        )
    return parts


def source_members(archive, is_zip):
    """Check all effective member names and types before writing any file."""
    entries = archive.infolist() if is_zip else archive.getmembers()
    known_paths = {}
    seen_members = set()
    root = None
    files = set()
    for entry in entries:
        name = entry.orig_filename if is_zip else entry.name
        parts = member_parts(name)
        directory = entry.is_dir() if is_zip else entry.isdir()
        if is_zip:
            mode = stat.S_IFMT(entry.external_attr >> 16)
            regular = mode in (0, stat.S_IFREG) and not directory
            require(not (entry.external_attr & 0x400), f"Archive reparse point: {name}")
            require(not directory or mode in (0, stat.S_IFDIR), f"Invalid directory: {name}")
        else:
            regular = entry.isfile() and entry.type in (tarfile.REGTYPE, tarfile.AREGTYPE)
        require(regular or directory, f"Archive links and special files are unsupported: {name}")
        if root is None:
            root = parts[0]
            require(re.fullmatch("Python-" + VERSION, root), f"Unsupported archive root: {root}")
        require(parts[0] == root, f"Archive must have one CPython root: {name}")
        require(directory or len(parts) > 1, f"Expected a source directory: {name}")
        lowered = tuple(part.casefold() for part in parts)
        require(lowered not in seen_members, f"Duplicate archive entry: {name}")
        seen_members.add(lowered)
        for size in range(1, len(parts) + 1):
            prefix = lowered[:size]
            identity = (parts[:size], size < len(parts) or directory)
            require(
                known_paths.setdefault(prefix, identity) == identity,
                f"Archive path conflicts on Windows: {name}",
            )
        require(not any(lowered[1:1 + len(path)] == path for path in STALE),
                f"Archive contains prior build output: {name}")
        if regular:
            files.add("/".join(parts[1:]))
        yield entry, parts, directory
    require(root is not None, "Source archive is empty")
    require(set(SOURCE_FILES) <= files, f"Archive is missing source files: {set(SOURCE_FILES) - files}")


@contextmanager
def verified_source(stream, archive_name, expected):
    require(re.fullmatch(r"[a-fA-F0-9]{64}", expected), "Expected SHA-256 must have 64 hex digits")
    name = archive_name.lower()
    require(name.endswith((".tar.xz", ".tar.gz", ".tgz", ".zip")),
            "Source archive must be .tar.xz, .tar.gz, .tgz, or .zip")
    actual = digest(stream)
    require(actual == expected.lower(), f"Source SHA-256 mismatch (got {actual})")
    stream.seek(0)
    is_zip = name.endswith(".zip")
    with (zipfile.ZipFile(stream) if is_zip else tarfile.open(fileobj=stream, mode="r:*")) as archive:
        read_file = archive.open if is_zip else archive.extractfile
        members = list(source_members(archive, is_zip))
        root = members[0][1][0]
        version = root.removeprefix("Python-")
        header_member = next(entry for entry, parts, _ in members if parts[1:] == ("Include", "patchlevel.h"))
        with read_file(header_member) as header_stream:
            header = header_stream.read(64 * 1024).decode("utf-8")
        fields = [re.search(rf"^\s*#define\s+PY_{field}_VERSION\s+(\d+)\b", header, re.M)
                  for field in ("MAJOR", "MINOR", "MICRO")]
        require(all(fields) and ".".join(field[1] for field in fields) == version
                and re.search(r"^\s*#define\s+PY_RELEASE_LEVEL\s+PY_RELEASE_LEVEL_FINAL\b", header, re.M),
                "Archive root does not match the final version in Include/patchlevel.h")
        record = {"archiveName": archive_name, "expectedSha256": expected.lower(),
                  "actualSha256": actual, "verification": "sha256-matched", "version": version}
        yield record, members, read_file


def inspect_source(archive_path, expected):
    """Report the target to the GUI without preparing or building a source tree."""
    with archive_path.open("rb") as stream, verified_source(stream, archive_path.name, expected) as inspection:
        return inspection[0]


def intake(archive_path, expected, workspace, venv_name):
    require(re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]{0,63}", venv_name),
            "Use a simple documentation venv name")
    member_parts(venv_name)
    require(not workspace.exists(), f"Workspace already exists: {workspace}")
    workspace.mkdir()
    # Hash and extract the same private snapshot, using the same open handle.
    snapshot = workspace / "source-archive"
    with snapshot.open("x+b") as copy, archive_path.open("rb") as original:
        shutil.copyfileobj(original, copy, length=1024 * 1024)
        copy.seek(0)
        with verified_source(copy, archive_path.name, expected) as (record, members, read_file):
            root = members[0][1][0]
            require(
                all(len(parts) == 1 or parts[1].casefold() != venv_name.casefold()
                    for _, parts, _ in members),
                "Archive already contains the documentation venv",
            )
            for entry, parts, directory in members:
                target = workspace.joinpath(*parts)
                if directory:
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with read_file(entry) as stream, target.open("xb") as output:
                        shutil.copyfileobj(stream, output, length=1024 * 1024)
    return dict(record, sourcePath=str(workspace / root))


def plain_file(path):
    if not path.is_file() or path.is_symlink():
        return False
    info = path.stat(follow_symlinks=False)
    return not (getattr(info, "st_file_attributes", 0) & 0x400) and info.st_size > 0


def flat_files(directory, skip_evidence=False):
    require(directory.is_dir() and not directory.is_symlink()
            and not (getattr(directory.stat(follow_symlinks=False), "st_file_attributes", 0) & 0x400),
            f"Expected ordinary artifact directory: {directory}")
    files = {}
    for path in directory.iterdir():
        if skip_evidence and path.name == "_evidence":
            continue
        member_parts(path.name)
        require(plain_file(path), f"Expected a nonempty ordinary artifact: {path}")
        require(path.name.casefold() not in files, f"Duplicate artifact name: {path.name}")
        files[path.name.casefold()] = path
    require(files, f"No artifacts in {directory}")
    return files


def stage_output(source, staged):
    files = flat_files(source)
    staged.mkdir()
    for path in files.values():
        shutil.copyfile(path, staged / path.name)


def amd64(stream, label):
    head = stream.read(64)
    require(len(head) == 64 and head.startswith(b"MZ"), f"Invalid PE header: {label}")
    offset, = struct.unpack_from("<I", head, 60)
    stream.seek(offset)
    require(stream.read(6) == b"PE\0\0\x64\x86", f"Expected AMD64 PE: {label}")


def check_binary_packages(files, version, runtime):
    require(re.fullmatch(VERSION, version), f"Unsupported artifact version: {version}")
    bundle = f"python-{version}-amd64"
    embed = f"python-{version}-embed-amd64.zip"
    nuget = f"python.{version}.nupkg"
    required = {bundle + ".exe", bundle + ".wixpdb", embed, nuget}
    for component in COMPONENTS:
        required.update({component + ".msi", component + ".wixpdb"})
    require(required <= files.keys(), f"Missing required artifacts: {sorted(required - files.keys())}")
    require(all(name in required or name.endswith((".msi", ".wixpdb")) for name in files),
            "Release contains an unexpected artifact")
    for name in files:
        if name.endswith(".msi"):
            require(name.removesuffix(".msi") + ".wixpdb" in files, f"Missing WiX symbols for {name}")
    tag = "".join(version.split(".")[:2])
    binaries = {"python.exe": runtime, f"python{tag}.dll": runtime.with_name(f"python{tag}.dll")}
    runtime_hashes = {}
    for binary, path in binaries.items():
        require(plain_file(path), f"Missing built runtime file: {path}")
        with path.open("rb") as stream:
            amd64(stream, str(path))
            stream.seek(0)
            runtime_hashes[binary] = digest(stream)

    def check_runtime_members(archive, prefix):
        for binary, expected in runtime_hashes.items():
            member = prefix + binary
            with archive.open(member) as stream:
                require(digest(stream) == expected, f"Packaged runtime differs from this build: {member}")

    with zipfile.ZipFile(files[embed]) as archive:
        require(archive.testzip() is None, f"Corrupt embedded package: {embed}")
        require({f"python{tag}._pth", f"python{tag}.zip"} <= set(archive.namelist()),
                "Embedded package has the wrong Python version")
        check_runtime_members(archive, "")
    with zipfile.ZipFile(files[nuget]) as archive:
        require(archive.testzip() is None, f"Corrupt NuGet package: {nuget}")
        manifests = [name for name in archive.namelist() if name.endswith(".nuspec")]
        require(len(manifests) == 1, "Expected one NuGet manifest")
        metadata = ET.fromstring(archive.read(manifests[0]))
        require(metadata.findtext(".//{*}version") == version
                and metadata.findtext(".//{*}id") == "python", "Wrong NuGet identity")
        check_runtime_members(archive, "tools/")


def check_bundle_payloads(staged, manifest):
    files = flat_files(staged)
    root = ET.parse(manifest).getroot()
    require(root.tag.rsplit("}", 1)[-1] == "BurnManifest", "Expected a WiX Burn manifest")
    payload_nodes = root.findall("./{*}Payload")
    payloads = {node.attrib["Id"]: node for node in payload_nodes}
    require(len(payloads) == len(payload_nodes), "Duplicate Burn payload ID")
    packages = root.findall("./{*}Chain/{*}MsiPackage")
    require(packages, "No MSI packages in the Burn chain")
    external = set()
    referenced_msi = set()
    for package in packages:
        refs = [node.get("Id") for node in package.findall("./{*}PayloadRef")]
        require(refs and all(ref in payloads for ref in refs), "Unresolved MSI payload reference")
        referenced_msi.update(ref for ref in refs if payloads[ref].get("FilePath", "").lower().endswith(".msi"))
        require(any(ref in referenced_msi for ref in refs), "MSI package has no MSI payload")
    require(referenced_msi, "No MSI payloads in the Burn chain")
    # Validate all external payloads, including those outside the MSI chain.
    seen_msi = set()
    for identity, payload in payloads.items():
        packaging = payload.get("Packaging")
        if packaging != "external" and identity not in referenced_msi:
            continue
        name = payload.get("FilePath", "").lower()
        require(len(member_parts(name)) == 1, f"Expected a flat Burn payload: {name}")
        require(packaging in {"embedded", "external"}, f"Unsupported Burn packaging for {name}")
        if identity in referenced_msi:
            seen_msi.add(name)
        if packaging == "external":
            external.add(name)
        if packaging == "embedded" and name == "launcher.msi" and name not in files:
            continue  # The x86 launcher is embedded in the amd64 bundle.
        require(name in files, f"Missing {packaging} Burn payload: {name}")
        path = files[name]
        expected = payload.get("Hash", "")
        algorithm = {40: "sha1", 64: "sha256"}.get(len(expected))
        require(algorithm and re.fullmatch(r"[0-9A-Fa-f]+", expected)
                and path.stat().st_size == int(payload.get("FileSize", "-1"))
                and file_digest(path, algorithm) == expected.lower(),
                f"Burn payload digest or size mismatch: {name}")
    require({name + ".msi" for name in COMPONENTS} <= seen_msi,
            "Burn chain does not reference all required MSI components")
    require(all(name in seen_msi for name in files if name.endswith(".msi")),
            "Staged MSI is absent from the Burn chain")
    require(external, "No external payloads found in the Burn manifest")
    return sorted(external)


def check_release_zip(staged, release_zip):
    files = flat_files(staged, skip_evidence=True)
    with zipfile.ZipFile(release_zip) as archive:
        entries = archive.infolist()
        require(len(entries) == len(files), "Release ZIP inventory size mismatch")
        hashes = {}
        for entry in entries:
            name = entry.orig_filename
            require(len(member_parts(name)) == 1 and not entry.is_dir() and name.lower() in files,
                    f"Unexpected release ZIP member: {name}")
            path = files[name.lower()]
            require(path.name == name and name not in hashes and entry.file_size == path.stat().st_size,
                    f"Release ZIP name or size mismatch: {name}")
            with archive.open(entry) as stream:
                hashes[name] = digest(stream)
            require(hashes[name] == file_digest(path), f"Release ZIP digest mismatch: {name}")
    return {"artifactSha256": hashes, "zipSha256": file_digest(release_zip)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, arguments in {
        "inspect-source": ("archive_path", "expected"),
        "intake": ("archive_path", "expected", "workspace", "venv_name"),
        "stage": ("source", "staged"),
        "packages": ("staged", "version", "runtime"),
        "payloads": ("staged", "manifest"),
        "zip": ("staged", "release_zip"),
    }.items():
        command = commands.add_parser(name)
        for arg in arguments:
            command.add_argument(arg, type=str if arg in {"expected", "venv_name", "version"} else Path)
    args = parser.parse_args()
    try:
        if args.command == "inspect-source":
            print(json.dumps(inspect_source(args.archive_path, args.expected)))
        elif args.command == "intake":
            print(json.dumps(intake(args.archive_path, args.expected, args.workspace, args.venv_name)))
        elif args.command == "stage":
            stage_output(args.source, args.staged)
        elif args.command == "packages":
            check_binary_packages(flat_files(args.staged), args.version, args.runtime)
        elif args.command == "payloads":
            print(json.dumps(check_bundle_payloads(args.staged, args.manifest)))
        elif args.command == "zip":
            print(json.dumps(check_release_zip(args.staged, args.release_zip)))
    except (OSError, ValueError, RuntimeError, tarfile.TarError, zipfile.BadZipFile,
            ET.ParseError, KeyError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
