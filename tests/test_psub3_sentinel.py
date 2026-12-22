"""Local PSUB3-C contract tests. No hosted dispatch or CPython build."""

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from test_psub3_preflight import context, decision
from approval import OPERATOR_WORKFLOW, TARGET_CATALOG, digest, request_record, reviewer_for, verified_record
from payload import gpg, primary_fingerprints
from preflight import PreflightError, check_disk, gather, run_workspace
from sentinel import extract_crt, validate_candidate


class SentinelTests(unittest.TestCase):
    def build_context(self, **changes):
        return {**context(
            PSUB_PROFILE="windows-sentinel", PSUB_SENTINEL_ENABLED="true",
            GITHUB_WORKFLOW_REF=OPERATOR_WORKFLOW,
            PSUB_TARGET_VERSION="3.13.18",
            PSUB_RECIPIENT_FINGERPRINT="A" * 40,
            PSUB_RECIPIENT_KEY="-----BEGIN PGP PUBLIC KEY BLOCK-----\nfixture",
        ), **changes}

    def request(self):
        return request_record(self.build_context(), "build")

    def test_request_binds_inputs_and_has_no_release_path(self):
        env = context(PSUB_PROFILE="windows-sentinel", PSUB_WINDOWS_ENABLED="true")
        with self.assertRaisesRegex(ValueError, "sentinel is disabled"):
            request_record(env, "build")
        with self.assertRaisesRegex(ValueError, "promotion"):
            request_record({**env, "PSUB_SENTINEL_ENABLED": "true"}, "release")
        record = self.request()
        self.assertEqual((record["target"], record["bootstrap"]), ("3.13.18 x64", "3.14.11"))
        self.assertEqual(record["sentinel"]["crt"]["version"], "14.52.37029.0")
        self.assertEqual(record["sentinel"]["diskGiB"]["reserve"], {"os": 2, "work": 4})

    def test_operator_version_resolves_to_qualified_inputs(self):
        record = self.request()
        self.assertEqual(record["targetVersion"], "3.13.18")
        self.assertEqual((record["architecture"], record["buildMode"]), ("x64", "standard"))
        self.assertEqual((record["runner"], record["bootstrapArchitecture"]), ("windows-2022", "x64"))
        self.assertEqual(record["sourceSha256"], "abb0102e6d4ae027509bcb82327d9dd85515b44a3ba8ad538cfc5e9847029f68")
        self.assertEqual(record["manifestSha256"], "299ca415e3b6e50af36ccfa8222078fd45d66a8a3910001b463b0294b1b94326")
        self.assertEqual(record["sentinel"]["sourceSigner"], "7169605F62C751356D054A26A821E680E5FA6305")
        self.assertEqual(record["sentinel"]["sdk"], "10.0.26100.0")
        self.assertEqual(record["qualification"]["run"], "50896971070")
        self.assertEqual(record["catalogSha256"], digest(TARGET_CATALOG))

    def test_operator_build_uses_the_selected_approval_policy(self):
        independent = self.request()
        self.assertEqual(independent["environment"], "psub3-build")
        with self.assertRaisesRegex(ValueError, "Independent reviewer"):
            reviewer_for([decision(independent, "abc", "operator")], independent, "abc")

        for configured_operator in ("", "someone-else"):
            with self.subTest(configured_operator=configured_operator), self.assertRaisesRegex(
                ValueError, "Solo pilot is not authorized",
            ):
                request_record(self.build_context(PSUB_MODE="solo", PSUB_SOLO_OPERATOR=configured_operator), "build")

        solo = request_record(self.build_context(PSUB_MODE="solo", PSUB_SOLO_OPERATOR="operator"), "build")
        self.assertEqual(solo["environment"], "psub3-build-solo")
        self.assertIsNone(reviewer_for([decision(independent, "abc")], solo, "abc"))
        with self.assertRaisesRegex(ValueError, "Unexpected solo reviewer"):
            reviewer_for([decision(solo, "abc")], solo, "abc")
        with self.assertRaisesRegex(ValueError, "did not bind"):
            reviewer_for([decision(solo, "abc", "operator")], solo, "def")
        self.assertEqual(reviewer_for([decision(solo, "abc", "operator")], solo, "abc"), "operator")

    def test_rejects_nonfinal_unknown_disabled_and_unqualified_targets(self):
        for version in ("", "v3.13.18", "3.13.18rc1", "3.13.18\n", "3.13.018"):
            with self.subTest(version=version), self.assertRaisesRegex(ValueError, "exact final"):
                request_record(self.build_context(PSUB_TARGET_VERSION=version), "build")
        for version in ("3.11.18", "3.12.17", "3.13.19"):
            with self.subTest(version=version), self.assertRaisesRegex(ValueError, "Unknown build target"):
                request_record(self.build_context(PSUB_TARGET_VERSION=version), "build")
        baseline = json.loads(TARGET_CATALOG.read_bytes())
        with tempfile.TemporaryDirectory() as work, patch("approval.TARGET_CATALOG", Path(work) / "targets.json") as catalog:
            for change, error in (({"enabled": False}, "disabled"),
                                  ({"qualification": {}}, "no qualification"),
                                  ({"manifestSha256": "0" * 64}, "manifest differs")):
                target = {**baseline["3.13.18"], **change}
                catalog.write_text(json.dumps({"3.13.18": target}), encoding="utf-8")
                with self.subTest(change=change), self.assertRaisesRegex(ValueError, error):
                    self.request()

    def test_changed_catalog_cannot_reuse_a_build_approval(self):
        approved = self.request()
        baseline = json.loads(TARGET_CATALOG.read_bytes())
        with tempfile.TemporaryDirectory() as work:
            request = Path(work) / "build.json"
            request.write_text(json.dumps(approved), encoding="utf-8")
            checksum = digest(request)
            history = [decision(approved, checksum)]
            self.assertEqual(reviewer_for(history, approved, checksum), "reviewer")
            self.assertEqual(verified_record(request, checksum, self.request()), approved)

            catalog = Path(work) / "targets.json"
            baseline["3.13.18"]["sentinel"]["diskGiB"]["reserve"]["work"] = 5
            catalog.write_text(json.dumps(baseline), encoding="utf-8")
            with patch("approval.TARGET_CATALOG", catalog):
                current = self.request()
            with self.assertRaisesRegex(ValueError, "immutable inputs"):
                verified_record(request, checksum, current)
            request.write_text(json.dumps(current), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "did not bind"):
                reviewer_for(history, current, digest(request))

    def test_disk_floors_and_reserves_apply_per_volume(self):
        report = {"request": self.request(), "volumes": {"os": "C:", "work": "D:"}}
        for phase, limits in report["request"]["sentinel"]["diskGiB"].items():
            exact = {"C:": limits["os"] * 2**30, "D:": limits["work"] * 2**30}
            check_disk(exact, report, phase)
            for letter in exact:
                with self.subTest(phase=phase, volume=letter), self.assertRaises(PreflightError):
                    check_disk({**exact, letter: exact[letter] - 1}, report, phase)

    def assert_late_reserve_failure_uploads_diagnostics(self, phase):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            recipient = root / "recipient"
            recipient.mkdir(mode=0o700)
            gpg(recipient, "--pinentry-mode", "loopback", "--passphrase", "",
                "--quick-generate-key", "PSUB reserve failure fixture", "rsa2048", "encr", "1d")
            fingerprint, = primary_fingerprints(gpg(recipient, "--with-colons", "--list-keys"))
            key = gpg(recipient, "--armor", "--export", fingerprint).decode()
            request = {**self.request(), "recipientFingerprint": fingerprint}
            sufficient = {"C:": 10 * 2**30, "D:": 12 * 2**30}
            low = {**sufficient, "D:": 4 * 2**30 - 1}
            samples = [sufficient, low] if phase == "afterPackaging" else [sufficient, sufficient, low]
            report = {"request": request, "volumes": {"os": "C:", "work": "D:"},
                      "passes": [{"minimum": sufficient}]}
            destination = root / "upload" / "evidence.zip.gpg"
            outputs = root / "outputs"
            candidate = root / "candidate.zip"
            candidate.write_bytes(b"fixture candidate")
            evidence = root / "evidence"
            evidence.mkdir()
            (evidence / "summary.txt").write_bytes(b"fixture build evidence")

            def fixture_build(_request, work_root, _report, _volumes, _provisioned):
                (work_root / "logs" / "build.log").write_bytes(b"private fixture log")
                return candidate, evidence

            with patch.dict(os.environ, {"PSUB_RECIPIENT_KEY": key, "GITHUB_OUTPUT": str(outputs)}), \
                 patch("preflight.sample_disk", side_effect=samples), patch("preflight.provision"):
                with self.assertRaisesRegex(PreflightError, "work volume below 4 GiB"):
                    run_workspace(request, destination, root, report, sufficient, fixture_build)
            self.assertEqual(outputs.read_text().strip(), "encrypted_evidence=true")
            self.assertEqual(list(destination.parent.iterdir()), [destination])
            self.assertFalse((root / "qualification.zip").exists())
            decrypted = root / "local-decryption.zip"
            gpg(recipient, "--output", decrypted, "--decrypt", destination)
            with ZipFile(decrypted) as archive:
                status = json.loads(archive.read("disk-and-image.json"))
                self.assertEqual(status["status"], "failed")
                self.assertEqual(status["diskReserveFailure"], phase)
                self.assertEqual(status[phase], low)
                self.assertEqual(archive.read("logs/build.log"), b"private fixture log")
                self.assertFalse(any(name.startswith("candidate/") for name in archive.namelist()))

    def test_reserve_breach_after_packaging_uploads_encrypted_diagnostics(self):
        self.assert_late_reserve_failure_uploads_diagnostics("afterPackaging")

    def test_reserve_breach_after_encryption_uploads_encrypted_diagnostics(self):
        self.assert_late_reserve_failure_uploads_diagnostics("afterEncryption")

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
            record = {"buildId": request["id"], "targetVersion": "3.13.18", "bootstrapVersion": "Python 3.14.11",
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

    def test_311_inventory_requires_both_tools_installer_files(self):
        from test_psub4_bootstrap_qualification import qualification_context

        request = request_record(qualification_context(PSUB_TARGET_VERSION="3.11.18"), "build")
        inventory = request["sentinel"]["inventory"]
        with tempfile.TemporaryDirectory() as work:
            release_root = Path(work)
            release = release_root / "one" / "artifacts"
            evidence = release / "_evidence"
            evidence.mkdir(parents=True)
            for name in ("artifact-sha256.txt", "pip-freeze.txt", "summary.html", "summary.txt"):
                (evidence / name).write_bytes(b"fixture")
            candidate = release.parent / "release.zip"
            candidate.write_bytes(b"fixture")
            receipt = release_root / "receipt.json"
            receipt.write_text(json.dumps({
                "buildId": request["id"], "targetVersion": "3.11.18", "bootstrapVersion": "Python 3.14.11",
                "result": "success", "stage": "complete", "exitCode": 0,
                "releaseDirectory": str(release), "releaseZip": str(candidate),
            }), encoding="utf-8")
            artifacts = dict.fromkeys(inventory["artifactNames"], "fixture")
            self.assertEqual(len(artifacts), 50)
            self.assertIn("tools.msi", artifacts)
            metadata = {
                "RepoCommit": request["commit"], "RepoDirty": False, "SourceVersion": "3.11.18",
                "SourceVerification": {"actualSha256": request["sourceSha256"]},
                "ArtifactValidation": {"targetVersion": "3.11.18", "architecture": "x64",
                                       "artifactSha256": artifacts, "externalPayloads": inventory["externalPayloads"],
                                       "zipSha256": digest(candidate)},
            }
            metadata_path = evidence / "build-metadata.json"
            metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
            self.assertEqual(validate_candidate(request, release_root, receipt), (candidate, evidence))
            artifacts["other.wixpdb"] = artifacts.pop("tools.wixpdb")
            metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
            with self.assertRaisesRegex(PreflightError, "reviewed target profile"):
                validate_candidate(request, release_root, receipt)


if __name__ == "__main__":
    unittest.main()
