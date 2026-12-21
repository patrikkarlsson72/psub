"""Local PSUB3-B workflow fixtures. No GitHub dispatch or Windows provisioning."""

from contextlib import chdir, redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path, PureWindowsPath
import re
from subprocess import CompletedProcess, run, TimeoutExpired
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".github" / "psub"))
from approval import approval_comment, digest, request_record, reviewer_for, verified_record
from payload import GpgError, SyntheticError, gpg, import_recipient, primary_fingerprints, promote, seal, synthetic
from preflight import gather, preflight, provision, run_workspace


def context(**changes):
    return {
        "GITHUB_REPOSITORY": "patrikkarlsson72/psub", "GITHUB_EVENT_NAME": "workflow_dispatch",
        "GITHUB_REF": "refs/heads/main", "GITHUB_REF_PROTECTED": "true", "GITHUB_RUN_ATTEMPT": "1",
        "GITHUB_ACTOR": "operator", "GITHUB_TRIGGERING_ACTOR": "operator", "GITHUB_RUN_ID": "123",
        "GITHUB_SHA": "a" * 40, "PSUB_MODE": "independent", "PSUB_PROFILE": "synthetic",
        "PSUB_CANDIDATE_ID": "456", "PSUB_CANDIDATE_SHA": "b" * 64, "PSUB_CIPHER_SHA": "c" * 64,
        "PSUB_BUILD_REVIEWER": "builder", **changes,
    }


def decision(record, checksum, reviewer="reviewer", **changes):
    return {
        "state": "approved", "comment": approval_comment(record, checksum),
        "environments": [{"name": record["environment"]}], "user": {"login": reviewer},
        **changes,
    }


class WorkflowTests(unittest.TestCase):
    def test_recipient_armor_is_only_supplied_as_a_step_secret(self):
        repository = Path(__file__).resolve().parents[1]
        workflow = (repository / ".github/workflows/psub3-preflight.yml").read_text(encoding="utf-8")
        key_inputs = re.findall(r"^\s*PSUB_RECIPIENT_KEY: (.+)$", workflow, re.MULTILINE)
        self.assertEqual(key_inputs, ["${{ secrets.PSUB3_RECIPIENT_PUBLIC_KEY }}"] * 3)
        self.assertNotIn("PSUB_RECIPIENT_KEY", workflow.split("\njobs:", 1)[0])

    def test_windows_workflow_requires_encrypted_artifact_id(self):
        repository = Path(__file__).resolve().parents[1]
        workflow = (repository / ".github/workflows/psub3-preflight.yml").read_text(encoding="utf-8")
        verify_step = workflow.split("- name: Verify Windows evidence was uploaded\n", 1)[1]
        verify_step = verify_step.split("\n  prepare-release:", 1)[0]
        self.assertIn("steps.windows-evidence.outputs.artifact-id == ''", verify_step)
        self.assertIn("No encrypted Windows preflight evidence was uploaded.", verify_step)
        self.assertIn("exit 1", verify_step)

    def test_artifacts_downloaded_by_id_extract_at_the_consumer_paths(self):
        repository = Path(__file__).resolve().parents[1]
        workflow = (repository / ".github/workflows/psub3-preflight.yml").read_text(encoding="utf-8")
        # v4.3.0 adds an artifact-named directory for ID downloads unless merge-multiple is true.
        blocks = re.findall(
            r"^        uses: actions/download-artifact@[^\n]+\n        with:\n((?: {10}\S[^\n]*\n)+)",
            workflow, re.MULTILINE,
        )
        inputs = [dict(line.strip().split(": ", 1) for line in block.splitlines()) for block in blocks]
        self.assertEqual(
            [(item["artifact-ids"], item["path"], item.get("merge-multiple")) for item in inputs],
            [
                ("${{ needs.prepare-build.outputs.id }}", ".psub3", "true"),
                ("${{ needs.prepare-release.outputs.id }}", ".psub3", "true"),
                ("${{ needs.build-preflight.outputs.artifact-id }}", ".psub3/candidate", "true"),
            ],
        )


class ApprovalTests(unittest.TestCase):
    def test_only_first_manual_attempt_on_protected_main(self):
        for key, value in {
            "GITHUB_REPOSITORY": "fork/psub", "GITHUB_REF": "refs/heads/feature",
            "GITHUB_REF_PROTECTED": "false", "GITHUB_RUN_ATTEMPT": "2",
            "GITHUB_EVENT_NAME": "push", "GITHUB_TRIGGERING_ACTOR": "someone-else",
        }.items():
            with self.subTest(key=key), self.assertRaises(ValueError):
                request_record(context(**{key: value}), "build")

    def test_solo_requires_explicit_operator_and_exact_review(self):
        with self.assertRaisesRegex(ValueError, "Solo pilot"):
            request_record(context(PSUB_MODE="solo"), "build")
        for gate in ("build", "release"):
            record = request_record(context(PSUB_MODE="solo", PSUB_SOLO_OPERATOR="operator"), gate)
            self.assertEqual(record["environment"], f"psub3-{gate}-solo")
            self.assertEqual(reviewer_for([decision(record, "abc", "operator")], record, "abc"), "operator")
            with self.assertRaisesRegex(ValueError, "Unexpected solo"):
                reviewer_for([decision(record, "abc")], record, "abc")

    def test_independent_release_requires_third_person(self):
        record = request_record(context(), "release")
        self.assertEqual(reviewer_for([decision(record, "abc")], record, "abc"), "reviewer")
        for login in ("operator", "BUILDER"):
            with self.subTest(login=login), self.assertRaisesRegex(ValueError, "Independent"):
                reviewer_for([decision(record, "abc", login)], record, "abc")

    def test_approval_allows_only_outer_ascii_whitespace(self):
        checksum = "a" * 64
        for gate in ("build", "release"):
            record = request_record(context(), gate)
            exact = approval_comment(record, checksum)
            for comment in (exact + "  ", "\t " + exact + "\r\n"):
                with self.subTest(gate=gate, comment=comment):
                    self.assertEqual(reviewer_for([decision(record, checksum, comment=comment)],
                                                  record, checksum), "reviewer")
            for comment in (
                exact.replace("approve ", "approve  "), exact.replace("approve ", "approve\t"),
                exact.replace("-1-", "-2-"), exact[:-1] + "b", exact + "\nextra",
                "`" + exact + "`", exact + "\u00a0", None,
            ):
                with self.subTest(gate=gate, comment=comment), self.assertRaisesRegex(ValueError, "bind"):
                    reviewer_for([decision(record, checksum, comment=comment)], record, checksum)

    def test_missing_wrong_rejected_and_ambiguous_reviews(self):
        record = request_record(context(), "build")
        self.assertIsNone(reviewer_for([], record, "abc"))
        self.assertIsNone(reviewer_for([decision(record, "abc", environments=[])], record, "abc"))
        for history in (
            [decision(record, "other")],
            [decision(record, "abc", state="rejected")],
            [decision(record, "abc")] * 2,
        ):
            with self.subTest(history=history), self.assertRaises(ValueError):
                reviewer_for(history, record, "abc")

    def test_request_binds_artifact_id_and_content(self):
        expected = request_record(context(), "release")
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "request.json"
            path.write_text(json.dumps(expected))
            checksum = digest(path)
            self.assertEqual(verified_record(path, checksum, expected), expected)
            changed = request_record(context(PSUB_CANDIDATE_ID="789"), "release")
            with self.assertRaisesRegex(ValueError, "differs"):
                verified_record(path, checksum, changed)
            path.write_text(json.dumps(changed))
            with self.assertRaisesRegex(ValueError, "digest"):
                verified_record(path, checksum, expected)

    def test_windows_profile_is_disabled_by_default_and_cannot_promote(self):
        with self.assertRaisesRegex(ValueError, "disabled"):
            request_record(context(PSUB_PROFILE="windows-preflight"), "build")
        enabled = context(PSUB_PROFILE="windows-preflight", PSUB_WINDOWS_ENABLED="true",
                          PSUB_RECIPIENT_FINGERPRINT="A" * 40,
                          PSUB_RECIPIENT_KEY="-----BEGIN PGP PUBLIC KEY BLOCK-----\nfixture")
        record = request_record(enabled, "build")
        self.assertEqual((record["target"], record["bootstrap"]), ("3.13.18 x64", "3.14.10"))
        with self.assertRaisesRegex(ValueError, "differs"):
            with tempfile.TemporaryDirectory() as work:
                path = Path(work) / "build.json"
                path.write_text(json.dumps(record))
                changed = request_record({**enabled, "PSUB_RECIPIENT_KEY": enabled["PSUB_RECIPIENT_KEY"] + "2"}, "build")
                verified_record(path, digest(path), changed)
        with self.assertRaisesRegex(ValueError, "promotion"):
            request_record(enabled, "release")

    def test_windows_checkout_preserves_approved_manifest_digest(self):
        repository = Path(__file__).resolve().parents[1]
        manifest = Path("provisioning/windows-build-tools.json")
        enabled = context(PSUB_PROFILE="windows-preflight", PSUB_WINDOWS_ENABLED="true",
                          PSUB_RECIPIENT_FINGERPRINT="A" * 40,
                          PSUB_RECIPIENT_KEY="-----BEGIN PGP PUBLIC KEY BLOCK-----\nfixture")
        with chdir(repository):
            approved = request_record(enabled, "build")
        with tempfile.TemporaryDirectory() as work:
            checkout = Path(work)
            git = ["git", "-C", str(checkout), "-c", "core.autocrlf=true"]
            run([*git, "init", "--quiet"], check=True, capture_output=True)
            (checkout / ".gitattributes").write_bytes((repository / ".gitattributes").read_bytes())
            copied_manifest = checkout / manifest
            copied_manifest.parent.mkdir()
            copied_manifest.write_bytes((repository / manifest).read_bytes())
            run([*git, "add", "--", ".gitattributes", str(manifest)], check=True, capture_output=True)
            copied_manifest.unlink()
            run([*git, "checkout", "--", str(manifest)], check=True, capture_output=True)
            self.assertNotIn(b"\r\n", copied_manifest.read_bytes())

            request = checkout / "build.json"
            request.write_bytes((json.dumps(approved, sort_keys=True, indent=2) + "\n").encode())
            checksum = digest(request)
            with chdir(checkout):
                self.assertEqual(verified_record(request, checksum, request_record(enabled, "build")), approved)
                copied_manifest.write_bytes(copied_manifest.read_bytes() + b"\n")
                with self.assertRaisesRegex(ValueError, "differs"):
                    verified_record(request, checksum, request_record(enabled, "build"))


class ArtifactTests(unittest.TestCase):
    def test_synthetic_gpg_failures_report_fixed_operations(self):
        fingerprint = "A" * 40
        responses = {
            "--quick-generate-key": b"",
            "--list-keys": f"pub\nfpr:::::::::{fingerprint}:\n".encode(),
            "--export": b"synthetic public key",
            "--decrypt": b"",
        }
        cases = {
            "--quick-generate-key": "recipient key generation",
            "--list-keys": "recipient fingerprint lookup",
            "--export": "public key export",
            "import_recipient": "sender public key import",
            "seal": "fixture encryption",
            "--decrypt": "fixture decryption",
            "digest": "round-trip digest verification",
        }
        for failed, operation in cases.items():
            def fake_gpg(_home, *args):
                command = next(flag for flag in responses if flag in args)
                if command == failed:
                    raise GpgError("private output and key material")
                if command == "--decrypt":
                    args[1].write_bytes(b"fixture with a different digest")
                return responses[command]

            with self.subTest(operation=operation), tempfile.TemporaryDirectory() as work, \
                 patch("payload.gpg", side_effect=fake_gpg), patch("payload.output"), \
                 patch("payload.import_recipient") as importer, patch("payload.seal") as encrypt, \
                 self.assertRaises(SyntheticError) as raised:
                for name, substitute in (("import_recipient", importer), ("seal", encrypt)):
                    if failed == name:
                        substitute.side_effect = OSError("private output and filesystem path")
                synthetic({"id": "test-1-build"}, Path(work))
            self.assertEqual(str(raised.exception), f"PSUB synthetic evidence failed during {operation}.")

    def test_synthetic_cli_reports_failed_stage_without_raw_error(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            (root / "candidate").mkdir()
            request = root / "build.json"
            request.write_text('{"id":"test-1-build"}', encoding="utf-8")
            script = Path(__file__).resolve().parents[1] / ".github/psub/payload.py"
            result = run([sys.executable, "-B", str(script), "synthetic", str(request), str(root)],
                         capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(result.stderr, "PSUB synthetic evidence failed during fixture creation.\n")

    def test_gpg_uses_keyring_working_directory_and_portable_file_paths(self):
        home = PureWindowsPath(r"D:\runner temp\gpg")
        source = PureWindowsPath(r"D:\runner temp\evidence.zip")
        with patch("payload.shutil.which", return_value="gpg"), \
             patch("payload.subprocess.run", return_value=CompletedProcess([], 0, b"", b"")) as child:
            gpg(home, "--encrypt", source)
        command = child.call_args.args[0]
        self.assertEqual(command[command.index("--homedir") + 1], ".")
        self.assertEqual(child.call_args.kwargs["cwd"], home)
        self.assertEqual(command[-1], "D:/runner temp/evidence.zip")

    def test_recipient_diagnostics_distinguish_inspection_and_import(self):
        armor = "-----BEGIN PGP PUBLIC KEY BLOCK-----\nfixture\n-----END PGP PUBLIC KEY BLOCK-----"
        fingerprint = "A" * 40
        listing = f"pub:::::::::\nfpr:::::::::{fingerprint}:\n".encode()
        failed = CompletedProcess([], 2, b"private output", b"private log")
        passed = CompletedProcess([], 0, listing, b"")
        for executions, message in (
            ([failed], "public-key inspection failed with exit 2"),
            ([passed, failed], "public-key import failed with exit 2"),
        ):
            with self.subTest(message=message), patch("payload.shutil.which", return_value="gpg"), \
                 patch("payload.subprocess.run", side_effect=executions), self.assertRaises(GpgError) as error:
                import_recipient(Path("."), armor, fingerprint)
            self.assertEqual(str(error.exception), f"GnuPG {message}")
        with patch("payload.gpg") as child, self.assertRaisesRegex(GpgError, "one armored public key"):
            import_recipient(Path("."), armor + "\n-----BEGIN PGP PRIVATE KEY BLOCK-----", fingerprint)
        child.assert_not_called()
        with patch("payload.gpg", return_value=b"sec:::::::::\n") as child, \
             self.assertRaisesRegex(GpgError, "contains secret key material"):
            import_recipient(Path("."), armor, fingerprint)
        child.assert_called_once()

    def test_encrypt_private_evidence_with_only_the_recipient_public_key(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            recipient, sender = root / "recipient", root / "sender"
            for home in (recipient, sender):
                home.mkdir(mode=0o700)
            gpg(recipient, "--pinentry-mode", "loopback", "--passphrase", "",
                "--quick-generate-key", "PSUB test recipient", "rsa2048", "encr", "1d")
            fingerprint, = primary_fingerprints(gpg(recipient, "--with-colons", "--list-keys"))
            key = gpg(recipient, "--armor", "--export", fingerprint).decode()
            with self.assertRaisesRegex(ValueError, "fingerprint"):
                import_recipient(sender, key, "0" * 40)
            import_recipient(sender, key.replace("\n", "\r\n"), fingerprint)
            (root / "logs").mkdir()
            (root / "logs" / "setup.log").write_text("private diagnostic fixture")
            plaintext = gather(root, {"status": "passed"})
            encrypted = root / "upload" / "evidence.zip.gpg"
            seal(sender, fingerprint, plaintext, encrypted)
            self.assertEqual(list(encrypted.parent.iterdir()), [encrypted])
            self.assertNotIn(b"private diagnostic fixture", encrypted.read_bytes())
            with self.assertRaisesRegex(ValueError, "GnuPG"):
                gpg(sender, "--decrypt", encrypted)
            recovered = root / "recovered.zip"
            gpg(recipient, "--output", recovered, "--decrypt", encrypted)
            self.assertEqual(digest(recovered), digest(plaintext))
            with ZipFile(recovered) as bundle:
                self.assertEqual(bundle.read("logs/setup.log"), b"private diagnostic fixture")

    def test_synthetic_promotion_accepts_exact_candidate_and_rejects_changes(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            with patch.dict(os.environ, {"GITHUB_OUTPUT": str(root / "outputs")}):
                synthetic(request_record(context(), "build"), root)
            candidate = root / "candidate"
            receipt = candidate / "receipt.json"
            cipher = candidate / "qualification.zip.gpg"
            archive = candidate / "fixture.zip"
            record = request_record(context(PSUB_CANDIDATE_SHA=digest(archive), PSUB_CIPHER_SHA=digest(cipher)), "release")
            original_receipt = receipt.read_bytes()
            for result, code in (("failed", 1), ("cancelled", 1)):
                data = json.loads(original_receipt)
                data.update(result=result, exitCode=code)
                receipt.write_text(json.dumps(data))
                with self.subTest(result=result), self.assertRaisesRegex(ValueError, "successful"):
                    promote(record, root)
            receipt.write_bytes(original_receipt)
            for path, error in ((cipher, "ciphertext"), (archive, "ZIP")):
                original = path.read_bytes()
                path.write_bytes(b"{}")
                with self.subTest(path=path.name), self.assertRaisesRegex(ValueError, error):
                    promote(record, root)
                path.write_bytes(original)
            receipt.unlink()
            with self.assertRaises(FileNotFoundError):
                promote(record, root)
            receipt.write_bytes(original_receipt)
            promote(record, root)
            self.assertEqual(digest(root / "promoted" / "fixture.zip"), record["zipSha256"])


class ProvisioningTests(unittest.TestCase):
    def test_windows_powershell_child_does_not_inherit_the_parent_module_path(self):
        inherited = {"SystemRoot": "windows fixture", "PsModulePath": "PowerShell 7 modules",
                     "PSUB_TEST_MARKER": "keep"}
        with tempfile.TemporaryDirectory() as work, patch.dict(os.environ, inherited):
            root = Path(work)
            process = Mock()
            process.wait.return_value = 3010
            with patch("preflight.subprocess.Popen", return_value=process) as spawn, \
                 patch("preflight.sample_disk", return_value={"D:": 100}):
                with self.assertRaisesRegex(ValueError, "restart"):
                    provision(root / "work", root, ["D:"], {"passes": []}, 1)
            child = {key.casefold(): value for key, value in spawn.call_args.kwargs["env"].items()}
            self.assertNotIn("psmodulepath", child)
            self.assertEqual(child["systemroot"], "windows fixture")
            self.assertEqual(child["psub_test_marker"], "keep")
            self.assertEqual(os.environ["PsModulePath"], "PowerShell 7 modules")

    @unittest.skipUnless(os.name == "nt", "requires Windows PowerShell 5.1")
    def test_windows_powershell_retains_sha256_verification(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            module = root / "parent-modules" / "Microsoft.PowerShell.Utility"
            module.mkdir(parents=True)
            (module / "Microsoft.PowerShell.Utility.psm1").write_text(
                "function Get-FileHash { throw 'Wrong module selected.' }\n"
                "Export-ModuleMember -Function Get-FileHash\n", encoding="ascii",
            )
            scripts = root / "provisioning"
            scripts.mkdir()
            (scripts / "Provision-WindowsBuildEnvironment.ps1").write_text(
                """param([string]$WorkRoot, [string]$Stage)
$ErrorActionPreference = 'Stop'
$file = Join-Path $PSScriptRoot 'payload [fixture]'
$hash = Get-FileHash -LiteralPath $file -Algorithm SHA256
if ($hash.Hash -ne 'BA7816BF8F01CFEA414140DE5DAE2223B00361A396177A9CB410FF61F20015AD') {
    throw 'Fixture SHA-256 mismatch.'
}
$receipt = Join-Path $WorkRoot 'runs/fixture'
$null = New-Item -Path $receipt -ItemType Directory -Force
'{"status":"passed","exitCode":0}' | Set-Content -LiteralPath (Join-Path $receipt 'evidence.json')
""", encoding="ascii",
            )
            payload = scripts / "payload [fixture]"
            payload.write_bytes(b"abc")
            with chdir(root), patch.dict(os.environ, {"PSModulePath": str(module.parent)}):
                report = {"passes": []}
                drive = root.anchor
                self.assertEqual(provision(root / "valid", root, [drive], report, 1)["status"], "passed")
                payload.write_bytes(b"tampered")
                with self.assertRaisesRegex(ValueError, "PowerShell exit"):
                    provision(root / "invalid", root, [drive], report, 2)
            self.assertIn(b"Fixture SHA-256 mismatch.", (root / "provision-2.log").read_bytes())
            self.assertFalse((root / "invalid" / "runs").exists())

    def test_workspace_uses_runner_temp_instead_of_drive_root(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            runner_temp = root / "runner-temp"
            runner_temp.mkdir()

            def check_workspace(_request, _destination, workspace, _report, _volumes):
                self.assertEqual(workspace.parent, runner_temp)
                self.assertTrue(workspace.is_dir())

            # Stub the platform check without changing pathlib's platform.
            windows_os = Mock(environ={"SystemRoot": str(root), "RUNNER_TEMP": str(runner_temp)})
            windows_os.name = "nt"
            with patch("preflight.os", windows_os), redirect_stdout(StringIO()), \
                 patch("preflight.run_workspace", side_effect=check_workspace) as run_job:
                preflight({"profile": "windows-preflight"}, root / "evidence.gpg")
            run_job.assert_called_once()

    def test_safe_stages_and_encrypted_evidence_availability(self):
        for failure, expected, available in (
            ("recipient", "recipient setup failed", False),
            ("probe", "encryption probe failed", False),
            ("provision", "provisioning pass 1 failed", True),
            ("package", "evidence packaging failed", False),
            ("encrypt", "evidence encryption failed", False),
            (None, "evidence encryption started", True),
        ):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as work:
                root = Path(work)
                destination = root / "evidence.gpg"
                outputs = root / "outputs"
                report = {"passes": []}
                public = StringIO()
                private_error = OSError("private diagnostic marker")
                sealed_report = {}

                def encrypt(_home, _fingerprint, source, target):
                    if (failure == "encrypt" and target == destination) or (
                        failure == "probe" and target != destination
                    ):
                        raise private_error
                    if target == destination:
                        with ZipFile(source) as bundle:
                            sealed_report.update(json.loads(bundle.read("disk-and-image.json")))
                    target.write_bytes(b"synthetic ciphertext")

                with patch.dict(os.environ, {"PSUB_RECIPIENT_KEY": "private fixture marker",
                                             "GITHUB_OUTPUT": str(outputs)}), \
                     patch("preflight.import_recipient", side_effect=private_error if failure == "recipient" else None), \
                     patch("preflight.sample_disk", return_value={"D:": 100}), \
                     patch("preflight.provision", return_value={"actions": []},
                           side_effect=private_error if failure == "provision" else None) as provisioner, \
                     patch("preflight.gather", wraps=gather,
                           side_effect=private_error if failure == "package" else None), \
                     patch("preflight.seal", side_effect=encrypt), redirect_stdout(public), redirect_stderr(public):
                    args = ({"recipientFingerprint": "A" * 40}, destination, root, report, ["D:"])
                    if failure:
                        with self.assertRaises(OSError):
                            run_workspace(*args)
                    else:
                        run_workspace(*args)
                if failure in ("recipient", "probe"):
                    provisioner.assert_not_called()
                self.assertIn(expected, public.getvalue())
                self.assertNotIn("private", public.getvalue())
                self.assertEqual(destination.is_file(), available)
                self.assertEqual(outputs.is_file(), available)
                if available:
                    self.assertEqual(outputs.read_text().strip(), "encrypted_evidence=true")
                if failure == "provision":
                    self.assertEqual(sealed_report["error"], "private diagnostic marker")
                    self.assertEqual(sealed_report["baseline"], {"D:": 100})

    def test_sampling_and_existing_provisioner_on_success_and_restart(self):
        for exit_code in (0, 3010):
            with self.subTest(code=exit_code), tempfile.TemporaryDirectory() as work:
                root = Path(work)
                evidence = root / "work" / "runs" / "fixture" / "evidence.json"
                report = {"passes": []}

                def spawn(command, **kwargs):
                    self.assertTrue(command[command.index("-File") + 1].endswith("Provision-WindowsBuildEnvironment.ps1"))
                    self.assertEqual(command[command.index("-Stage") + 1], "All")
                    self.assertIn("-HostedBootstrap", command)
                    self.assertNotIn("-TestCompatibility", command)
                    evidence.parent.mkdir(parents=True)
                    evidence.write_text('{"status":"passed","exitCode":0}', encoding="utf-8-sig")
                    return process

                process = Mock()
                process.wait.side_effect = [TimeoutExpired("fixture", 2), exit_code]
                samples = [{"X:": 30}, {"X:": 10}, {"X:": 20}]
                with patch.dict(os.environ, {"SystemRoot": str(root)}), \
                     patch("preflight.subprocess.Popen", side_effect=spawn), \
                     patch("preflight.sample_disk", side_effect=samples):
                    if exit_code:
                        with self.assertRaisesRegex(ValueError, "restart"):
                            provision(root / "work", root, ["X:"], report, 1)
                    else:
                        self.assertEqual(provision(root / "work", root, ["X:"], report, 1)["status"], "passed")
                self.assertEqual(report["passes"][0], {
                    "exitCode": exit_code, "initial": samples[0], "minimum": samples[1], "after": samples[2],
                })


if __name__ == "__main__":
    unittest.main()
