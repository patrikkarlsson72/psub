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
    def setUp(self):
        work = self.enterContext(tempfile.TemporaryDirectory())
        self.fixture = Path(work) / "fixture.zip"
        self.fixture.write_bytes(b"fixture")
        self.target = {"bucket": "example-bucket", "key": "synthetic/123/attempt-1/fixture.zip",
                       "account": "111122223333"}
        self.record = {
            "destination": self.target, "run": "987", "attempt": 1,
            "source": {"run": "123", "attempt": 1, "candidateId": "456", "commit": "a" * 40,
                       "releaseRequestSha256": "b" * 64, "fixtureSha256": pilot.digest(self.fixture), "bytes": 7},
        }
        self.request_sha = "c" * 64
        self.receipt_key = "receipts/synthetic/123/attempt-1/transfer-987.json"
        self.objects = {}
        self.calls = []
        self.after_read = None
        self.conflict = False
        self.receipt_failure = False
        self.enterContext(patch.object(pilot.subprocess, "run", side_effect=self.aws))

    def aws(self, args, **kwargs):
        self.assertIn("--expected-bucket-owner", args)
        operation = args[2]
        key = args[args.index("--key") + 1]
        self.calls.append((operation, key))
        if operation == "put-object":
            self.assertEqual(args[args.index("--if-none-match") + 1], "*")
            self.assertEqual(args[args.index("--server-side-encryption") + 1], "AES256")
            body = Path(args[args.index("--body") + 1]).read_bytes()
            self.assertEqual(args[args.index("--checksum-sha256") + 1],
                             pilot.base64.b64encode(bytes.fromhex(pilot.sha256(body))).decode())
            if self.conflict and key == self.target["key"]:
                return self.error("ConditionalRequestConflict", "PutObject")
            if self.receipt_failure and key == self.receipt_key:
                return self.error("AccessDenied", "PutObject")
            if key in self.objects:
                return self.error("PreconditionFailed", "PutObject")
            version = "receipt-v1" if key == self.receipt_key else "fixture-v1"
            metadata = json.loads(args[args.index("--metadata") + 1]) if "--metadata" in args else {}
            self.objects[key] = (version, body, metadata)
        if key not in self.objects:
            return self.error("NoSuchKey", "GetObject")
        version, body, metadata = self.objects[key]
        if operation == "get-object":
            if key == self.target["key"]:
                self.assertIn(f"--version-id={version}", args)
            Path(args[-1]).write_bytes(body)
            if key == self.target["key"] and self.after_read:
                self.objects[key] = self.after_read
        return Mock(returncode=0, stdout=json.dumps(
            {"VersionId": version, "ContentLength": len(body), "Metadata": metadata},
        ))

    @staticmethod
    def error(code, operation):
        return Mock(returncode=254,
                    stderr=f"An error occurred ({code}) when calling the {operation} operation:".encode())

    def transfer(self, **overrides):
        return pilot.put_and_verify({**self.record, **overrides}, self.fixture, self.request_sha)

    def test_receipt_contains_exact_verified_transfer_and_is_written_after_readback(self):
        self.assertFalse(self.transfer())
        self.assertEqual(self.calls, [
            ("put-object", self.target["key"]), ("get-object", self.target["key"]),
            ("head-object", self.target["key"]), ("put-object", self.receipt_key),
        ])
        self.assertEqual(json.loads(self.objects[self.receipt_key][1]), {
            "schemaVersion": 1,
            "transfer": {"run": "987", "attempt": 1, "requestSha256": self.request_sha},
            "source": {key: self.record["source"][key]
                       for key in ("run", "attempt", "commit", "candidateId", "releaseRequestSha256")},
            "object": {"bucket": self.target["bucket"], "key": self.target["key"], "versionId": "fixture-v1",
                       "sha256": pilot.digest(self.fixture), "bytes": 7},
        })

    def test_412_with_matching_prior_receipt_reverifies_without_rewriting(self):
        self.transfer()
        self.calls.clear()
        self.request_sha = "d" * 64
        self.assertTrue(self.transfer(run="988"))
        self.assertEqual(self.calls, [
            ("put-object", self.target["key"]), ("head-object", self.target["key"]),
            ("get-object", self.receipt_key), ("get-object", self.target["key"]),
            ("head-object", self.target["key"]),
        ])
        self.assertNotIn("receipts/synthetic/123/attempt-1/transfer-988.json", self.objects)

    def test_412_with_identical_fixture_and_no_receipt_fails_closed(self):
        self.receipt_failure = True
        with self.assertRaisesRegex(ValueError, "put-object failed"):
            self.transfer()
        self.receipt_failure = False
        self.calls.clear()
        with self.assertRaisesRegex(ValueError, "412 without a matching verified receipt"):
            self.transfer(run="988")
        self.assertNotIn(("get-object", self.target["key"]), self.calls)
        self.assertNotIn(self.receipt_key, self.objects)

    def test_412_rejects_receipt_for_other_version_or_source(self):
        self.transfer()
        version, body, metadata = self.objects[self.target["key"]]
        self.objects[self.target["key"]] = ("fixture-v2", body, metadata)
        with self.assertRaisesRegex(ValueError, "matching verified receipt"):
            self.transfer(run="988")
        self.objects[self.target["key"]] = (version, body, metadata)
        source = {**self.record["source"], "candidateId": "other-artifact"}
        with self.assertRaisesRegex(ValueError, "matching verified receipt"):
            self.transfer(run="988", source=source)

    def test_412_rejects_missing_or_mismatched_transfer_metadata(self):
        self.transfer()
        version, body, metadata = self.objects[self.target["key"]]
        for revised in ({}, {**metadata, "request-sha256": "d" * 64}):
            with self.subTest(metadata=revised):
                self.objects[self.target["key"]] = (version, body, revised)
                with self.assertRaisesRegex(ValueError, "matching verified receipt"):
                    self.transfer(run="988")

    def test_conflict_digest_and_version_changes_fail(self):
        self.conflict = True
        with self.assertRaisesRegex(ValueError, "put-object failed"):
            self.transfer()
        self.assertFalse(self.objects)
        self.conflict = False
        self.after_read = ("fixture-v2", b"fixture", {})
        with self.assertRaisesRegex(ValueError, "current S3 version changed"):
            self.transfer()
        self.assertNotIn(self.receipt_key, self.objects)
        self.objects.clear()
        self.after_read = None
        self.transfer()
        version, _, metadata = self.objects[self.target["key"]]
        self.objects[self.target["key"]] = (version, b"changed", metadata)
        with self.assertRaisesRegex(ValueError, "Stored version differs"):
            self.transfer(run="988")


if __name__ == "__main__":
    unittest.main()
