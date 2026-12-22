"""Exercise the storage approval and S3 boundaries without network access."""

from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile

from test_psub3_preflight import context, decision
from approval import request_bytes, request_record
import storage_pilot as pilot


def zip_bytes(**files):
    stream = BytesIO()
    with ZipFile(stream, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return stream.getvalue()


class SourceEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.fixture = zip_bytes(**{"fixture.txt": pilot.FIXTURE_TEXT})
        self.cipher = b"synthetic ciphertext placeholder"
        self.env = context(PSUB_CANDIDATE_SHA=pilot.sha256(self.fixture), PSUB_CIPHER_SHA=pilot.sha256(self.cipher))
        self.build = request_record(self.env, "build")
        self.release = request_record(self.env, "release")
        self.run = {
            "id": 123, "path": pilot.PRODUCER, "event": "workflow_dispatch", "head_branch": "main",
            "run_attempt": 1, "status": "completed", "conclusion": "success",
            "repository": {"id": pilot.REPO_ID}, "head_repository": {"id": pilot.REPO_ID},
            "head_sha": self.env["GITHUB_SHA"], "actor": {"login": "operator"},
        }
        self.history = [
            decision(self.build, pilot.sha256(request_bytes(self.build)), "builder"),
            decision(self.release, pilot.sha256(request_bytes(self.release)), "releaser"),
        ]
        self.artifacts = {}
        self.archives = {}
        self.add_artifact("psub3-build-request-123-1", 1, **{"build.json": request_bytes(self.build)})
        self.add_artifact("psub3-release-request-123-1", 2, **{"release.json": request_bytes(self.release)})
        self.add_artifact("psub3-synthetic-123-1", 456, **{
            "fixture.zip": self.fixture, "qualification.zip.gpg": self.cipher,
            "receipt.json": json.dumps({"buildId": self.build["id"], "stage": "complete",
                                        "result": "success", "exitCode": 0}),
        })
        self.add_artifact("psub3-promoted-123-1", 3, **{"fixture.zip": self.fixture})
        self.api = Mock()
        self.api.get.side_effect = self.get
        self.api.download.side_effect = self.archives.__getitem__

    def add_artifact(self, name, artifact_id, **files):
        data = zip_bytes(**files)
        self.archives[str(artifact_id)] = data
        self.artifacts[name] = {
            "id": artifact_id, "name": name, "expired": False, "size_in_bytes": len(data),
            "digest": "sha256:" + pilot.sha256(data),
            "workflow_run": {"id": 123, "head_sha": self.run["head_sha"],
                             "head_repository_id": pilot.REPO_ID, "repository_id": pilot.REPO_ID},
        }

    def get(self, path):
        if path == "runs/123":
            return self.run
        if path == "runs/123/approvals":
            return self.history
        name = path.split("?name=")[1].split("&")[0]
        return {"total_count": 1, "artifacts": [self.artifacts[name]]}

    def test_exact_independent_candidate(self):
        source, fixture = pilot.producing_evidence(self.api, "123", "456")
        self.assertEqual(fixture, self.fixture)
        self.assertEqual((source["attempt"], source["candidateId"], source["releaseReviewer"]), (1, "456", "releaser"))

    def test_rerun_is_rejected(self):
        self.run["run_attempt"] = 2
        with self.assertRaisesRegex(ValueError, "attempt-1"):
            pilot.producing_evidence(self.api, "123", "456")
        self.api.download.assert_not_called()

    def test_solo_build_request_is_rejected(self):
        solo = {**self.build, "mode": "solo", "environment": "psub3-build-solo"}
        self.add_artifact("psub3-build-request-123-1", 1, **{"build.json": request_bytes(solo)})
        with self.assertRaisesRegex(ValueError, "not independent"):
            pilot.producing_evidence(self.api, "123", "456")

    def test_wrong_candidate_id_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Release request"):
            pilot.producing_evidence(self.api, "123", "999")

    def test_wrong_release_reviewer_or_comment_is_rejected(self):
        for reviewer, checksum in [("builder", pilot.sha256(request_bytes(self.release))), ("releaser", "f" * 64)]:
            with self.subTest(reviewer=reviewer):
                self.history[1] = decision(self.release, checksum, reviewer)
                with self.assertRaises(ValueError):
                    pilot.producing_evidence(self.api, "123", "456")

    def test_candidate_archive_digest_and_promoted_bytes_are_checked(self):
        self.add_artifact("psub3-promoted-123-1", 3, **{"fixture.zip": b"changed"})
        with self.assertRaisesRegex(ValueError, "Promoted fixture differs"):
            pilot.producing_evidence(self.api, "123", "456")
        self.archives["456"] += b"modified after upload"
        with self.assertRaisesRegex(ValueError, "archive digest mismatch"):
            pilot.producing_evidence(self.api, "123", "456")

    def test_transfer_requires_unchanged_request_and_approved_reviewer(self):
        with tempfile.TemporaryDirectory() as work:
            env = context(GITHUB_RUN_ID="987", PSUB_SOURCE_RUN_ID="123", PSUB_APPROVED_RUN_ID="123",
                          PSUB_CANDIDATE_ARTIFACT_ID="456", PSUB_STORAGE_BUCKET="example-pilot-bucket",
                          PSUB_TRANSFER_ROLE="arn:aws:iam::111122223333:role/example-pilot-role",
                          RUNNER_TEMP=work, GH_TOKEN="test-token")
            record, _ = pilot.transfer_request(env, self.api)
            checksum = pilot.sha256(request_bytes(record))
            with patch.object(pilot, "GitHub", return_value=self.api), patch.object(pilot, "github_reviewer") as review:
                with self.assertRaisesRegex(ValueError, "changed after preparation"):
                    pilot.main("verify", {**env, "PSUB_STORAGE_BUCKET": "changed-pilot-bucket",
                                          "PSUB_TRANSFER_REQUEST_SHA": checksum})
                review.assert_not_called()
                review.return_value = "other-reviewer"
                with self.assertRaisesRegex(ValueError, "source release reviewer"):
                    pilot.main("verify", {**env, "PSUB_TRANSFER_REQUEST_SHA": checksum})
                self.assertFalse((Path(work) / "psub4-d").exists())


class TransferTests(unittest.TestCase):
    def exercise_transfer(self, *, existing=False, put_error="PreconditionFailed", readback=b"fixture", current="v1"):
        target = {"bucket": "example-bucket", "key": "synthetic/123/attempt-1/fixture.zip", "account": "111122223333"}
        with tempfile.TemporaryDirectory() as directory:
            fixture = Path(directory) / "fixture.zip"
            fixture.write_bytes(b"fixture")

            def aws(args, **kwargs):
                self.assertIn("--expected-bucket-owner", args)
                operation = args[2]
                if operation == "put-object":
                    self.assertEqual(args[args.index("--if-none-match") + 1], "*")
                    self.assertIn("--checksum-sha256", args)
                    if existing:
                        return Mock(returncode=254,
                                    stderr=f"({put_error}) when calling the PutObject operation:".encode())
                if operation == "get-object":
                    self.assertEqual(args[args.index("--version-id") + 1], "v1")
                    Path(args[-1]).write_bytes(readback)
                if operation == "head-object" and (not existing or command.call_count == 4):
                    return Mock(returncode=0, stdout=json.dumps({"VersionId": current}))
                return Mock(returncode=0, stdout=b'{"VersionId":"v1","ContentLength":7}')

            with patch.object(pilot.subprocess, "run", side_effect=aws) as command:
                return pilot.put_and_verify(target, fixture, pilot.digest(fixture), 7)

    def test_create_and_idempotent_repeat(self):
        self.assertFalse(self.exercise_transfer())
        self.assertTrue(self.exercise_transfer(existing=True))

    def test_conflict_digest_and_version_changes_fail(self):
        with self.assertRaisesRegex(ValueError, "put-object failed"):
            self.exercise_transfer(existing=True, put_error="ConditionalRequestConflict")
        with self.assertRaisesRegex(ValueError, "Stored version differs"):
            self.exercise_transfer(existing=True, readback=b"changed")
        with self.assertRaisesRegex(ValueError, "current S3 version changed"):
            self.exercise_transfer(current="v2")


if __name__ == "__main__":
    unittest.main()
