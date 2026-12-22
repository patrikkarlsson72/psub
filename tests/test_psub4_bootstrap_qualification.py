"""Local fixtures for the candidate-only request and provisioning handoff."""

import json
from subprocess import run
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_psub3_preflight import context, decision
from approval import (BOOTSTRAP_CANDIDATE, BOOTSTRAP_QUALIFICATION, OPERATOR_WORKFLOW, QUALIFICATION_311,
                      QUALIFICATION_WORKFLOW, TARGET_CATALOG,
                      digest, request_bytes, request_record, reviewer_for)
from preflight import provision


def qualification_context(**changes):
    return {
        **context(PSUB_PROFILE=BOOTSTRAP_QUALIFICATION, GITHUB_WORKFLOW_REF=QUALIFICATION_WORKFLOW,
                  PSUB_BOOTSTRAP_QUALIFICATION_ENABLED="true", PSUB_TARGET_VERSION="3.13.18",
                  PSUB_RECIPIENT_FINGERPRINT="A" * 40,
                  PSUB_RECIPIENT_KEY="-----BEGIN PGP PUBLIC KEY BLOCK-----\nfixture"),
        **changes,
    }


def operator_context(**changes):
    return qualification_context(**{
        "PSUB_PROFILE": "windows-sentinel", "GITHUB_WORKFLOW_REF": OPERATOR_WORKFLOW,
        "PSUB_SENTINEL_ENABLED": "true", "PSUB_BOOTSTRAP_QUALIFICATION_ENABLED": "false",
        "PSUB_TARGET_VERSION": "3.13.18", **changes,
    })


class BootstrapQualificationTests(unittest.TestCase):
    def test_windows_checkout_preserves_qualification_profile_bytes(self):
        repository = Path(__file__).resolve().parents[1]
        profile_dir = Path(".github/psub")
        profiles = {path.relative_to(repository): path.read_bytes()
                    for path in sorted((repository / profile_dir).glob("qualification-*.json"))}
        self.assertIn(QUALIFICATION_311, profiles)
        profiles[profile_dir / "qualification-future-fixture.json"] = b'{\n  "fixture": true\n}\n'

        with tempfile.TemporaryDirectory() as work:
            checkout = Path(work)
            git = ["git", "-C", str(checkout), "-c", "core.autocrlf=true"]
            run([*git, "init", "--quiet"], check=True, capture_output=True)
            (checkout / ".gitattributes").write_bytes((repository / ".gitattributes").read_bytes())
            (checkout / profile_dir).mkdir(parents=True)
            for path, content in profiles.items():
                (checkout / path).write_bytes(content)
            paths = [path.as_posix() for path in profiles]
            run([*git, "add", "--", ".gitattributes", *paths], check=True, capture_output=True)
            for path in profiles:
                (checkout / path).unlink()
            run([*git, "checkout", "--", *paths], check=True, capture_output=True)
            for path, content in profiles.items():
                with self.subTest(profile=path):
                    self.assertEqual((checkout / path).read_bytes(), content)

    def test_312_operator_uses_the_qualified_inputs(self):
        record = request_record(qualification_context(PSUB_TARGET_VERSION="3.12.16"), "build")
        self.assertEqual((record["targetVersion"], record["bootstrap"]), ("3.12.16", "3.14.11"))
        self.assertNotIn("qualification", record)
        self.assertEqual(record["baselineQualification"]["commit"], "8c43234f78a5f9b4edcc6357f6082fbc2950be8e")
        self.assertEqual(record["bootstrapQualification"], request_record(operator_context(), "build")["bootstrapQualification"])
        policy = record["sentinel"]
        self.assertEqual((policy["crt"]["source"], policy["crt"]["version"]), ("visual-studio", "14.44.35211.0"))
        self.assertEqual(len(policy["inventory"]["artifactNames"]), 48)
        self.assertEqual(len(policy["inventory"]["externalPayloads"]), 12)
        operator = request_record(operator_context(PSUB_TARGET_VERSION="3.12.16"), "build")
        self.assertEqual(operator["qualification"]["run"], "50913298772")
        self.assertEqual(operator["qualification"]["qualificationProfileSha256"], record["qualificationProfileSha256"])
        for field in ("bootstrapQualification", "sentinel", "baselineQualification", "sourceSha256"):
            self.assertEqual(operator[field], record[field])
        with tempfile.TemporaryDirectory() as work:
            profile = Path(work) / "qualification.json"
            original = Path(".github/psub/qualification-3.12.16.json").read_bytes()
            profile.write_bytes(original + b"\n")
            with patch("approval.QUALIFICATION_312", profile), self.assertRaisesRegex(
                ValueError, "inputs differ from the approved qualification",
            ):
                request_record(operator_context(PSUB_TARGET_VERSION="3.12.16"), "build")
        for version in ("", "3.11.19", "3.12.17"):
            with self.subTest(version=version), self.assertRaisesRegex(ValueError, "Unknown bootstrap qualification target"):
                request_record(qualification_context(PSUB_TARGET_VERSION=version), "build")

    def test_311_operator_uses_the_qualified_inputs(self):
        record = request_record(qualification_context(PSUB_TARGET_VERSION="3.11.18"), "build")
        self.assertEqual((record["targetVersion"], record["architecture"], record["bootstrap"]),
                         ("3.11.18", "x64", "3.14.11"))
        self.assertEqual(record["qualificationProfileSha256"], digest(QUALIFICATION_311))
        self.assertEqual(record["bootstrapQualification"]["candidateSha256"], digest(BOOTSTRAP_CANDIDATE))
        self.assertNotIn("qualification", record)
        env = operator_context(PSUB_TARGET_VERSION="3.11.18")
        operator = request_record(env, "build")
        self.assertEqual(operator["qualification"]["run"], "51064589136")
        self.assertEqual(operator["qualification"]["qualificationProfileSha256"], record["qualificationProfileSha256"])
        for field in ("bootstrapQualification", "sentinel", "baselineQualification", "sourceSha256"):
            self.assertEqual(operator[field], record[field])
        with tempfile.TemporaryDirectory() as work:
            catalog = Path(work) / "targets.json"
            previous = json.loads(TARGET_CATALOG.read_bytes())
            qualification = previous["3.11.18"]["qualification"]
            with patch("approval.TARGET_CATALOG", catalog):
                for field, value in (("run", "50913298772"), ("qualificationProfileSha256", "0" * 64),
                                     ("bootstrapManifestSha256", "0" * 64)):
                    previous["3.11.18"]["qualification"] = {**qualification, field: value}
                    catalog.write_text(json.dumps(previous), encoding="utf-8")
                    with self.subTest(field=field), self.assertRaisesRegex(ValueError, "inputs differ"):
                        request_record(env, "build")

    def test_candidate_request_is_fixed_and_keeps_operator_target_qualified(self):
        record = request_record(qualification_context(), "build")
        self.assertEqual((record["targetVersion"], record["bootstrap"], record["architecture"]),
                         ("3.13.18", "3.14.11", "x64"))
        self.assertNotIn("qualification", record)
        pins = record["bootstrapQualification"]
        candidate = json.loads(BOOTSTRAP_CANDIDATE.read_bytes())
        self.assertEqual(pins["candidateSha256"], digest(BOOTSTRAP_CANDIDATE))
        self.assertEqual(pins["source"], "nuget")
        self.assertEqual(pins["package"], candidate["hostedPackage"])
        self.assertEqual(pins["pythonExeSha256"], candidate["pythonExeSha256"])
        self.assertEqual(pins["pythonDllSha256"], candidate["pythonDllSha256"])
        normal = request_record(operator_context(), "build")
        self.assertEqual(normal["bootstrap"], "3.14.11")
        self.assertEqual(normal["qualification"]["run"], "50896971070")
        self.assertEqual(normal["baselineQualification"]["run"], "50810109686")
        self.assertEqual(normal["bootstrapQualification"], pins)
        with self.assertRaisesRegex(ValueError, "operator workflow"):
            request_record(operator_context(GITHUB_WORKFLOW_REF=QUALIFICATION_WORKFLOW), "build")

    def test_requires_dedicated_enabled_first_dispatch_and_build_gate(self):
        for change in (
            {"PSUB_BOOTSTRAP_QUALIFICATION_ENABLED": "false", "PSUB_SENTINEL_ENABLED": "true"},
            {"GITHUB_WORKFLOW_REF": QUALIFICATION_WORKFLOW.replace("psub4-bootstrap-qualification", "psub4-build")},
            {"GITHUB_RUN_ATTEMPT": "2"},
            {"GITHUB_REF_PROTECTED": "false"},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                request_record(qualification_context(**change), "build")
        with self.assertRaisesRegex(ValueError, "promotion"):
            request_record(qualification_context(), "release")

    def test_candidate_pin_change_blocks_new_requests(self):
        approved = request_record(qualification_context(), "build")
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "build.json"
            path.write_bytes(request_bytes(approved))
            sha = digest(path)
            history = [decision(approved, sha)]
            self.assertEqual(reviewer_for(history, approved, sha), "reviewer")
            candidate_path = Path(work) / "candidate.json"
            candidate = json.loads(BOOTSTRAP_CANDIDATE.read_bytes())
            candidate["pythonExeSha256"] = "0" * 64
            candidate_path.write_text(json.dumps(candidate), encoding="utf-8")
            with patch("approval.BOOTSTRAP_CANDIDATE", candidate_path):
                for env in (qualification_context(), operator_context()):
                    with self.assertRaisesRegex(ValueError, "differs from the qualified input"):
                        request_record(env, "build")

    def test_provisioning_receives_the_exact_approved_operator_request_bytes(self):
        record = request_record(operator_context(), "build")
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            logs = root / "logs"
            logs.mkdir()

            def measure(command, *_args):
                self.assertIn("-HostedBootstrap", command)
                self.assertEqual(command[-2], "-BootstrapQualificationRequest")
                self.assertEqual(Path(command[-1]).read_bytes(), request_bytes(record))
                receipt = root / "work" / "runs" / "one" / "evidence.json"
                receipt.parent.mkdir(parents=True)
                receipt.write_text('{"status":"passed","exitCode":0}', encoding="utf-8")
                return {"exitCode": 0}

            with (
                patch("preflight.windows_command", return_value=["powershell.exe"]),
                patch("preflight.measured_command", side_effect=measure),
            ):
                provision(root / "work", logs, [], {"request": record, "passes": []}, 1)
