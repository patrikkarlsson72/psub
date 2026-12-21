"""Issue and verify PSUB3 requests at the GitHub environment boundaries."""

import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time
from urllib.request import Request, urlopen


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def output(name, value):
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as stream:
        stream.write(f"{name}={value}\n")


def request_record(env, gate):
    require(env["GITHUB_REPOSITORY"] == "patrikkarlsson72/psub", "Unexpected repository.")
    require(env["GITHUB_EVENT_NAME"] == "workflow_dispatch", "Manual dispatch required.")
    require(env["GITHUB_REF"] == "refs/heads/main" and env["GITHUB_REF_PROTECTED"] == "true",
            "Protected main required.")
    # GitHub's review history is scoped to the run, so reuse across attempts is forbidden.
    require(env["GITHUB_RUN_ATTEMPT"] == "1", "Dispatch a new run instead of rerunning.")
    require(env["GITHUB_ACTOR"] == env["GITHUB_TRIGGERING_ACTOR"], "Unexpected dispatcher.")
    mode, profile, run = env["PSUB_MODE"], env["PSUB_PROFILE"], env["GITHUB_RUN_ID"]
    require(mode in ("independent", "solo"), "Unknown approval mode.")
    require(profile in ("synthetic", "windows-preflight", "windows-sentinel"), "Unknown profile.")
    if mode == "solo":
        require(env.get("PSUB_SOLO_OPERATOR", "").casefold() == env["GITHUB_ACTOR"].casefold(),
                "Solo pilot is not authorized.")
    if profile == "windows-preflight":
        require(gate == "build" and env.get("PSUB_WINDOWS_ENABLED") == "true",
                "Windows preflight is disabled, or promotion was requested for real evidence.")
    if profile == "windows-sentinel":
        require(gate == "build" and env.get("PSUB_SENTINEL_ENABLED") == "true",
                "Windows sentinel is disabled, or promotion was requested for real evidence.")
    record = {
        "id": f"{run}-1-{gate}", "gate": gate, "run": run, "attempt": 1,
        "ref": env["GITHUB_REF"], "commit": env["GITHUB_SHA"], "operator": env["GITHUB_ACTOR"],
        "mode": mode, "profile": profile,
        "environment": f"psub3-{gate}" + ("-solo" if mode == "solo" else ""),
    }
    if gate == "release":
        require(re.fullmatch(r"[1-9][0-9]*", env["PSUB_CANDIDATE_ID"]), "Invalid candidate ID.")
        require(re.fullmatch(r"[a-f0-9]{64}", env["PSUB_CANDIDATE_SHA"]), "Invalid ZIP digest.")
        require(re.fullmatch(r"[a-f0-9]{64}", env["PSUB_CIPHER_SHA"]), "Invalid ciphertext digest.")
        require(re.fullmatch(r"[a-zA-Z0-9-]+", env["PSUB_BUILD_REVIEWER"]), "Missing build reviewer.")
        record.update(candidateId=env["PSUB_CANDIDATE_ID"], zipSha256=env["PSUB_CANDIDATE_SHA"],
                      cipherSha256=env["PSUB_CIPHER_SHA"],
                      buildId=f"{run}-1-build", buildRun=run, buildAttempt=1,
                      buildReviewer=env["PSUB_BUILD_REVIEWER"], destination=f"psub3-promoted-{run}-1")
    elif profile != "synthetic":
        manifest_path = Path("provisioning/windows-build-tools.json")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        source = next(item for item in manifest["compatibility"] if item["version"] == "3.13.18")
        fingerprint = env["PSUB_RECIPIENT_FINGERPRINT"]
        require(re.fullmatch(r"[A-F0-9]{40}|[A-F0-9]{64}", fingerprint), "Invalid recipient fingerprint.")
        require(env["PSUB_RECIPIENT_KEY"].startswith("-----BEGIN PGP PUBLIC KEY BLOCK-----"),
                "A public recipient key is required.")
        record.update(target="3.13.18 x64", sourceUrl=source["uri"], sourceSha256=source["sha256"],
                      bootstrap=manifest["python"]["version"], runner="windows-2022",
                      manifestSha256=digest(manifest_path), recipientFingerprint=fingerprint,
                      recipientKeySha256=hashlib.sha256(env["PSUB_RECIPIENT_KEY"].encode()).hexdigest())
        if profile == "windows-sentinel":
            require(record["bootstrap"] == "3.14.10", "The sentinel requires the approved bootstrap.")
            record["sentinel"] = json.loads(Path(".github/psub/sentinel.json").read_text(encoding="utf-8"))
            record["sentinel"].update(sourceSignatureUrl=source["uri"] + ".asc",
                                      sourceKeyUrl="https://keys.openpgp.org/vks/v1/by-fingerprint/"
                                      + record["sentinel"]["sourceSigner"])
    else:
        record.update(target="synthetic fixture", runner="ubuntu-latest")
    return record


def approval_comment(record, checksum):
    return f'approve {record["id"]} {checksum}'


def verified_record(path, checksum, expected):
    require(digest(path) == checksum, "Request digest mismatch.")
    record = json.loads(path.read_text(encoding="utf-8"))
    require(record == expected, "Request differs from this gate's immutable inputs.")
    return record


def reviewer_for(history, record, checksum):
    decisions = [
        item for item in history
        if any(entry["name"] == record["environment"] for entry in item["environments"])
    ]
    if not decisions:
        return None
    require(len(decisions) == 1, "Ambiguous approval history.")
    decision = decisions[0]
    require(decision["state"] == "approved", "Request was not approved.")
    comment = decision.get("comment")
    require(isinstance(comment, str) and comment.strip(" \t\r\n") == approval_comment(record, checksum),
            "Approval did not bind this request.")
    reviewer = decision["user"]["login"].casefold()
    require(re.fullmatch(r"[a-zA-Z0-9-]+", reviewer), "Invalid reviewer login.")
    if record["mode"] == "solo":
        require(reviewer == record["operator"].casefold(), "Unexpected solo reviewer.")
    else:
        require(reviewer not in (record["operator"].casefold(), record.get("buildReviewer", "").casefold()),
                "Independent reviewer required.")
    return reviewer


def github_reviewer(record, checksum):
    repo = os.environ["GITHUB_REPOSITORY"]
    url = f'{os.environ["GITHUB_API_URL"]}/repos/{repo}/actions/runs/{record["run"]}/approvals'
    request = Request(url, headers={
        "Accept": "application/vnd.github+json",
        "Authorization": f'Bearer {os.environ["GH_TOKEN"]}',
        "X-GitHub-Api-Version": "2022-11-28",
    })
    for attempt in range(5):
        if attempt:
            time.sleep(2)
        with urlopen(request, timeout=15) as response:
            reviewer = reviewer_for(json.load(response), record, checksum)
        if reviewer:
            return reviewer
    raise ValueError("No matching GitHub environment review was recorded.")


def main():
    operation, gate, filename = sys.argv[1:]
    path = Path(filename)
    expected = request_record(os.environ, gate)
    if operation == "prepare":
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((json.dumps(expected, sort_keys=True, indent=2) + "\n").encode())
        checksum = digest(path)
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
            summary.write(f"### {gate.title()} approval\n\n"
                          f"```json\n{path.read_text(encoding='utf-8')}```\n\n"
                          f"Enter this exact comment when approving:\n\n"
                          f"`{approval_comment(expected, checksum)}`\n\n")
        output("sha", checksum)
        output("environment", expected["environment"])
        if gate == "release":
            output("destination", expected["destination"])
    elif operation == "verify":
        checksum = os.environ["PSUB_REQUEST_SHA"]
        record = verified_record(path, checksum, expected)
        output("reviewer", github_reviewer(record, checksum))
    else:
        raise ValueError("Unknown request operation.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError) as exc:
        sys.exit(f"PSUB approval check failed: {exc}")
