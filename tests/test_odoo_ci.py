"""Coverage conservation, isolated orchestration and fail-closed CI evidence."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests/ci"))
import run_suite as runner  # noqa: E402
import check_results as gate  # noqa: E402
import check_inventory as inventory  # noqa: E402

PLAN = runner.PLAN

FAKE_DOCKER = r"""#!/usr/bin/env python3
import json,os,sys
from pathlib import Path
args=sys.argv[1:]
file=Path(os.environ['CI_DOCKER_TRACE'])
data=sys.stdin.buffer.read().decode() if 'shell' in args else ''
with file.open('a') as stream:stream.write(json.dumps({'args':args,'stdin':data})+'\n')
if args[0]=='inspect': print('healthy');sys.exit(0)
if args[:2] in (['volume','inspect'], ['container','inspect'], ['network','inspect']):sys.exit(1)
if os.environ.get('CI_FAIL_PATTERN') and any(os.environ['CI_FAIL_PATTERN'] in a for a in args):sys.exit(42)
print('Synthetic Docker orchestration evidence (no Odoo executed)')
if '--test-enable' in args:
 print('0 failed, 0 error(s) of 12 tests')
 for arg in args:
  if arg.startswith('--test-tags='):
   for addon in arg.split('=',1)[1].split(','): print('odoo.tests.stats: '+addon.lstrip('/')+': 12 tests')
if 'CUMULATIVE_FRENCH_WEBSITE_READY' in data: print('CUMULATIVE_FRENCH_WEBSITE_READY')
"""


def original(path):
    return subprocess.check_output(["git", "show", PLAN["source_commit"] + ":" + path], cwd=ROOT, text=True)


def normalize_migration(text):
    # Only redundant addon suite launches move. Every installation/update, probe,
    # historical revision and phase on a persisted database remains unchanged.
    text = (
        "\n".join(
            line
            for line in text.splitlines()
            if not re.search(r"\bstep (fresh|core_without_survey|french_prepare|french_http) run_odoo\b", line)
        )
        + "\n"
    )
    text = re.sub(r" --test-enable| --test-tags=[^\s\\]+", "", text)
    # The pre-upgrade S08 capture must use its matching historical registry.
    # Preserve its source revision, fixture, probe and every comparison verbatim.
    text = text.replace(
        "\nS08_PHASE=prepare step fixture_baseline run_odoo",
        '\nTM_ADDONS_DIR="$work_dir/addons" S08_PHASE=prepare step fixture_baseline run_odoo',
    )
    # S09.3 also captures history before installing the new catalogue dependency.
    text = text.replace(
        "\nS093_PHASE=baseline step history_baseline run_odoo",
        '\nTM_ADDONS_DIR="$work_dir/addons" S093_PHASE=baseline step history_baseline run_odoo',
    )
    # Current upgrades must also refresh the shared libraries used by current
    # XML and models. This adds no install step and removes no original module,
    # historical source, fixture, migration operation or preservation check.
    text = text.replace(" -u training_", " -u training_catalog,training_interactive,training_mock_exam,training_")
    return (
        text.replace("real Odoo tests and concurrent reservations", "migration and concurrent reservations").rstrip()
        + "\n"
    )


class Coverage(unittest.TestCase):
    def test_every_migration_operation_and_probe_is_preserved(self):
        historical = set(inventory.source_files(ROOT, PLAN["source_commit"], "tests/ci"))
        current_scripts = {entry["script"] for entry in PLAN["migrations"]}
        self.assertLessEqual(
            {p for p in historical if p.startswith("tests/ci/run") and p.endswith(".sh")}, current_scripts
        )
        for path in sorted(current_scripts & historical):
            with self.subTest(path=path):
                self.assertEqual((ROOT / path).read_text(), normalize_migration(original(path)))
        for name in inventory.source_files(ROOT, PLAN["source_commit"], "tests/probes"):
            path = ROOT / name
            if name == "tests/probes/s091_history.py":
                # The complete fixture and full-column/PDF capture stay frozen.
                # Only verification admits S09.4's explicitly checked new NULLs.
                self.assertEqual(path.read_text().split("\nelse:\n")[0], original(name).split("\nelse:\n")[0])
                self.assertIn("assert actual == expected", path.read_text())
                self.assertIn("assert after.pop(column) is None", path.read_text())
            elif name in ("tests/probes/s07_history.py", "tests/probes/c06_attendance_history.py"):
                # New half-day keys must identify old rows as legacy; all original
                # columns, fixtures and comparisons remain byte-for-byte checked.
                addition = (
                    '        if table == "training_attendance":\n'
                    "            for row in records[table]:\n"
                    '                if "period_key" in row:\n'
                    '                    assert row.pop("period_key") == "legacy"\n'
                )
                self.assertIn(addition, path.read_text())
                preserved = path.read_text().replace(addition, "")
                # P3-5 retired exactly these two unused session columns. Every other
                # column, fixture and comparison stays byte-for-byte checked.
                retired = (
                    '        if table == "training_session":\n'
                    "            # Colonnes retirées explicitement par la migration 20.0.2.13.0 (P3-5), sans effet fonctionnel.\n"
                    "            for row in records[table]:\n"
                    '                row.pop("attendance_before", None)\n'
                    '                row.pop("attendance_after", None)\n'
                )
                self.assertIn(retired, preserved)
                preserved = preserved.replace(retired, "")
                if name == "tests/probes/s07_history.py":
                    # Admit exactly the signature opt-in guard, including its
                    # assertion that no old event acquired a signature. Keep the
                    # original fixture and every original-column comparison frozen.
                    signatures = (
                        '        if table == "training_attendance_event":\n'
                        "            for row in records[table]:\n"
                        "                # New opt-in fields must stay empty on every historical event.\n"
                        "                # Compare all original columns unchanged across the old baseline.\n"
                        '                for added in ("signature", "signature_version", "signature_digest"):\n'
                        "                    if added in row:\n"
                        '                        assert row.pop(added) in (None, False, 0), (row["id"], added)\n'
                    )
                    self.assertIn(signatures, preserved)
                    preserved = preserved.replace(signatures, "")
                self.assertEqual(preserved, original(name))
            elif name == "tests/probes/s093_history.py":
                # P3-5 retired exactly these two unused columns from the full-column capture.
                retired = "        AND column_name NOT IN ('attendance_before', 'attendance_after')\n"
                self.assertEqual(path.read_text().count(retired), 1)
                self.assertEqual(path.read_text().replace(retired, ""), original(name))
            elif name == "tests/probes/s08_history.py":
                # P20 admits only its disabled opt-in on historical dossiers.
                # All original comparisons and the absence of public registration stay checked.
                addition = (
                    "    # P20: new opt-in stays disabled; all original columns remain compared below.\n"
                    '    for row in result["training_closure"]:\n'
                    '        if "verify_certificates" in row:\n'
                    '            assert row.pop("verify_certificates") in (None, False)\n'
                    '    if "training.certificate.verification" in env:\n'
                    '        assert not env["training.certificate.verification"].search([("dossier_id", "=", dossier.id)])\n'
                )
                self.assertIn(addition, path.read_text())
                self.assertEqual(path.read_text().replace(addition, ""), original(name))
            elif name == "tests/probes/p09_history.py":
                addition = '            "training_course": ["presentation", "general_objectives"],\n'
                self.assertIn(addition, path.read_text())
                context = '            "survey_user_input": ["mock_context_key", "mock_reader_group_id", "mock_company_id"],\n'
                self.assertIn(context, path.read_text())
                activity = '                "exam_obligation",\n'
                self.assertIn(activity, path.read_text())
                self.assertEqual(
                    path.read_text().replace(addition, "").replace(context, "").replace(activity, ""), original(name)
                )
            elif name == "tests/probes/s092_history.py":
                addition = (
                    '        if table == "survey_user_input":\n'
                    "            for row in result[table]:\n"
                    '                for added in ("mock_context_key", "mock_reader_group_id", "mock_company_id"):\n'
                    "                    if added in row:\n"
                    "                        assert row.pop(added) is None\n"
                )
                self.assertIn(addition, path.read_text())
                self.assertEqual(path.read_text().replace(addition, ""), original(name))
            elif name == "tests/probes/closure_continuity_history.py":
                addition = (
                    "    rows = [row[0] for row in env.cr.fetchall()]\n"
                    '    if table == "training_learning_activity":\n'
                    "        for row in rows:\n"
                    '            if "exam_obligation" in row:\n'
                    '                assert row.pop("exam_obligation") is None, "Never backfill legacy exam obligations"\n'
                    "    return json.dumps(rows, sort_keys=True, default=str)"
                )
                self.assertIn(addition, path.read_text())
                self.assertEqual(
                    path.read_text().replace(
                        addition,
                        "    return json.dumps([row[0] for row in env.cr.fetchall()], sort_keys=True, default=str)",
                    ),
                    original(name),
                )
            elif name == "tests/probes/catalogue_pdf_history.py":
                addition = "\n\ndef expected_visibility_default(spec):\n" + (
                    "    # The shared catalogue now installs native Website on an old base without it.\n"
                    "    # Its new visibility column has no SQL default; existing defaults stay exact.\n"
                    '    return spec["visibility_default"] if spec["visibility_default"] is not None else [None]\n'
                )
                self.assertIn(addition, path.read_text())
                preserved = (
                    path.read_text()
                    .replace(addition, "")
                    .replace("== expected_visibility_default(spec)", '== spec["visibility_default"]')
                )
                self.assertEqual(preserved, original(name))
            elif name == "tests/probes/catalogue_upgrade_probe.py":
                # UX review of 8 December 2026: the course action is named « Formations » in
                # French. Only this expected label changes; the probe stays byte-for-byte checked.
                renamed = (
                    '    assert env.ref("training_management.action_training_courses")'
                    '.with_context(lang="fr_FR").name == "Formations"\n'
                )
                self.assertIn(renamed, path.read_text())
                self.assertEqual(
                    path.read_text().replace(
                        renamed,
                        "    assert (\n"
                        '        env.ref("training_management.action_training_courses")'
                        '.with_context(lang="fr_FR").name == "Formations standards"\n'
                        "    )\n",
                    ),
                    original(name),
                )
            else:
                self.assertEqual(path.read_text(), original(name))
        self.assertEqual(len(PLAN["migrations"]), 25)

    def test_migration_phases_match_historical_contracts_except_relocated_tests(self):
        base = json.loads((ROOT / "tests/ci/coverage.json").read_text())["scenarios"]
        specialized = json.loads((ROOT / "tests/ci/workflow_coverage.json").read_text())
        specialized = {**specialized["jobs"], **specialized.get("extensions", {})}
        self.assertEqual({entry["id"] for entry in PLAN["migrations"][:4]}, set(base))
        self.assertLessEqual(
            {item["script"] for item in specialized.values()}, {entry["script"] for entry in PLAN["migrations"]}
        )
        for entry in PLAN["migrations"]:
            if entry["id"] in base:
                expected = [step["step"] for step in base[entry["id"]]]
            elif entry["id"] in ("native_commercial", "native_rules"):
                self.assertEqual(entry["script"], f"tests/ci/run_{entry['id']}.sh")
                expected = [
                    "baseline",
                    "catalogue_prepare",
                    "documents_prepare",
                    "exact_prepare",
                    "upgrade",
                    "documents_preserved",
                    "catalogue_preserved",
                    "exact_preserved",
                    "repeat_upgrade",
                    "repeat_preserved",
                ]
            else:
                contract = next(item for item in specialized.values() if item["script"] == entry["script"])
                expected = [step for step in contract["steps"] if step not in PLAN["relocated_steps"]]
            self.assertEqual(entry["steps"], expected)

    def test_all_addon_test_modules_are_imported_and_existing_tests_retained(self):
        inventory.validate(ROOT, PLAN["source_commit"])

    def test_only_configuration_matrix_and_common_verdict(self):
        workflow = yaml.safe_load((ROOT / ".github/workflows/odoo.yml").read_text())
        jobs = workflow["jobs"]
        self.assertEqual(set(jobs), {*gate.REQUIRED_JOBS, "validation"})
        matrix = jobs["suite"]["strategy"]
        self.assertFalse(matrix["fail-fast"])
        self.assertEqual({item["configuration"] for item in matrix["matrix"]["include"]}, set(PLAN["configurations"]))
        for name, job in jobs.items():
            if name != "suite":
                self.assertNotIn("strategy", job)
            self.assertNotIn("continue-on-error", job)
        self.assertEqual(set(jobs["validation"]["needs"]), gate.REQUIRED_JOBS)
        self.assertEqual(jobs["validation"]["if"], "${{ always() }}")
        self.assertEqual(jobs["validation"]["name"], "Validation CI Odoo")
        self.assertEqual(workflow["permissions"], {"contents": "read"})
        self.assertEqual(len(matrix["matrix"]["include"]), 8)


class InventoryRegressions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.folder = self.root / "addons/training_management/tests"
        self.folder.mkdir(parents=True)
        self.init = self.folder / "__init__.py"
        self.init.write_text("from . import test_existing\n")
        self.existing = self.folder / "test_existing.py"
        self.existing.write_text("class TestExisting:\n    def test_existing(self):\n        assert True\n")
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        subprocess.run(["git", "add", "."], cwd=self.root, check=True)
        subprocess.run(
            [
                "git",
                "-c",
                "user.name=Fictional CI",
                "-c",
                "user.email=ci@example.invalid",
                "-c",
                "commit.gpgsign=false",
                "commit",
                "-qm",
                "baseline",
            ],
            cwd=self.root,
            check=True,
        )

    def test_new_imported_file_and_method_enrich_the_suite(self):
        self.init.write_text(self.init.read_text() + "from . import test_future\n")
        (self.folder / "test_future.py").write_text(
            "class TestFuture:\n    def test_future(self):\n        assert True\n"
        )
        self.existing.write_text(self.existing.read_text() + "    def test_more(self):\n        assert True\n")
        inventory.validate(self.root, "HEAD")

    def test_deleted_file_even_with_removed_import_is_rejected(self):
        self.existing.unlink()
        self.init.write_text("")
        with self.assertRaisesRegex(ValueError, "Deleted baseline test files"):
            inventory.validate(self.root, "HEAD")

    def test_deleted_method_is_rejected(self):
        self.existing.write_text("class TestExisting:\n    pass\n")
        with self.assertRaisesRegex(ValueError, "Deleted baseline test methods"):
            inventory.validate(self.root, "HEAD")

    def test_new_unimported_file_is_rejected(self):
        (self.folder / "test_future.py").write_text(
            "class TestFuture:\n    def test_future(self):\n        assert True\n"
        )
        with self.assertRaisesRegex(ValueError, "not imported"):
            inventory.validate(self.root, "HEAD")

    def test_import_from_an_unrelated_module_is_not_odoo_discovery(self):
        self.init.write_text("from unrelated import test_existing\n")
        with self.assertRaisesRegex(ValueError, "not imported"):
            inventory.validate(self.root, "HEAD")


class Orchestration(unittest.TestCase):
    def run_plan(self, name, fail_pattern=None, missing_rg=False):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        docker = folder / "docker"
        docker.write_text(FAKE_DOCKER)
        docker.chmod(0o755)
        # Unit orchestration is self-contained on runners without ripgrep.
        # The real migration job installs the actual tool before starting Docker.
        if not missing_rg:
            rg = folder / "rg"
            rg.write_text(
                "#!/usr/bin/env python3\nimport re,sys\nfrom pathlib import Path\nsys.exit(0 if re.search(sys.argv[-2], Path(sys.argv[-1]).read_text()) else 1)\n"
            )
            rg.chmod(0o755)
        trace = folder / "trace.jsonl"
        env = {
            **os.environ,
            "PATH": str(folder) if missing_rg else str(folder) + os.pathsep + os.environ["PATH"],
            "CI_DOCKER_TRACE": str(trace),
            "TM_CI_ID": "contract",
            "TM_RESULTS_DIR": str(folder / "results"),
        }
        if fail_pattern:
            env["CI_FAIL_PATTERN"] = fail_pattern
        result = subprocess.run(
            [sys.executable, str(ROOT / "tests/ci/run_suite.py"), name], env=env, capture_output=True, text=True
        )
        events = [json.loads(line) for line in trace.read_text().splitlines()] if trace.exists() else []
        return result, events, folder / "results"

    def test_one_complete_suite_per_configuration_with_http_and_french(self):
        for name, config in PLAN["configurations"].items():
            with self.subTest(configuration=name):
                result, events, folder = self.run_plan(name)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                runs = [event for event in events if event["args"][0] == "run" and "odoo" in event["args"]]
                tests = [event for event in runs if "--test-enable" in event["args"]]
                self.assertEqual(len(tests), 1)
                self.assertIn("--test-tags=" + ",".join("/" + addon for addon in config["addons"]), tests[0]["args"])
                self.assertNotIn("--no-http", tests[0]["args"])
                self.assertEqual(
                    any("CUMULATIVE_FRENCH_WEBSITE_READY" in event["stdin"] for event in runs),
                    config.get("language") == "fr_FR",
                )
                self.assertTrue((folder / f"suite-{name}" / "success.json").exists())
                self.assertTrue(any(event["args"][:2] == ["network", "rm"] for event in events))

    def test_every_migration_runs_without_launching_addon_tests(self):
        result, events, folder = self.run_plan("migrations")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(any("--test-enable" in event["args"] for event in events))
        networks = [event["args"][-1] for event in events if event["args"][:2] == ["network", "create"]]
        self.assertEqual(len(networks), len(PLAN["migrations"]))
        self.assertEqual(len(set(networks)), len(networks))
        for entry in PLAN["migrations"]:
            self.assertTrue((folder / "migrations" / entry["id"] / "success.json").exists())
            for phase in entry["steps"]:
                self.assertTrue((folder / "migrations" / entry["id"] / f"{phase}.log").stat().st_size)

    def test_failed_suite_has_no_success_marker_and_cleans_resources(self):
        result, events, folder = self.run_plan("full", "--test-enable")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((folder / "suite-full/success.json").exists())
        self.assertTrue(any(event["args"][:2] == ["network", "rm"] for event in events))

    def test_failed_retry_invalidates_previous_success_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            results = Path(directory)
            for name in ("suite-core", "migrations/s08"):
                folder = results / name
                folder.mkdir(parents=True)
                (folder / "success.json").write_text("stale success")
            with patch.object(runner.Database, "__enter__", side_effect=RuntimeError("injected setup failure")):
                with self.assertRaises(RuntimeError):
                    runner.suite("core", results)
                with self.assertRaises(RuntimeError):
                    runner.migration(next(entry for entry in PLAN["migrations"] if entry["id"] == "s08"), results)
            self.assertFalse((results / "suite-core/success.json").exists())
            self.assertFalse((results / "migrations/s08/success.json").exists())

    def test_existing_network_is_never_cleaned_after_name_collision(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(runner, "checked", side_effect=RuntimeError("network already exists")):
                with patch.object(runner.subprocess, "run", return_value=subprocess.CompletedProcess([], 1)) as command:
                    with self.assertRaises(RuntimeError):
                        with runner.Database("collision", Path(directory)):
                            self.fail("Setup should fail before entering the database")
            self.assertEqual(len(command.call_args_list), 4)
            self.assertTrue(all(call.args[0][2] == "inspect" for call in command.call_args_list))

    def test_preexisting_container_or_volume_is_refused_without_mutation(self):
        for index in range(4):
            with self.subTest(resource=index), tempfile.TemporaryDirectory() as directory:
                states = [subprocess.CompletedProcess([], int(i != index)) for i in range(index + 1)]
                with patch.object(runner.subprocess, "run", side_effect=states) as command:
                    with patch.object(runner, "checked") as mutation:
                        with self.assertRaisesRegex(RuntimeError, "already exists"):
                            with runner.Database("collision", Path(directory)):
                                self.fail("Pre-existing resources must be refused")
                mutation.assert_not_called()
                self.assertEqual(len(command.call_args_list), index + 1)

    def test_failed_migration_does_not_hide_other_results_or_publish_success(self):
        result, _, folder = self.run_plan("migrations", "tm_catpdf_test_upgrade")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((folder / "migrations/catalogue/success.json").exists())
        self.assertTrue((folder / "migrations/s093/success.json").exists())

    def test_missing_migration_log_reader_never_starts_docker(self):
        result, events, _ = self.run_plan("migrations", missing_rg=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ripgrep (rg) is required", result.stderr)
        self.assertEqual(events, [])

    def test_unknown_configuration_never_starts_docker(self):
        result, events, _ = self.run_plan("S09")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(events, [])


class FinalGate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.results = Path(self.tmp.name)
        self.needs = {job: {"result": "success"} for job in gate.REQUIRED_JOBS}
        for name, config in PLAN["configurations"].items():
            folder = self.results / f"suite-{name}-results"
            folder.mkdir()
            (folder / "success.json").write_text(json.dumps({"configuration": name, "addons": config["addons"]}))
            (folder / "bootstrap.log").write_text("Synthetic install evidence")
            if config.get("language") == "fr_FR":
                (folder / "french.log").write_text("CUMULATIVE_FRENCH_WEBSITE_READY")
            (folder / "tests.log").write_text(
                "0 failed, 0 error(s) of 12 tests\n"
                + "\n".join(f"odoo.tests.stats: {addon}: 12 tests" for addon in config["addons"])
            )
        for entry in PLAN["migrations"]:
            folder = self.results / "migrations-results" / entry["id"]
            folder.mkdir(parents=True)
            (folder / "success.json").write_text(json.dumps({"migration": entry["id"], "steps": entry["steps"]}))
            for step in entry["steps"]:
                (folder / f"{step}.log").write_text("Synthetic migration evidence")

    def test_complete_success(self):
        gate.validate(self.needs, self.results)

    def test_every_unsuccessful_or_missing_job_is_rejected(self):
        for name in self.needs:
            for state in ("failure", "cancelled", "skipped", "neutral", None):
                with self.subTest(name=name, state=state), self.assertRaises(ValueError):
                    gate.validate({**self.needs, name: {"result": state}}, self.results)
            with self.assertRaises(ValueError):
                gate.validate({key: value for key, value in self.needs.items() if key != name}, self.results)

    def test_missing_empty_and_failed_logs_or_markers_are_rejected(self):
        for path in self.results.rglob("*"):
            if not path.is_file() or path.name == "french.log" and "website" not in str(path):
                continue
            saved = path.read_text()
            for replacement in (None, "", "Traceback (most recent call last):\nAssertionError"):
                with self.subTest(path=path, replacement=replacement):
                    path.unlink() if replacement is None else path.write_text(replacement)
                    with self.assertRaises((ValueError, OSError)):
                        gate.validate(self.needs, self.results)
                    path.write_text(saved)

    def test_zero_tests_and_failed_odoo_results_are_rejected(self):
        path = self.results / "suite-core-results/tests.log"
        for text in ("0 failed, 0 error(s) of 0 tests", "1 failed, 0 error(s) of 12 tests", "Odoo started"):
            path.write_text(text)
            with self.assertRaises(ValueError):
                gate.validate(self.needs, self.results)

    def test_expected_security_exception_log_does_not_override_successful_test_result(self):
        path = self.results / "suite-sale-results/tests.log"
        path.write_text(
            path.read_text() + "\nTraceback (most recent call last):\nExpected AccessError in mail denial test"
        )
        gate.validate(self.needs, self.results)

    def test_missing_selected_addon_cannot_hide_behind_other_tests(self):
        path = self.results / "suite-full-results/tests.log"
        path.write_text(path.read_text().replace("odoo.tests.stats: training_management_survey: 12 tests", ""))
        with self.assertRaises(ValueError):
            gate.validate(self.needs, self.results)

    def test_failure_produces_failed_summary_and_exit_status(self):
        summary = self.results / "summary.md"
        result = subprocess.run(
            [sys.executable, str(ROOT / "tests/ci/check_results.py")],
            cwd=self.results,
            env={**os.environ, "NEEDS_JSON": "{}", "GITHUB_STEP_SUMMARY": str(summary)},
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Validation Training Management : échec", summary.read_text())


if __name__ == "__main__":
    unittest.main()
