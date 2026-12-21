"""Local fixtures for the candidate-only request and provisioning handoff."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_psub3_preflight import context, decision
from approval import (BOOTSTRAP_CANDIDATE, BOOTSTRAP_QUALIFICATION, QUALIFICATION_WORKFLOW,
                      digest, request_bytes, request_record, reviewer_for, verified_record)
from preflight import provision


def qualification_context(**changes):
    return {
        **context(PSUB_PROFILE=BOOTSTRAP_QUALIFICATION, GITHUB_WORKFLOW_REF=QUALIFICATION_WORKFLOW,
                  PSUB_BOOTSTRAP_QUALIFICATION_ENABLED="true", PSUB_TARGET_VERSION="3.12.16",
                  PSUB_RECIPIENT_FINGERPRINT="A" * 40,
                  PSUB_RECIPIENT_KEY="-----BEGIN PGP PUBLIC KEY BLOCK-----\nfixture"),
        **changes,
    }


class BootstrapQualificationTests(unittest.TestCase):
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
        normal = request_record(qualification_context(PSUB_PROFILE="windows-sentinel",
                                                      PSUB_SENTINEL_ENABLED="true",
                                                      PSUB_TARGET_VERSION="3.13.18"), "build")
        self.assertEqual(normal["bootstrap"], "3.14.10")
        self.assertEqual(normal["qualification"], record["baselineQualification"])
        self.assertNotIn("bootstrapQualification", normal)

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

    def test_candidate_pin_change_invalidates_request_and_review(self):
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
                changed = request_record(qualification_context(), "build")
            with self.assertRaisesRegex(ValueError, "immutable inputs"):
                verified_record(path, sha, changed)
            path.write_bytes(request_bytes(changed))
            with self.assertRaisesRegex(ValueError, "did not bind"):
                reviewer_for(history, changed, digest(path))

    def test_provisioning_receives_the_exact_approved_request_bytes(self):
        record = request_record(qualification_context(), "build")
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
