"""Portable acceptance fixtures for the Windows release validator."""

import hashlib
import importlib.util
import io
import struct
import tarfile
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path


spec = importlib.util.spec_from_file_location(
    "psub_validation", Path(__file__).resolve().parents[1] / "Script" / "psub_validation.py"
)
validation = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validation)
VERSION = "3.12.16"
ROOT = f"Python-{VERSION}"
HEADER = b"""#define PY_MAJOR_VERSION 3
#define PY_MINOR_VERSION 12
#define PY_MICRO_VERSION 16
#define PY_RELEASE_LEVEL PY_RELEASE_LEVEL_FINAL
"""


def write_source(path, extra=(), header=HEADER):
    entries = [
        (f"{ROOT}/{name}", header if name.endswith("patchlevel.h") else b"fixture", None)
        for name in validation.SOURCE_FILES
    ]
    with tarfile.open(path, "w:gz") as archive:
        for name, contents, kind in entries + list(extra):
            info = tarfile.TarInfo(name)
            if kind:
                info.type = kind
                info.linkname = "../../outside"
                archive.addfile(info)
            else:
                info.size = len(contents)
                archive.addfile(info, io.BytesIO(contents))


def pe(machine=0x8664):
    image = bytearray(128)
    image[:2] = b"MZ"
    struct.pack_into("<I", image, 60, 64)
    struct.pack_into("<IH", image, 64, 0x4550, machine)
    return bytes(image)


def write_packages(directory, machine=0x8664):
    directory.mkdir()
    bundle = f"python-{VERSION}-amd64"
    for component in validation.COMPONENTS:
        (directory / (component + ".msi")).write_bytes(component.encode())
        (directory / (component + ".wixpdb")).write_bytes(b"fixture symbols")
    (directory / (bundle + ".exe")).write_bytes(pe(0x14C))  # Burn x86 stub.
    (directory / (bundle + ".wixpdb")).write_bytes(b"fixture symbols")
    with zipfile.ZipFile(directory / f"python-{VERSION}-embed-amd64.zip", "w") as archive:
        for name in ("python.exe", "python312.dll"):
            archive.writestr(name, pe(machine))
        for name in ("python312.zip", "python312._pth"):
            archive.writestr(name, b"fixture")
    with zipfile.ZipFile(directory / f"python.{VERSION}.nupkg", "w") as archive:
        archive.writestr("tools/python.exe", pe())
        archive.writestr("tools/python312.dll", pe())
        archive.writestr("python.nuspec", f"<package><metadata><id>python</id>"
                         f"<version>{VERSION}</version></metadata></package>")


def write_manifest(path, artifacts):
    root = ET.Element("BurnManifest")
    chain = ET.SubElement(root, "Chain")
    for component in validation.COMPONENTS:
        name = component + ".msi"
        content = (artifacts / name).read_bytes()
        ET.SubElement(root, "Payload", Id=component, FilePath=name, FileSize=str(len(content)),
                      Hash=hashlib.sha256(content).hexdigest(),
                      Packaging="external" if component == "ucrt" else "embedded")
        package = ET.SubElement(chain, "MsiPackage")
        ET.SubElement(package, "PayloadRef", Id=component)
    ET.ElementTree(root).write(path)


class SourceIntakeTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.archive = self.root / "source.tar.gz"
        self.workspace = self.root / "run"

    def intake(self, expected=None, workspace=None):
        return validation.intake(self.archive, expected or validation.file_digest(self.archive),
                                 workspace or self.workspace, "doc-venv")

    def test_hash_and_fresh_trees(self):
        write_source(self.archive)
        first = self.intake()
        second = self.intake(workspace=self.root / "another-run")
        self.assertEqual(first["actualSha256"], validation.file_digest(self.archive))
        self.assertEqual(first["version"], VERSION)
        self.assertNotEqual(first["sourcePath"], second["sourcePath"])
        self.assertEqual((self.workspace / ROOT / "Include" / "patchlevel.h").read_bytes(), HEADER)
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.intake()

    def test_wrong_digest_prevents_extraction(self):
        write_source(self.archive)
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            self.intake(expected="f" * 64)
        self.assertFalse((self.workspace / ROOT).exists())

    def test_inspection_reports_verified_target_without_extracting(self):
        write_source(self.archive)
        expected = validation.file_digest(self.archive)
        record = validation.inspect_source(self.archive, expected)
        self.assertEqual(record["version"], VERSION)
        self.assertEqual(record["actualSha256"], expected)
        self.assertEqual(list(self.root.iterdir()), [self.archive])
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            validation.inspect_source(self.archive, "f" * 64)

    def test_rejects_traversal_aliases_links_and_special_files(self):
        invalid = [
            ("../outside", None), ("/outside", None), ("D:/outside", None),
            (f"{ROOT}/Doc/../outside", None), (f"{ROOT}/Doc\\outside", None),
            (f"{ROOT}/Doc/requirements.txt:payload", None),
            (f"{ROOT}/Doc/requirements.txt.", None), (f"{ROOT}/Doc/NUL.txt", None),
            (f"{ROOT}/doc/Requirements.TXT", None), (f"{ROOT}/Doc/requirements.txt", None),
            (f"{ROOT}/Doc/requirements.txt/victim", None),
            (f"{ROOT}/link", tarfile.SYMTYPE), (f"{ROOT}/hardlink", tarfile.LNKTYPE),
            (f"{ROOT}/device", tarfile.CHRTYPE), ("OtherRoot/module", None),
        ]
        for index, (name, kind) in enumerate(invalid):
            with self.subTest(name=name):
                workspace = self.root / f"invalid-{index}"
                write_source(self.archive, [(name, b"bad", kind)])
                with self.assertRaises(ValueError):
                    self.intake(workspace=workspace)
                self.assertFalse((workspace / ROOT).exists())
        self.assertFalse((self.root / "outside").exists())

    def test_rejects_stale_output_and_venv(self):
        for index, name in enumerate(("PCbuild/amd64/en-us/core.msi", "Doc/build/html/index.html",
                                      "externals/windows-installer/wix-314/dark.exe", "DOC-VENV/Scripts/python.exe")):
            with self.subTest(name=name):
                workspace = self.root / f"stale-{index}"
                write_source(self.archive, [(f"{ROOT}/{name}", b"stale", None)])
                with self.assertRaisesRegex(ValueError, "prior build output|documentation venv"):
                    self.intake(workspace=workspace)
                self.assertFalse((workspace / ROOT).exists())

    def test_rejects_wrong_patchlevel(self):
        write_source(self.archive, header=HEADER.replace(b"MICRO_VERSION 16", b"MICRO_VERSION 7"))
        with self.assertRaisesRegex(ValueError, "does not match"):
            self.intake()

    def test_accepts_zip_source_and_rejects_zip_symlink(self):
        self.archive = self.root / "source.zip"
        for link in (False, True):
            with zipfile.ZipFile(self.archive, "w") as archive:
                for name in validation.SOURCE_FILES:
                    archive.writestr(f"{ROOT}/{name}", HEADER if name.endswith("patchlevel.h") else b"test")
                if link:
                    info = zipfile.ZipInfo(f"{ROOT}/Doc/link")
                    info.create_system = 3
                    info.external_attr = 0o120777 << 16
                    archive.writestr(info, "../../escape")
            if link:
                with self.assertRaisesRegex(ValueError, "links and special"):
                    self.intake(workspace=self.root / "zip-with-link")
            else:
                self.assertEqual(self.intake()["version"], VERSION)


class ReleaseValidationTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.artifacts = self.root / "artifacts"
        self.manifest = self.root / "manifest.xml"
        self.release_zip = self.root / "release.zip"
        self.runtime = self.root / "python.exe"
        self.runtime.write_bytes(pe())
        self.runtime.with_name("python312.dll").write_bytes(pe())
        write_packages(self.artifacts)
        write_manifest(self.manifest, self.artifacts)

    def test_package_version_and_architecture(self):
        files = validation.flat_files(self.artifacts)
        validation.check_binary_packages(files, VERSION, self.runtime)
        with self.assertRaisesRegex(ValueError, "Missing required artifacts"):
            validation.check_binary_packages(files, "3.12.99", self.runtime)
        other = self.root / "other"
        write_packages(other, machine=0xAA64)
        with self.assertRaisesRegex(ValueError, "Packaged runtime differs"):
            validation.check_binary_packages(validation.flat_files(other), VERSION, self.runtime)
        self.runtime.write_bytes(pe(0xAA64))
        with self.assertRaisesRegex(ValueError, "Expected AMD64"):
            validation.check_binary_packages(files, VERSION, self.runtime)

    def test_stages_independent_copy(self):
        staged = self.root / "staged"
        validation.stage_output(self.artifacts, staged)
        original = self.artifacts / "ucrt.msi"
        expected = original.read_bytes()
        original.write_bytes(b"changed")
        self.assertEqual((staged / original.name).read_bytes(), expected)

    def test_external_msi_missing_or_changed(self):
        self.assertEqual(validation.check_bundle_payloads(self.artifacts, self.manifest), ["ucrt.msi"])
        path = self.artifacts / "ucrt.msi"
        path.write_bytes(b"URCT")
        with self.assertRaisesRegex(ValueError, "digest or size mismatch"):
            validation.check_bundle_payloads(self.artifacts, self.manifest)
        path.unlink()
        with self.assertRaisesRegex(ValueError, "Missing external Burn payload"):
            validation.check_bundle_payloads(self.artifacts, self.manifest)

    def test_external_unresolved_msi_reference(self):
        tree = ET.parse(self.manifest)
        tree.find(".//PayloadRef").set("Id", "missing")
        tree.write(self.manifest)
        with self.assertRaisesRegex(ValueError, "Unresolved MSI payload"):
            validation.check_bundle_payloads(self.artifacts, self.manifest)

    def test_zip_bytes_names_and_inventory(self):
        def write_zip(modified=None, alias=None, omit=None):
            with zipfile.ZipFile(self.release_zip, "w") as archive:
                for path in self.artifacts.iterdir():
                    if path.name != omit:
                        archive.writestr(alias if path.name == "ucrt.msi" and alias else path.name,
                                         modified if path.name == "ucrt.msi" and modified else path.read_bytes())

        write_zip()
        result = validation.check_release_zip(self.artifacts, self.release_zip)
        self.assertEqual(len(result["artifactSha256"]), 48)
        self.assertEqual(result["zipSha256"], validation.file_digest(self.release_zip))
        for args, message in (({"modified": b"URCT"}, "digest mismatch"),
                              ({"alias": "UCRT.MSI"}, "name or size mismatch"),
                              ({"omit": "ucrt.msi"}, "inventory size mismatch")):
            with self.subTest(args=args):
                write_zip(**args)
                with self.assertRaisesRegex(ValueError, message):
                    validation.check_release_zip(self.artifacts, self.release_zip)


if __name__ == "__main__":
    unittest.main()
