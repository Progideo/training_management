"""Local Docker only. No credentials, exposed ports, remote databases or published logs."""

import argparse
import contextlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import textwrap
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import deps  # noqa: E402

ODOO = "odoo@sha256:d6055b1c76fab523e9e441c8ce89d8392c634a18f28f604ad4b4d89c9dcff11b"
PG = "postgres:18.6-bookworm@sha256:5c4783a8cc3f0074912164f94dfa1be4e043438f0f707cf968d7af9a0d31a2c8"
CORE = "training_lti"
TUTOR = "training_management_lti"
EL = "training_elearning_lti"
SALE = "training_elearning_sale"


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def plan(tm, el):
    if el:
        names = (el / "ci/lti/cases.txt").read_text().splitlines()
        require(len(set(names)) == len(names) == 16, "EL inventory")
        sales = ["TestLtiActivity.test_d01_order", "TestLtiActivity.test_d01_seat"]
        return [("-i", EL, names), ("-i", SALE, []), ("-u", EL, names + sales)]
    names = (tm / "tests/ci/lti/cases.txt").read_text().splitlines()
    core = [n for n in names if n.startswith("TestD00Core.")]
    tutors = [n for n in names if n.startswith("TestD00Tutor.")]
    require(len(set(names)) == len(names) == 21 and len(core) == 5 and len(tutors) == 16, "TM inventory")
    return [("-i", CORE, core), ("-i", TUTOR, tutors), ("-u", CORE + "," + TUTOR, names)]


def verdict(code, log, expected):
    require(code == 0 and not re.search(r"(?m)^(?:ERROR|CRITICAL|FATAL|FAIL)\b", log), "Odoo exit")
    require(
        not re.search(
            r"(?m)^.*\d+ (ERROR|CRITICAL|FATAL) |Traceback \(most recent call last\)|"
            r"(?i:\bskipped\b.*Test\w+|Test\w+.*\bskipped\b|\b[1-9]\d* skipped)",
            log,
        ),
        "Odoo errors",
    )
    if not expected:
        require("Modules loaded." in log, "Missing installation")
        return
    totals = re.findall(r"\b(\d+) failed, (\d+) error\(s\) of (\d+) tests?\b", log)
    starts = re.findall(r"\bStarting (\w+\.test_\w+)\b", log)
    actual = [n for n in starts if n.startswith(("TestD00", "TestLti"))]
    require(len(totals) == 1 and totals[0][:2] == ("0", "0") and int(totals[0][2]) == len(starts), "Odoo summary")
    require(sorted(actual) == sorted(expected), "LTI test selection")


def docker(*args, timeout=900):
    p = subprocess.run(
        ["docker", *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT if args[0] == "start" else subprocess.PIPE,
        text=True,
        timeout=timeout,
        errors="replace",
    )
    require(p.returncode == 0, "Docker " + args[0])
    return p.stdout.strip()


def run(tm, el=None):
    stages = plan(tm, el)
    require(
        not os.getenv("DOCKER_CONTEXT") or os.getenv("DOCKER_CONTEXT") in ("desktop-linux", "default"),
        "Unexpected context",
    )
    require(
        not os.getenv("DOCKER_HOST")
        and docker("context", "inspect", "--format", "{{.Endpoints.docker.Host}}").startswith("unix:///"),
        "Local Docker required",
    )
    with tempfile.TemporaryDirectory() as folder, contextlib.ExitStack() as cleanup:
        root = Path(folder)
        # Only mounted subdirectories need to be readable by the Odoo user.
        libs = root / "libs"
        deps.prepare(libs)
        addons = root / "addons"
        modules = [CORE, "training_catalog"]
        modules += ["training_interactive"] if el else ["training_management", TUTOR]
        for name in modules:
            shutil.copytree(tm / "addons" / name, addons / name)
        if el:
            for name in (EL, SALE, "training_elearning"):
                shutil.copytree(el / "addons" / name, addons / name)
        for image in (ODOO, PG):
            docker("pull", "--platform=linux/amd64", image)
        net = "lti-" + secrets.token_hex(8)
        db = net + "-pg"
        flags = [
            "--platform=linux/amd64",
            "--network",
            net,
            "--pull=never",
            "--log-driver=none",
            "--security-opt=no-new-privileges",
        ]
        docker("network", "create", "--internal", net)
        cleanup.callback(docker, "network", "rm", net)
        docker("volume", "create", net)
        cleanup.callback(docker, "volume", "rm", net)
        docker("create", *flags, "--name", db, "-e", "POSTGRES_USER=dummy", "-e", "POSTGRES_PASSWORD=dummy", PG)
        cleanup.callback(docker, "rm", "-fv", db)
        docker("start", db)
        for _ in range(90):
            if not subprocess.run(
                ["docker", "exec", db, "pg_isready", "-h", "127.0.0.1", "-U", "dummy"], capture_output=True, timeout=10
            ).returncode:
                break
            time.sleep(1)
        else:
            raise RuntimeError("PostgreSQL unavailable")
        docker("exec", db, "createdb", "-U", "dummy", "lti_test")
        for flag, modules, cases in stages:
            if el and flag == "-u":
                extra = (el / "ci/lti/commercial.py").read_text().replace("D01_BASELINE", "False")
                with (addons / EL / "tests/test_activity.py").open("a") as target:
                    target.write("\n\n" + textwrap.indent(extra, "    "))
            tests = []
            if cases:
                tests = ["--test-enable", "--test-tags=" + ",".join("/" + m for m in modules.split(","))]
            for directory in (addons, libs):
                for path in [directory, *directory.rglob("*")]:
                    path.chmod(0o755 if path.is_dir() else 0o644)
            print("LTI_STAGE", flag, modules, len(cases), flush=True)
            job = docker(
                "create",
                *flags,
                "--memory=3g",
                "--cpus=2",
                "-e",
                "PYTHONPATH=/opt/lti/libs",
                "-v",
                f"{libs}:/opt/lti/libs:ro",
                "-v",
                f"{addons}:/mnt/extra-addons:ro",
                "-v",
                net + ":/var/lib/odoo",
                "--entrypoint",
                "python3",
                ODOO,
                "/usr/bin/odoo",
                "-d",
                "lti_test",
                "--db_host=" + db,
                "--db_user=dummy",
                "--db_password=dummy",
                "--addons-path=/mnt/extra-addons",
                "--workers=0",
                "--max-cron-threads=0",
                "--smtp=127.0.0.1",
                "--smtp-port=1",
                "--log-handler=werkzeug:WARNING",
                "--log-handler=odoo.http.server:WARNING",
                "--without-demo",
                "--stop-after-init",
                flag,
                modules,
                *tests,
            )
            try:
                log = docker("start", "-a", job, timeout=1500)
                require(
                    docker("inspect", "-f", "{{.State.ExitCode}} {{.State.OOMKilled}}", job) == "0 false",
                    "Odoo process",
                )
                verdict(0, log, cases)
                installed = docker(
                    "exec",
                    db,
                    "psql",
                    "-U",
                    "dummy",
                    "-d",
                    "lti_test",
                    "-Atc",
                    "SELECT name FROM ir_module_module WHERE state='installed'",
                ).splitlines()
                require(set(modules.split(",")) <= set(installed), "Missing module")
                if el:
                    require(
                        TUTOR not in installed
                        and "training_management" not in installed
                        and ((SALE in installed) == (modules != EL or flag == "-u")),
                        "EL isolation",
                    )
                else:
                    require(
                        "training_elearning" not in installed and (TUTOR in installed) == (modules != CORE),
                        "TM isolation",
                    )
                print("LTI_PASS", len(cases)) if cases else print("LTI_SALE_INSTALLED")
            finally:
                docker("rm", "-fv", job)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--elearning", action="store_true")
    args = parser.parse_args()
    repo = HERE.parents[2]
    if args.elearning:
        pin = json.loads(Path("compatibility.json").read_text())["training_management"]["commit"]
        require(
            re.fullmatch("[0-9a-f]{40}", pin)
            and subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip() == pin,
            "TM revision",
        )
    run(repo, Path.cwd() if args.elearning else None)
    print("LTI_CI_OK")
