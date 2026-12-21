"""Local PSUB3-C contract tests. No hosted dispatch or CPython build."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from test_psub3_preflight import context
from approval import digest, request_record
from preflight import PreflightError, check_disk, gather
from sentinel import extract_crt, validate_candidate


class SentinelTests(unittest.TestCase):
    def request(self):
        return request_record(context(
            PSUB_PROFILE="windows-sentinel", PSUB_SENTINEL_ENABLED="true",
            PSUB_RECIPIENT_FINGERPRINT="A" * 40,
            PSUB_RECIPIENT_KEY="-----BEGIN PGP PUBLIC KEY BLOCK-----\nfixture",
        ), "build")

    def test_request_binds_inputs_and_has_no_release_path(self):
        env = context(PSUB_PROFILE="windows-sentinel", PSUB_WINDOWS_ENABLED="true")
        with self.assertRaisesRegex(ValueError, "sentinel is disabled"):
            request_record(env, "build")
        with self.assertRaisesRegex(ValueError, "promotion"):
            request_record({**env, "PSUB_SENTINEL_ENABLED": "true"}, "release")
        record = self.request()
        self.assertEqual((record["target"], record["bootstrap"]), ("3.13.18 x64", "3.14.10"))
        self.assertEqual(record["sentinel"]["crt"]["version"], "14.52.37029.0")
        self.assertEqual(record["sentinel"]["diskGiB"]["reserve"], {"os": 2, "work": 4})

    def test_disk_floors_and_reserves_apply_per_volume(self):
        report = {"request": self.request(), "volumes": {"os": "C:", "work": "D:"}}
        for phase, limits in report["request"]["sentinel"]["diskGiB"].items():
            exact = {"C:": limits["os"] * 2**30, "D:": limits["work"] * 2**30}
            check_disk(exact, report, phase)
            for letter in exact:
                with self.subTest(phase=phase, volume=letter), self.assertRaises(PreflightError):
                    check_disk({**exact, letter: exact[letter] - 1}, report, phase)

    def test_crt_requires_matching_container_and_file_digests(self):
        import hashlib
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            fixture = root / "fixture.zip"
            request = self.request()
            crt = request["sentinel"]["crt"]
            with ZipFile(fixture, "w") as archive:
                for name in crt["files"]:
                    archive.writestr(crt["memberRoot"] + name, b"fixture")
            with patch("sentinel.download", side_effect=lambda _, path: path.write_bytes(fixture.read_bytes())):
                with self.assertRaisesRegex(PreflightError, "package SHA-256"):
                    extract_crt(request, root)
                (root / "runtime.vsix").unlink()
                crt["sha256"] = digest(fixture)
                with self.assertRaisesRegex(PreflightError, "file SHA-256"):
                    extract_crt(request, root)
                valid = root / "valid"
                valid.mkdir()
                crt["files"] = dict.fromkeys(crt["files"], hashlib.sha256(b"fixture").hexdigest())
                directory = extract_crt(request, valid)
                self.assertEqual({p.name for p in directory.iterdir()}, crt["files"].keys())

    def test_candidate_packaging_requires_bound_success_and_verified_zip(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            request = self.request()
            release_root = root / "r"
            release = release_root / "one" / "artifacts"
            evidence = release / "_evidence"
            evidence.mkdir(parents=True)
            candidate = release.parent / "release.zip"
            with ZipFile(candidate, "w") as archive:
                archive.writestr("fixture.txt", b"fixture")
            receipt = root / "receipt.json"
            record = {"buildId": request["id"], "targetVersion": "3.13.18", "bootstrapVersion": "Python 3.14.10",
                      "result": "success", "stage": "complete", "exitCode": 0,
                      "releaseDirectory": str(release), "releaseZip": str(candidate)}
            receipt.write_text(json.dumps({**record, "result": "failed"}), encoding="utf-8")
            with self.assertRaisesRegex(PreflightError, "terminal receipt"):
                validate_candidate(request, release_root, receipt)
            receipt.write_text(json.dumps(record), encoding="utf-8")
            files = [f"artifact-{i}" for i in range(48)]
            metadata = {
                "RepoCommit": request["commit"], "RepoDirty": False, "SourceVersion": "3.13.18",
                "SourceVerification": {"actualSha256": request["sourceSha256"]},
                "ArtifactValidation": {"targetVersion": "3.13.18", "architecture": "x64",
                                       "artifactSha256": dict.fromkeys(files, "fixture"),
                                       "externalPayloads": files[:12], "zipSha256": digest(candidate)},
            }
            (evidence / "build-metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
            for name in ("artifact-sha256.txt", "pip-freeze.txt", "summary.html", "summary.txt"):
                (evidence / name).write_bytes(b"fixture")
            selected = validate_candidate(request, release_root, receipt)
            with ZipFile(gather(root, {"request": request}, selected)) as archive:
                self.assertEqual(archive.read("candidate/release.zip"), candidate.read_bytes())
                self.assertIn("build-evidence/build-metadata.json", archive.namelist())
            candidate.write_bytes(b"tampered")
            with self.assertRaisesRegex(PreflightError, "qualification inventory"):
                validate_candidate(request, release_root, receipt)


if __name__ == "__main__":
    unittest.main()
