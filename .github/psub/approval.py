"""Issue and verify PSUB requests at the GitHub environment boundaries."""

import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time
from urllib.request import Request, urlopen


MANIFEST_PATH = Path("provisioning/windows-build-tools.json")
TARGET_CATALOG = Path(".github/psub/build-targets.json")
BOOTSTRAP_CANDIDATE = Path("provisioning/bootstrap-3.14.11-candidate.json")
QUALIFICATION_312 = Path(".github/psub/qualification-3.12.16.json")
QUALIFICATION_311 = Path(".github/psub/qualification-3.11.18.json")
BOOTSTRAP_QUALIFICATION = "windows-bootstrap-qualification"
WINDOWS_BUILD_PROFILES = ("windows-sentinel", BOOTSTRAP_QUALIFICATION)
QUALIFICATION_WORKFLOW = (
    "patrikkarlsson72/psub/.github/workflows/psub4-bootstrap-qualification.yml@refs/heads/main"
)
OPERATOR_WORKFLOW = "patrikkarlsson72/psub/.github/workflows/psub4-build.yml@refs/heads/main"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def output(name, value):
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as stream:
        stream.write(f"{name}={value}\n")


def build_target(version):
    require(re.fullmatch(r"[1-9][0-9]*\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)", version),
            "Enter an exact final CPython version.")
    catalog = TARGET_CATALOG.read_bytes()
    target = json.loads(catalog).get(version)
    require(target is not None, "Unknown build target.")
    require(target.get("enabled") is True, "Build target is disabled.")
    qualification = target.get("qualification")
    require(isinstance(qualification, dict) and qualification.get("status") == "qualified"
            and re.fullmatch(r"[1-9][0-9]*", str(qualification.get("run", "")))
            and qualification.get("evidence"),
            "Build target has no qualification record.")
    profiled_targets = {
        "3.12.16": (QUALIFICATION_312, "50913298772"),
        "3.11.18": (QUALIFICATION_311, "51064589136"),
    }
    if version in profiled_targets:
        profile_path, approved_run = profiled_targets[version]
        resolved = profiled_qualification_target(version, profile_path)
        require(qualification["run"] == approved_run
                and qualification.get("qualificationProfileSha256") == resolved["qualificationProfileSha256"]
                and qualification.get("bootstrapManifestSha256") == resolved["bootstrapManifestSha256"],
                f"{version} inputs differ from the approved qualification.")
        return {**resolved, "qualification": qualification, "catalogSha256": hashlib.sha256(catalog).hexdigest()}
    require((target["architecture"], target["buildMode"], target["runner"]) ==
            ("x64", "standard", "windows-2022"), "Unsupported build configuration.")

    manifest = validate_target_manifest(target, version)
    fields = ("architecture", "buildMode", "runner", "sourceUrl", "sourceSha256",
              "bootstrap", "bootstrapArchitecture", "manifestSha256", "qualification", "sentinel")
    resolved = {
        **{key: target[key] for key in fields},
        "target": f'{version} {target["architecture"]}',
        "targetVersion": version,
        "catalogSha256": hashlib.sha256(catalog).hexdigest(),
    }
    if "bootstrapManifestSha256" in qualification:
        pins = bootstrap_pins(resolved)
        require(qualification["run"] == "50896971070", "Unexpected NuGet qualification record.")
        require(pins["candidateSha256"] == qualification["bootstrapManifestSha256"],
                "Bootstrap manifest differs from the qualified input.")
        resolved["bootstrapQualification"] = pins
        resolved["baselineQualification"] = target["baselineQualification"]
    else:
        require((manifest["python"]["version"], manifest["python"]["architecture"]) ==
                (target["bootstrap"], target["bootstrapArchitecture"]),
                "Bootstrap differs from the provisioning manifest.")
    return resolved


def validate_target_manifest(target, version):
    manifest = MANIFEST_PATH.read_bytes()
    require(hashlib.sha256(manifest).hexdigest() == target["manifestSha256"],
            "Provisioning manifest differs from the reviewed target.")
    manifest = json.loads(manifest)
    source = next((item for item in manifest["compatibility"] if item["version"] == version), None)
    require(source is not None and (source["uri"], source["sha256"]) ==
            (target["sourceUrl"], target["sourceSha256"]), "Target source differs from the provisioning manifest.")
    require(manifest["visualStudio"]["sdkVersion"] == target["sentinel"]["sdk"],
            "Windows SDK differs from the provisioning manifest.")
    return manifest


def bootstrap_pins(target, *, qualification=False):
    candidate_bytes = BOOTSTRAP_CANDIDATE.read_bytes()
    candidate = json.loads(candidate_bytes)
    require((candidate["status"], candidate["probeTarget"], candidate["version"],
             candidate["architecture"], candidate["buildMode"]) ==
            ("candidate", "3.13.18", "3.14.11", "x64", "standard")
            and (target["bootstrap"], target["bootstrapArchitecture"]) == ("3.14.11", "x64")
            and (target["targetVersion"] == "3.13.18" or
                 qualification and target["targetVersion"] in ("3.12.16", "3.11.18")),
            "Unexpected bootstrap qualification pair.")
    return {
        "candidateSha256": hashlib.sha256(candidate_bytes).hexdigest(),
        "source": "nuget",
        "package": candidate["hostedPackage"],
        "publisher": candidate["installer"]["publisher"],
        "pythonExeSha256": candidate["pythonExeSha256"],
        "pythonDllSha256": candidate["pythonDllSha256"],
    }


def profiled_qualification_target(version, path):
    profile = path.read_bytes()
    target = json.loads(profile)
    require((target["targetVersion"], target["architecture"], target["buildMode"], target["runner"]) ==
            (version, "x64", "standard", "windows-2022"), f"Unexpected {version} qualification configuration.")
    validate_target_manifest(target, version)
    pins = bootstrap_pins(target, qualification=True)
    require(pins["candidateSha256"] == target["bootstrapManifestSha256"],
            "Bootstrap manifest differs from the qualified input.")
    return {**target, "target": f"{version} x64", "qualificationProfileSha256": hashlib.sha256(profile).hexdigest(),
            "bootstrapQualification": pins}


def bootstrap_qualification_target(version):
    profiles = {"3.12.16": QUALIFICATION_312, "3.11.18": QUALIFICATION_311}
    if version in profiles:
        return profiled_qualification_target(version, profiles[version])
    require(version == "3.13.18", "Unknown bootstrap qualification target.")
    target = build_target("3.13.18")
    qualification = target.pop("qualification")
    if "bootstrapQualification" not in target:
        require(target["bootstrap"] == "3.14.10", "Unexpected qualification baseline bootstrap.")
        target["baselineQualification"] = qualification
        target["bootstrap"] = "3.14.11"
        target["bootstrapQualification"] = bootstrap_pins(target)
    return target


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
    require(profile in ("synthetic", "windows-preflight", *WINDOWS_BUILD_PROFILES), "Unknown profile.")
    if mode == "solo":
        require(env.get("PSUB_SOLO_OPERATOR", "").casefold() == env["GITHUB_ACTOR"].casefold(),
                "Solo pilot is not authorized.")
    if profile == "windows-preflight":
        require(gate == "build" and env.get("PSUB_WINDOWS_ENABLED") == "true",
                "Windows preflight is disabled, or promotion was requested for real evidence.")
    if profile == "windows-sentinel":
        require(gate == "build" and env.get("PSUB_SENTINEL_ENABLED") == "true",
                "Windows sentinel is disabled, or promotion was requested for real evidence.")
    if profile == BOOTSTRAP_QUALIFICATION:
        require(gate == "build" and env.get("PSUB_BOOTSTRAP_QUALIFICATION_ENABLED") == "true",
                "Bootstrap qualification is disabled, or promotion was requested for qualification evidence.")
        require(env.get("GITHUB_WORKFLOW_REF") == QUALIFICATION_WORKFLOW,
                "Bootstrap qualification requires its dedicated workflow.")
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
        if profile == BOOTSTRAP_QUALIFICATION:
            record.update(bootstrap_qualification_target(env.get("PSUB_TARGET_VERSION", "3.13.18")))
        elif profile == "windows-sentinel":
            record.update(build_target(env["PSUB_TARGET_VERSION"]))
            if "bootstrapQualification" in record:
                require(env.get("GITHUB_WORKFLOW_REF") == OPERATOR_WORKFLOW,
                        "The qualified NuGet bootstrap requires the operator workflow.")
        else:
            manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
            source = next(item for item in manifest["compatibility"] if item["version"] == "3.13.18")
            record.update(target="3.13.18 x64", sourceUrl=source["uri"], sourceSha256=source["sha256"],
                          bootstrap=manifest["python"]["version"], runner="windows-2022",
                          manifestSha256=digest(MANIFEST_PATH))
        fingerprint = env["PSUB_RECIPIENT_FINGERPRINT"]
        require(re.fullmatch(r"[A-F0-9]{40}|[A-F0-9]{64}", fingerprint), "Invalid recipient fingerprint.")
        require(env["PSUB_RECIPIENT_KEY"].startswith("-----BEGIN PGP PUBLIC KEY BLOCK-----"),
                "A public recipient key is required.")
        record.update(recipientFingerprint=fingerprint,
                      recipientKeySha256=hashlib.sha256(env["PSUB_RECIPIENT_KEY"].encode()).hexdigest())
    else:
        record.update(target="synthetic fixture", runner="ubuntu-latest")
    return record


def approval_comment(record, checksum):
    return f'approve {record["id"]} {checksum}'


def request_bytes(record):
    return (json.dumps(record, sort_keys=True, indent=2) + "\n").encode()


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
        path.write_bytes(request_bytes(expected))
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
        elif expected["profile"] in WINDOWS_BUILD_PROFILES:
            output("runner", expected["runner"])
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
