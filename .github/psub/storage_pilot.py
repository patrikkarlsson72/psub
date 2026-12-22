"""Verify and transfer one independently approved PSUB synthetic fixture."""

import base64
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen
from zipfile import BadZipFile, ZipFile

from approval import (
    approval_comment, digest, github_reviewer, output, request_bytes,
    request_record, require, reviewer_for,
)


REPO = "patrikkarlsson72/psub"
REPO_ID = 1110706772
PRODUCER = ".github/workflows/psub3-preflight.yml"
ENVIRONMENT = "psub4-d-storage-pilot"
REGION = "eu-north-1"
ARCHIVE_LIMIT = 128 * 1024
FIXTURE_TEXT = b"Synthetic PSUB3-B candidate. No CPython binaries.\n"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # The API bearer token must never follow an artifact redirect.
        return None


class GitHub:
    def __init__(self, token):
        self.headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    def open(self, path):
        return build_opener(NoRedirect()).open(
            Request(f"https://api.github.com/repos/{REPO}/actions/{path}", headers=self.headers),
            timeout=15,
        )

    def get(self, path):
        with self.open(path) as response:
            return json.load(response)

    def download(self, artifact_id):
        try:
            with self.open(f"artifacts/{artifact_id}/zip"):
                raise ValueError("Expected an artifact download redirect.")
        except HTTPError as exc:
            with exc:
                location = exc.headers.get("Location", "")
                require(exc.code == 302 and urlsplit(location).scheme == "https",
                        "Artifact download link unavailable.")
        with urlopen(location, timeout=15) as response:
            return response.read(ARCHIVE_LIMIT + 1)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def read_archive(data, names):
    require(0 < len(data) <= ARCHIVE_LIMIT, "Unexpected archive size.")
    with ZipFile(BytesIO(data)) as archive:
        members = archive.infolist()
        require(sorted(item.filename for item in members) == sorted(names)
                and sum(item.file_size for item in members) <= ARCHIVE_LIMIT,
                "Unexpected archive contents.")
        return {name: archive.read(name) for name in names}


def source_run(api, run_id):
    run = api.get(f"runs/{run_id}")
    require((str(run["id"]), run["path"], run["event"], run["head_branch"],
             run["run_attempt"], run["status"], run["conclusion"]) ==
            (run_id, PRODUCER, "workflow_dispatch", "main", 1, "completed", "success")
            and run["repository"]["id"] == REPO_ID and run["head_repository"]["id"] == REPO_ID,
            "Expected a successful attempt-1 PSUB3 preflight dispatched on main.")
    require(re.fullmatch(r"[a-f0-9]{40}", run["head_sha"])
            and re.fullmatch(r"[a-zA-Z0-9-]+", run["actor"]["login"]),
            "Invalid source commit or operator.")
    return run


def source_artifact(api, run, name, files, expected_id=None):
    result = api.get(f"runs/{run['id']}/artifacts?name={name}&per_page=2")
    require(result["total_count"] == 1 and len(result["artifacts"]) == 1,
            "Expected exactly one artifact for each source record.")
    artifact, = result["artifacts"]
    artifact_id = str(artifact["id"])
    origin = artifact["workflow_run"]
    require(re.fullmatch(r"[1-9][0-9]*", artifact_id)
            and (expected_id is None or artifact_id == expected_id)
            and artifact["name"] == name and artifact["expired"] is False
            and 0 < artifact["size_in_bytes"] <= ARCHIVE_LIMIT
            and (origin["id"], origin["head_sha"], origin["head_repository_id"], origin["repository_id"]) ==
            (run["id"], run["head_sha"], REPO_ID, REPO_ID),
            "Artifact does not match the producing run or approved ID.")
    data = api.download(artifact_id)
    require(f"sha256:{sha256(data)}" == artifact["digest"], "Actions archive digest mismatch.")
    return read_archive(data, files)


def producing_evidence(api, run_id, candidate_id):
    run = source_run(api, run_id)
    history = api.get(f"runs/{run_id}/approvals")
    env = {
        "GITHUB_REPOSITORY": REPO, "GITHUB_EVENT_NAME": "workflow_dispatch",
        "GITHUB_REF": "refs/heads/main", "GITHUB_REF_PROTECTED": "true",
        "GITHUB_RUN_ATTEMPT": "1", "GITHUB_RUN_ID": run_id, "GITHUB_SHA": run["head_sha"],
        "GITHUB_ACTOR": run["actor"]["login"], "GITHUB_TRIGGERING_ACTOR": run["actor"]["login"],
        "PSUB_MODE": "independent", "PSUB_PROFILE": "synthetic",
    }
    build_bytes = source_artifact(api, run, f"psub3-build-request-{run_id}-1", ["build.json"])["build.json"]
    build = request_record(env, "build")
    require(json.loads(build_bytes) == build, "Source build request is not independent synthetic evidence.")
    build_sha = sha256(build_bytes)
    build_reviewer = reviewer_for(history, build, build_sha)
    require(build_reviewer, "Missing source build approval.")

    release_bytes = source_artifact(api, run, f"psub3-release-request-{run_id}-1", ["release.json"])["release.json"]
    release = json.loads(release_bytes)
    expected_release = request_record({
        **env, "PSUB_CANDIDATE_ID": candidate_id, "PSUB_CANDIDATE_SHA": release["zipSha256"],
        "PSUB_CIPHER_SHA": release["cipherSha256"], "PSUB_BUILD_REVIEWER": build_reviewer,
    }, "release")
    require(release == expected_release, "Release request does not match the approved synthetic candidate.")
    release_sha = sha256(release_bytes)
    release_reviewer = reviewer_for(history, release, release_sha)
    require(release_reviewer, "Missing source release approval.")

    candidate = source_artifact(api, run, f"psub3-synthetic-{run_id}-1",
                                ["fixture.zip", "receipt.json", "qualification.zip.gpg"], candidate_id)
    receipt = json.loads(candidate["receipt.json"])
    require(receipt == {"buildId": build["id"], "stage": "complete", "result": "success", "exitCode": 0},
            "Synthetic receipt does not identify a successful source build.")
    fixture = candidate["fixture.zip"]
    require(sha256(fixture) == release["zipSha256"]
            and sha256(candidate["qualification.zip.gpg"]) == release["cipherSha256"]
            and read_archive(fixture, ["fixture.txt"])["fixture.txt"] == FIXTURE_TEXT,
            "Candidate does not contain the approved synthetic fixture.")
    promoted = source_artifact(api, run, release["destination"], ["fixture.zip"])
    require(promoted["fixture.zip"] == fixture, "Promoted fixture differs from the approved candidate.")
    source_run(api, run_id)  # Reject a rerun begun during evidence collection.
    return {
        "run": run_id, "attempt": 1, "commit": run["head_sha"], "candidateId": candidate_id,
        "promotedArtifact": release["destination"], "receipt": receipt,
        "buildRequestSha256": build_sha, "releaseRequestSha256": release_sha,
        "buildReviewer": build_reviewer, "releaseReviewer": release_reviewer,
        "fixtureSha256": release["zipSha256"], "bytes": len(fixture),
    }, fixture


def destination(env, run_id):
    bucket = env["PSUB_STORAGE_BUCKET"]
    role = env["PSUB_TRANSFER_ROLE"]
    match = re.fullmatch(r"arn:aws:iam::([0-9]{12}):role/[A-Za-z0-9_+=,.@/-]+", role)
    # The pilot stack generates a general-purpose bucket name without dots.
    require(re.fullmatch(r"[a-z0-9][a-z0-9-]{1,61}[a-z0-9]", bucket) and match,
            "Configure the approved pilot bucket and transfer role.")
    return {"region": REGION, "bucket": bucket, "role": role, "account": match[1],
            "key": f"synthetic/{run_id}/attempt-1/fixture.zip"}


def transfer_request(env, api):
    run_id = env["PSUB_SOURCE_RUN_ID"]
    candidate_id = env["PSUB_CANDIDATE_ARTIFACT_ID"]
    require(re.fullmatch(r"[1-9][0-9]*", run_id) and run_id == env["PSUB_APPROVED_RUN_ID"]
            and re.fullmatch(r"[1-9][0-9]*", candidate_id),
            "Use the configured approved run and its exact candidate ID.")
    gate = request_record({**env, "PSUB_MODE": "independent", "PSUB_PROFILE": "synthetic"}, "transfer")
    target = destination(env, run_id)
    source, fixture = producing_evidence(api, run_id, candidate_id)
    require(gate["operator"].casefold() != source["releaseReviewer"],
            "The source release reviewer must not dispatch the transfer.")
    return {**gate, "environment": ENVIRONMENT, "buildReviewer": source["buildReviewer"],
            "source": source, "destination": target}, fixture


def s3(target, operation, *args):
    result = subprocess.run(
        ["aws", "s3api", operation, "--no-cli-pager", "--output", "json", "--region", REGION,
         "--bucket", target["bucket"], "--key", target["key"], "--expected-bucket-owner", target["account"],
         *args], capture_output=True, timeout=45, check=False,
        env={**os.environ, "AWS_CLI_ERROR_FORMAT": "legacy"},
    )
    if result.returncode:
        if operation == "put-object" and re.search(
            rb"\((?:PreconditionFailed|412)\) when calling the PutObject operation:", result.stderr,
        ):
            return None
        raise ValueError(f"S3 {operation} failed. Check the private pilot audit record.")
    return json.loads(result.stdout)


def version_id(response):
    version = response.get("VersionId")
    require(isinstance(version, str) and version not in ("", "null"), "S3 did not return a version ID.")
    return version


def put_object(target, path, checksum, content_type, *args):
    return s3(target, "put-object", "--body", str(path), "--if-none-match", "*",
              "--storage-class", "STANDARD", "--server-side-encryption", "AES256",
              "--checksum-sha256", base64.b64encode(bytes.fromhex(checksum)).decode("ascii"),
              "--content-type", content_type, *args)


def receipt_target(target, transfer_run):
    require(re.fullmatch(r"[1-9][0-9]{0,19}", transfer_run), "Invalid receipt transfer run.")
    prefix, _, _ = target["key"].rpartition("/")
    return {**target, "key": f"receipts/{prefix}/transfer-{transfer_run}.json"}


def receipt_evidence(record, version):
    target, source = record["destination"], record["source"]
    return {
        "schemaVersion": 1,
        "source": {key: source[key] for key in ("run", "attempt", "commit", "candidateId", "releaseRequestSha256")},
        "object": {"bucket": target["bucket"], "key": target["key"], "versionId": version,
                   "sha256": source["fixtureSha256"], "bytes": source["bytes"]},
    }


def verify_prior_receipt(record, current, version, path):
    source, target = record["source"], record["destination"]
    require(current["ContentLength"] == source["bytes"], "Existing S3 object size differs from the approved fixture.")
    try:
        metadata = current.get("Metadata", {})
        original_run = metadata.get("transfer-run", "")
        version_id(s3(receipt_target(target, original_run), "get-object", "--checksum-mode", "ENABLED", str(path)))
        require(path.stat().st_size <= 4096, "Unexpected receipt size.")
        receipt = json.loads(path.read_bytes())
        transfer = receipt["transfer"]
        require(
            receipt == {**receipt_evidence(record, version), "transfer": transfer}
            and transfer["attempt"] == 1
            and transfer["run"] == original_run
            and re.fullmatch(r"[a-f0-9]{64}", transfer["requestSha256"])
            and metadata.get("request-sha256") == transfer["requestSha256"],
            "Receipt does not match the source, version and original transfer.",
        )
    except (ValueError, KeyError, TypeError, OSError) as exc:
        raise ValueError("S3 returned 412 without a matching verified receipt for the current version.") from exc


def put_and_verify(record, fixture, request_sha):
    source, target = record["source"], record["destination"]
    expected_sha, expected_size = source["fixtureSha256"], source["bytes"]
    require(fixture.stat().st_size == expected_size and digest(fixture) == expected_sha,
            "Fixture changed after transfer approval.")
    receipt_destination = receipt_target(target, record["run"])
    metadata = {"transfer-run": record["run"], "request-sha256": request_sha}
    inserted = put_object(target, fixture, expected_sha, "application/zip", "--metadata", json.dumps(metadata))
    current = s3(target, "head-object") if inserted is None else inserted
    version = version_id(current)
    with TemporaryDirectory() as work:
        receipt_path = Path(work) / "receipt.json"
        if inserted is None:
            verify_prior_receipt(record, current, version, receipt_path)
        readback = Path(work) / "fixture.zip"
        fetched = s3(target, "get-object", f"--version-id={version}", "--checksum-mode", "ENABLED", str(readback))
        require(version_id(fetched) == version and readback.stat().st_size == expected_size
                and digest(readback) == expected_sha, "Stored version differs from the approved fixture.")
        if inserted is not None:
            require(fetched.get("Metadata") == metadata, "Stored transfer metadata differs from the approved request.")
        require(version_id(s3(target, "head-object")) == version, "The current S3 version changed during verification.")
        if inserted is not None:
            receipt = {
                **receipt_evidence(record, version),
                "transfer": {"run": record["run"], "attempt": record["attempt"], "requestSha256": request_sha},
            }
            receipt_path.write_bytes(request_bytes(receipt))
            stored = put_object(receipt_destination, receipt_path, digest(receipt_path), "application/json")
            require(stored is not None, "A receipt already exists for the newly verified S3 version.")
            version_id(stored)
    return inserted is None


def main(operation, env):
    work = Path(env["RUNNER_TEMP"]) / "psub4-d"
    if operation in ("prepare", "verify"):
        record, fixture = transfer_request(env, GitHub(env["GH_TOKEN"]))
        checksum = sha256(request_bytes(record))
        if operation == "prepare":
            with open(env["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
                source = record["source"]
                target_sha = sha256(request_bytes(record["destination"]))
                summary.write(
                    f"### Approve the synthetic S3 transfer\n\n"
                    f"Source run {source['run']}, attempt 1, candidate {source['candidateId']}.\n\n"
                    f"Fixture SHA-256 `{source['fixtureSha256']}` ({source['bytes']} bytes).\n\n"
                    f"Destination record SHA-256 `{target_sha}`.\n\n"
                    f"Review the destination against the private pilot record, then approve with:\n\n"
                    f"`{approval_comment(record, checksum)}`\n"
                )
            output("sha", checksum)
            return
        require(checksum == env["PSUB_TRANSFER_REQUEST_SHA"], "Transfer request changed after preparation.")
        reviewer = github_reviewer(record, checksum)
        require(reviewer == record["source"]["releaseReviewer"], "The source release reviewer must authorize transfer.")
        work.mkdir(mode=0o700)
        (work / "fixture.zip").write_bytes(fixture)
        (work / "request.json").write_bytes(request_bytes(record))
        account = record["destination"]["account"]
        print(f"::add-mask::{account}", flush=True)
        output("account", account)
    elif operation == "transfer":
        record_path = work / "request.json"
        request_sha = env["PSUB_TRANSFER_REQUEST_SHA"]
        require(digest(record_path) == request_sha, "Verified transfer record changed.")
        record = json.loads(record_path.read_bytes())
        existing = put_and_verify(record, work / "fixture.zip", request_sha)
        print("Existing S3 version and receipt verified." if existing else "New S3 version verified and receipt stored.")
    else:
        raise ValueError("Unknown storage pilot operation.")


if __name__ == "__main__":
    try:
        main(sys.argv[1], os.environ)
    except HTTPError as exc:
        sys.exit(f"PSUB storage pilot: GitHub returned HTTP {exc.code}.")
    except (OSError, KeyError, TypeError, BadZipFile, json.JSONDecodeError, subprocess.TimeoutExpired):
        sys.exit("PSUB storage pilot could not read the required evidence or complete the transfer.")
    except ValueError as exc:
        sys.exit(f"PSUB storage pilot: {exc}")
