"""Tests for the lab frameworks of labs.py: pytest, Jupyter and Docker Compose, and the `tools` command.

Most tests put only small fake programs on PATH, so they run on every machine and in a second. The classes whose
names start with Real use the real tools, and are skipped where a tool is missing. CI prints each tool's version
first, so that a skip can't go unseen there.
"""

import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_labs import SKILL, Workspace, labs, plan, plan_lab  # noqa: E402

SCRIPT = SKILL / "scripts/labs.py"
IMAGE = "busybox:1.37"

# python3 without pytest: every other command goes to the real Python.
FAKE_PYTHON = """
import os, sys
if sys.argv[1:3] == ["-m", "pytest"]:
    sys.exit(f"{sys.executable}: No module named pytest")
os.execv(sys.executable, [sys.executable, *sys.argv[1:]])
"""
# python3 with pytest: a test run ends with the exit code in exit.txt.
FAKE_PYTEST = """
import os, sys
if sys.argv[1:3] != ["-m", "pytest"]:
    os.execv(sys.executable, [sys.executable, *sys.argv[1:]])
if "--version" in sys.argv:
    print("pytest 9.9.9")
    sys.exit(0)
print("pytest.ini:", repr(open("pytest.ini").read()))
sys.exit(int(open("exit.txt").read()))
"""
# `jupyter execute`: runs the code cells of a notebook, and saves the outputs with --inplace.
FAKE_JUPYTER = """
import contextlib, io, json, sys
if sys.argv[1] != "execute":
    sys.exit("only execute")
path = sys.argv[-1]
book = json.load(open(path))
space = {}
for cell in book["cells"]:
    if cell["cell_type"] == "code":
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            exec("".join(cell["source"]), space)
        cell["outputs"] = [{"output_type": "stream", "name": "stdout", "text": [out.getvalue()]}]
if "--inplace" in sys.argv:
    json.dump(book, open(path, "w"))
"""
BROKEN = "import sys\nsys.exit('ModuleNotFoundError: broken install')\n"
# `docker`: writes down each command. `config` prints the settings in docker.json. `up` prints out.txt and ends with
# the exit code in exit.txt, as if the lab's `check` container had run.
FAKE_DOCKER = """
import json, os, sys, time
from pathlib import Path
here = Path(__file__).resolve().parent
settings = json.loads((here / "docker.json").read_text())
args = sys.argv[1:]
project = args[args.index("-p") + 1] if "-p" in args else None
sub = next((a for a in args if a in ("info", "version", "config", "pull", "build", "up", "down")), None)
with open(here / "docker.log", "a") as log:
    log.write(json.dumps({"sub": sub, "project": project, "args": args, "env": sorted(os.environ)}) + "\\n")
if sub == "config":
    print(json.dumps(settings["config"]).replace("PROJECT", project).replace("LABDIR", os.getcwd()))
if sub in settings["sleep"]:
    time.sleep(30)
if sub == "up" and "up" not in settings["codes"]:
    print("check-1  |", Path("out.txt").read_text() if Path("out.txt").exists() else "")
    sys.exit(int(Path("exit.txt").read_text()))
if settings["codes"].get(sub):
    print(sub, "went wrong")
sys.exit(settings["codes"].get(sub, 0))
"""


def notebook(*sources, outputs=None, count=None):
    cells = [{"cell_type": "markdown", "id": "text", "metadata": {}, "source": ["# Title"]}]
    cells += [{"cell_type": "code", "id": f"c{n}", "metadata": {}, "source": source.splitlines(keepends=True),
               "outputs": outputs or [], "execution_count": count} for n, source in enumerate(sources)]
    kernel = {"name": "python3", "display_name": "Python 3", "language": "python"}
    return json.dumps({"cells": cells, "metadata": {"kernelspec": kernel}, "nbformat": 4, "nbformat_minor": 5}, indent=1)


def works(*argv):
    try:
        return subprocess.run(argv, capture_output=True, timeout=60).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


@unittest.skipIf(os.name == "nt", "the fake programs need a shebang line")
class FakeTools(Workspace):
    """A Workspace whose PATH holds fake programs only, so a real tool on this machine is never found."""

    framework = "pytest"

    def setUp(self):
        super().setUp()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.bin = Path(tmp.name).resolve()
        self.program(self.bin / "python3", FAKE_PYTHON)
        patch = unittest.mock.patch.dict(os.environ, PATH=str(self.bin))
        patch.start()
        self.addCleanup(patch.stop)

    def program(self, path, code):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"#!{sys.executable} -IS\n{code}", "utf-8")  # -IS: a faster start
        path.chmod(0o755)

    def lab(self, files, solved, n=1, **over):
        return plan_lab(n, steps=["Read the files."], files=files, hints=["Think about it."],
                        solution={"explanation": "E", "files": solved}, **over)

    def spec(self, *entries, **over):
        setup = {**plan()["setup"], "framework": self.framework, **over.pop("setup", {})}
        return plan(status="approved", setup=setup, labs=list(entries), **over)

    def sheet(self):
        self.run_cli("render", self.spec_path)
        return (self.dir / "b-ch01.lab.md").read_text("utf-8")


class ToolsTests(FakeTools):
    def tools(self):
        out = self.run_cli("tools", "--folder", self.dir)
        return {line.split(":")[0]: line for line in out.splitlines() if not line.startswith(" ")}, out

    def fake_docker(self, **codes):
        self.program(self.bin / "docker", FAKE_DOCKER)
        (self.bin / "docker.json").write_text(json.dumps({"config": {}, "codes": codes, "sleep": []}), "utf-8")

    def test_missing_tools_come_with_the_command_that_installs_them(self):
        lines, out = self.tools()
        for name in ("pytest", "jupyter", "docker"):
            self.assertIn("not ready", lines[name])
        self.assertIn("pip install pytest", out)
        self.assertIn("pip install jupyterlab", out)
        self.assertIn(".venv", out)
        self.assertIn("https://docs.docker.com/", out)

    def test_tools_on_the_path_are_ready(self):
        self.program(self.bin / "python3", FAKE_PYTEST)
        self.program(self.bin / "jupyter", FAKE_JUPYTER)
        self.fake_docker()
        lines, _ = self.tools()
        for name in ("pytest", "jupyter", "docker"):
            self.assertIn(f"{name}: ready", lines[name])

    def test_tools_in_the_virtual_environment_of_the_labs_are_ready(self):
        self.program(self.dir / ".venv/bin/python", FAKE_PYTEST)
        self.program(self.dir / ".venv/bin/jupyter", FAKE_JUPYTER)
        lines, _ = self.tools()
        for name in ("pytest", "jupyter"):
            self.assertIn(f"{name}: ready", lines[name])
            self.assertIn(".venv", lines[name])

    def test_a_tool_that_is_installed_but_does_not_work_is_not_ready(self):
        self.program(self.bin / "jupyter", BROKEN)
        lines, out = self.tools()
        self.assertIn("not ready", lines["jupyter"])
        self.assertIn("broken install", out)

    def test_docker_that_is_not_running_is_told_apart_from_docker_that_is_missing(self):
        self.fake_docker(info=1)
        self.assertIn("isn't running", self.tools()[0]["docker"])
        self.fake_docker(version=1)
        self.assertIn("Compose", self.tools()[0]["docker"])

    def test_the_folder_does_not_have_to_exist(self):
        self.assertIn("pytest: not ready", self.run_cli("tools", "--folder", self.dir / "none"))


class PytestTests(FakeTools):
    def setUp(self):
        super().setUp()
        self.program(self.bin / "python3", FAKE_PYTEST)
        self.build("1", "0")

    def build(self, starter, solution, **over):
        self.save(self.spec(self.lab(["exit.txt"], ["exit.txt"], **over)), {"exit.txt": starter}, {"exit.txt": solution})

    def test_the_script_sets_the_command(self):
        self.assertIn("ok:", self.run_cli("check", self.spec_path))
        self.assertIn("(cd b-ch01/lab-01 && python3 -m pytest -q)", self.sheet())
        self.build("1", "0", check_command="pytest")
        self.assertIn("check_command", self.run_cli("check", self.spec_path, code=1))

    def test_a_starter_whose_tests_fail_is_right(self):
        self.assertIn("ok: 1 lab verified", self.run_cli("verify", self.spec_path))

    def test_a_starter_whose_tests_never_ran_is_reported(self):
        for code in ("2", "3", "4", "5"):
            self.build(code, "0")
            out = self.run_cli("verify", self.spec_path, code=1)
            self.assertIn("never ran", out, code)
            self.assertIn(f"exit {code}", out)

    def test_a_starter_that_passes_and_a_solution_that_fails_are_reported(self):
        self.build("0", "0\n")
        self.assertIn("with the starter", self.run_cli("verify", self.spec_path, code=1))
        self.build("1\n", "1")
        self.assertIn("with the solution", self.run_cli("verify", self.spec_path, code=1))

    def test_each_lab_gets_an_empty_pytest_ini_unless_it_has_one(self):
        self.build("1", "2")
        self.assertIn("pytest.ini: ''", self.run_cli("verify", self.spec_path, code=1))
        self.sheet()
        self.assertEqual((self.base / "lab-01/pytest.ini").read_text("utf-8"), "")
        self.assertFalse((self.base / "starters/lab-01/pytest.ini").exists())
        self.put("lab-01", {"pytest.ini": "[pytest]\n"}, {})
        self.assertIn("[pytest]", self.run_cli("verify", self.spec_path, code=1))

    def test_a_missing_pytest_skips_the_labs_and_gives_the_install_command(self):
        self.program(self.bin / "python3", FAKE_PYTHON)
        out = self.run_cli("verify", self.spec_path, code=3)
        self.assertIn("pip install pytest", out)
        self.assertNotIn("FAILED", out)

    def test_a_plain_lab_that_uses_a_missing_pytest_is_skipped_too(self):
        self.program(self.bin / "python3", FAKE_PYTHON)
        self.framework = "plain"
        self.build("1", "0", check_command="python3 -m pytest -q")
        out = self.run_cli("verify", self.spec_path, code=3)
        self.assertIn("pytest", out)
        self.assertNotIn("FAILED", out)

    def test_pytest_in_the_virtual_environment_is_used(self):
        self.program(self.bin / "python3", FAKE_PYTHON)
        self.program(self.dir / ".venv/bin/python", FAKE_PYTEST)
        self.assertIn("ok: 1 lab verified", self.run_cli("verify", self.spec_path))

    def test_the_sheet_says_how_to_install_and_how_to_turn_the_environment_on(self):
        sheet = self.sheet()
        self.assertIn("pip install pytest", sheet)
        self.assertIn("source .venv/bin/activate", sheet)

    def test_an_unknown_framework_is_an_error(self):
        self.framework = "nose"
        self.assertIn("setup.framework must be one of", self.errors(self.spec(plan_lab(1))))


GAP, DONE = "total = None\nprint('total', total)\n", "total = sum([40, 2])\nprint('total', total)\n"
ASSERT = "assert total == 42, 'Not yet'\n"


class JupyterTests(FakeTools):
    framework = "jupyter"

    def setUp(self):
        super().setUp()
        self.program(self.bin / "jupyter", FAKE_JUPYTER)
        self.good = self.spec(self.lab(["lab.ipynb"], ["lab.ipynb"]))
        self.save(self.good, {"lab.ipynb": notebook(GAP, ASSERT)}, {"lab.ipynb": notebook(DONE, ASSERT)})

    def test_a_good_notebook_lab_is_verified_and_its_files_stay_the_same(self):
        before = self.snapshot()
        self.assertIn("ok: 1 lab verified", self.run_cli("verify", self.spec_path))
        self.assertEqual(self.snapshot(), before)

    def test_a_starter_that_passes_is_reported(self):
        self.put("lab-01", {"lab.ipynb": notebook(DONE, "pass\n")}, {})
        self.assertIn("with the starter", self.run_cli("verify", self.spec_path, code=1))

    def test_saved_outputs_are_refused(self):
        shown = [{"output_type": "stream", "name": "stdout", "text": ["total 42"]}]
        for over in ({"outputs": shown}, {"count": 3}):
            self.put("lab-01", {"lab.ipynb": notebook(GAP, ASSERT, **over)}, {})
            self.assertIn("saved outputs", self.errors(self.good), over)

    def test_a_lab_has_exactly_one_notebook(self):
        self.assertIn("one notebook", self.errors(self.spec(self.lab(["a.py"], ["a.py"]))))
        self.assertIn("one notebook", self.errors(self.spec(self.lab(["a.ipynb", "b.ipynb"], ["a.ipynb"]))))

    def test_a_file_that_is_not_a_notebook_is_an_error(self):
        for bad in ("{oops", "[]", '{"cells": 3}', '{"cells": [3]}'):
            self.put("lab-01", {"lab.ipynb": bad}, {})
            self.assertIn("is not a notebook", self.errors(self.good), bad)

    def test_a_solution_cell_in_a_hint_is_a_spoiler(self):
        self.good["labs"][0]["hints"] = ["Write total = sum([40, 2]) in the first cell."]
        self.assertIn("gives away the solution", self.errors(self.good))

    def test_the_sheet_opens_the_notebook_and_the_solutions_show_code_not_json(self):
        sheet = self.sheet()
        self.assertIn("(cd b-ch01/lab-01 && jupyter lab lab.ipynb)", sheet)
        self.assertIn("(cd b-ch01/lab-01 && jupyter execute lab.ipynb)", sheet)
        self.assertIn("ave the notebook", sheet)
        solutions = (self.dir / "b-ch01.solutions.md").read_text("utf-8")
        self.assertIn("```python\ntotal = sum([40, 2])", solutions)
        self.assertNotIn("cell_type", solutions)

    def test_a_guided_notebook_is_changed_in_its_cells_and_read_from_its_outputs(self):
        entry = plan_lab(1, type="guided-demo", steps=["Read it."], files=["demo.ipynb"], experiments=[
            {"file": "demo.ipynb", "from": 'word = "a"', "to": 'word = "b"', "see": "bbb", "why": "W"}])
        spec = self.spec(entry, mode="guided")
        self.save(spec, {"demo.ipynb": notebook('word = "a"\n', "print(word * 3)\n")}, {})
        self.assertEqual(self.errors(spec), "")
        self.assertIn("ok: 1 lab verified", self.run_cli("verify", self.spec_path))
        entry["experiments"][0]["see"] = "ccc"
        self.save(spec, {"demo.ipynb": notebook('word = "a"\n', "print(word * 3)\n")}, {})
        self.assertIn("bbb", self.run_cli("verify", self.spec_path, code=1))

    def test_the_sheet_of_a_guided_notebook_opens_it_and_runs_no_check(self):
        entry = plan_lab(1, type="guided-demo", steps=["Read it."], files=["demo.ipynb"], experiments=[
            {"file": "demo.ipynb", "from": "n = 1", "to": "n = 2", "see": "two", "why": "W"}])
        self.save(self.spec(entry, mode="guided"), {"demo.ipynb": notebook("n = 1\n")}, {})
        sheet = self.sheet()
        self.assertIn("jupyter lab demo.ipynb", sheet)
        self.assertIn("Run all its cells", sheet)
        self.assertNotIn("jupyter execute", sheet)
        self.assertIn("```python\nn = 1", sheet)

    def test_jupyter_that_is_missing_or_broken_skips_the_labs(self):
        (self.bin / "jupyter").unlink()
        self.assertIn("pip install jupyterlab", self.run_cli("verify", self.spec_path, code=3))
        self.program(self.bin / "jupyter", BROKEN)
        self.assertIn("broken install", self.run_cli("verify", self.spec_path, code=3))


def compose_settings(**service):
    """What `docker compose config --format json` prints for a small lab."""
    return {"name": "PROJECT",
            "services": {"check": {"image": IMAGE, "command": ["sh", "check.sh"], "entrypoint": None,
                                   "networks": {"default": None},
                                   "volumes": [{"type": "bind", "source": "LABDIR", "target": "/lab", "bind": {}}],
                                   **service}},
            "networks": {"default": {"name": "PROJECT_default", "ipam": {}}}}


COMPOSE = f"services:\n  check:\n    image: {IMAGE}\n"


class DockerTests(FakeTools):
    framework = "docker"

    def setUp(self):
        super().setUp()
        self.program(self.bin / "docker", FAKE_DOCKER)
        self.docker()
        self.build()

    def docker(self, printed=None, sleep=(), **codes):
        settings = {"config": printed or compose_settings(), "codes": codes, "sleep": list(sleep)}
        (self.bin / "docker.json").write_text(json.dumps(settings), "utf-8")
        (self.bin / "docker.log").write_text("", "utf-8")

    def build(self, starter=None, images=(IMAGE,), files=("compose.yaml", "exit.txt")):
        self.good = self.spec(self.lab(list(files), ["exit.txt"]), setup={"images": list(images)})
        self.save(self.good, {"compose.yaml": COMPOSE, "exit.txt": "1", **(starter or {})}, {"exit.txt": "0"})

    def calls(self):
        lines = (self.bin / "docker.log").read_text("utf-8").splitlines()
        return [call for call in map(json.loads, lines) if call["project"]]

    def subs(self):
        return [call["sub"] for call in self.calls()]

    def refused(self, config):
        """The output of verify for these settings. Nothing may be downloaded or started."""
        self.docker(config)
        out = self.run_cli("verify", self.spec_path, code=1)
        self.assertEqual(set(self.subs()), {"config"}, out)
        return out

    # ----- the spec and the files

    def test_the_images_must_be_in_the_plan(self):
        for bad in ([], "x", [3], None):
            self.good["setup"]["images"] = bad
            self.assertIn("setup.images", self.errors(self.good), repr(bad))
        self.assertIn(IMAGE, self.run_cli("plan", self.spec_path))

    def test_a_lab_needs_a_compose_file_without_a_name_of_its_own(self):
        self.assertIn("compose.yaml", self.errors(self.spec(self.lab(["a.py"], ["a.py"]), setup={"images": [IMAGE]})))
        self.build({"compose.yaml": "name: mine\n" + COMPOSE})
        self.assertIn("name", self.errors(self.good))

    def test_settings_that_read_other_files_are_refused_before_docker_runs(self):
        for line in ("    env_file: /etc/passwd\n", "    extends: {file: ../x.yaml, service: a}\n",
                     "include: [../x.yaml]\n", "    'env_file' : x\n"):
            self.build({"compose.yaml": COMPOSE + line})
            self.assertIn("compose.yaml", self.errors(self.good), line)
        self.build({"compose.yaml": COMPOSE + "    # no env_file: here\n"})
        self.assertEqual(self.errors(self.good), "")

    def test_an_override_file_is_refused(self):
        for name in ("compose.override.yaml", "docker-compose.override.yml"):
            self.build()
            self.put("lab-01", {name: "services: {}\n"}, {})
            self.assertIn(name, self.errors(self.good))
            (self.base / "starters/lab-01" / name).unlink()

    def test_settings_that_the_solution_brings_are_checked_too(self):
        self.put("lab-01", {}, {"compose.yaml": COMPOSE + "    env_file: /etc/passwd\n"})
        self.assertIn("env_file", self.errors(self.good))

    # ----- a good run

    def test_a_good_lab_is_verified_and_cleaned_up(self):
        self.assertIn("ok: 1 lab verified", self.run_cli("verify", self.spec_path))
        self.assertEqual(self.subs(), ["config", "pull", "up", "down"] * 2)
        calls = self.calls()
        projects = [{call["project"] for call in calls[start:start + 4]} for start in (0, 4)]
        self.assertEqual([len(p) for p in projects], [1, 1])
        self.assertNotEqual(*projects)
        up, down = calls[2]["args"], calls[3]["args"]
        self.assertEqual(up[up.index("--exit-code-from") + 1], "check")
        self.assertIn("-v", down)
        self.assertIn("--rmi", down)

    def test_every_run_uses_new_project_names(self):
        self.run_cli("verify", self.spec_path)
        first = {call["project"] for call in self.calls()}
        self.docker()
        self.run_cli("verify", self.spec_path)
        self.assertFalse(first & {call["project"] for call in self.calls()})

    def test_the_readers_environment_is_not_given_to_docker(self):
        with unittest.mock.patch.dict(os.environ, MY_SECRET_TOKEN="x", COMPOSE_FILE="other.yaml", DOCKER_HOST="unix:///x"):
            self.run_cli("verify", self.spec_path)
        for call in self.calls():
            self.assertNotIn("MY_SECRET_TOKEN", call["env"])
            self.assertNotIn("COMPOSE_FILE", call["env"])
            self.assertIn("DOCKER_HOST", call["env"])

    def test_a_guided_docker_lab_reads_the_output_of_the_containers(self):
        entry = plan_lab(1, type="guided-demo", steps=["Read it."], files=["compose.yaml", "out.txt", "exit.txt"],
                         experiments=[{"file": "out.txt", "from": "one", "to": "two", "see": "two", "why": "W"}])
        self.save(self.spec(entry, mode="guided", setup={"images": [IMAGE]}),
                  {"compose.yaml": COMPOSE, "out.txt": "one", "exit.txt": "0"}, {})
        self.assertIn("ok: 1 lab verified", self.run_cli("verify", self.spec_path))
        self.assertEqual(self.subs().count("down"), 2)

    # ----- refusals

    def test_unsafe_services_are_refused(self):
        for service in ({"privileged": True}, {"network_mode": "host"}, {"pid": "host"}, {"ipc": "host"},
                        {"cap_add": ["SYS_ADMIN"]}, {"devices": ["/dev/sda"]}, {"security_opt": ["seccomp:unconfined"]},
                        {"volumes_from": ["container:x"]}, {"provider": {"type": "x"}}, {"container_name": "db"},
                        {"secrets": [{"source": "a"}]}, {"a_setting_from_the_future": 1}):
            self.assertIn(next(iter(service)), self.refused(compose_settings(**service)))

    def test_settings_that_are_off_are_not_refused(self):
        self.docker(compose_settings(privileged=False, cap_add=None, devices=[]))
        self.run_cli("verify", self.spec_path)

    def test_folders_outside_the_lab_are_refused(self):
        for source in ("/", "/var/run/docker.sock", "LABDIR/../other", "LABDIR-2", str(Path.home())):
            volume = {"type": "bind", "source": source, "target": "/x"}
            self.assertIn("outside the lab", self.refused(compose_settings(volumes=[volume])), source)

    def test_other_kinds_of_volumes_are_refused(self):
        self.assertIn("npipe", self.refused(compose_settings(volumes=[{"type": "npipe", "source": "x", "target": "/x"}])))

    def test_volumes_that_could_be_the_readers_are_refused(self):
        for volume in ({"name": "PROJECT_data", "external": True}, {"name": "my_database"},
                       {"name": "PROJECT_data", "driver_opts": {"type": "none", "o": "bind", "device": "/"}},
                       {"name": "PROJECT_data", "driver": "nfs"}):
            config = compose_settings(volumes=[{"type": "volume", "source": "data", "target": "/data"}])
            config["volumes"] = {"data": volume}
            self.assertIn("volume 'data'", self.refused(config), volume)

    def test_a_volume_and_a_network_of_the_lab_are_allowed(self):
        config = compose_settings(volumes=[{"type": "volume", "source": "data", "target": "/data"},
                                           {"type": "tmpfs", "target": "/tmp"}, {"type": "volume", "target": "/y"}])
        config["volumes"] = {"data": {"name": "PROJECT_data"}}
        self.docker(config)
        self.run_cli("verify", self.spec_path)

    def test_networks_that_are_not_the_labs_are_refused(self):
        for network in ({"name": "PROJECT_default", "external": True}, {"name": "host"},
                        {"name": "PROJECT_default", "driver": "macvlan"}):
            config = compose_settings()
            config["networks"] = {"default": network}
            self.assertIn("network 'default'", self.refused(config), network)

    def test_ports_that_are_open_to_the_network_are_refused(self):
        for port in ({"target": 80, "published": "8080"}, {"target": 80},
                     {"target": 80, "published": "8080", "host_ip": "0.0.0.0"}):
            self.assertIn("127.0.0.1", self.refused(compose_settings(ports=[port])), port)
        self.docker(compose_settings(ports=[{"target": 80, "published": "8080", "host_ip": "127.0.0.1"}]))
        self.run_cli("verify", self.spec_path)

    def test_images_that_the_plan_does_not_name_are_refused(self):
        self.assertIn("evil/image", self.refused(compose_settings(image="evil/image")))

    def test_two_ways_to_write_one_image_are_the_same(self):
        self.build(images=["postgres"])
        self.docker(compose_settings(image="docker.io/library/postgres:latest"))
        self.run_cli("verify", self.spec_path)

    def test_other_top_level_settings_and_a_missing_check_are_refused(self):
        self.assertIn("secrets", self.refused({**compose_settings(), "secrets": {"a": {"file": "/etc/passwd"}}}))
        config = compose_settings()
        config["services"]["web"] = config["services"].pop("check")
        self.assertIn("named 'check'", self.refused(config))

    def test_settings_that_docker_cannot_read_are_reported(self):
        self.docker("not settings")
        out = self.run_cli("verify", self.spec_path, code=1)
        self.assertIn("compose.yaml", out)
        self.docker(config=1)
        self.assertIn("config went wrong", self.run_cli("verify", self.spec_path, code=1))
        self.assertNotIn("up", self.subs())

    # ----- images that the lab builds

    def built(self, text, **build):
        """Settings for a service that is built, with this Dockerfile in the starter."""
        self.build({"Dockerfile": text}, files=("compose.yaml", "exit.txt", "Dockerfile"))
        config = compose_settings(build={"context": "LABDIR", "dockerfile": "Dockerfile", **build})
        del config["services"]["check"]["image"]
        return config

    def test_a_built_image_is_built_before_the_check_starts(self):
        self.docker(self.built(f"# comment\nFROM --platform=linux/amd64 {IMAGE} AS base\nFROM base\nRUN echo \\\n  hi\n"
                               "FROM scratch\nCOPY --from=base /a /a\nCOPY --from=0 /b /b\n"))
        self.run_cli("verify", self.spec_path)
        self.assertEqual(self.subs()[:4], ["config", "build", "up", "down"])

    def test_other_images_in_a_dockerfile_are_refused(self):
        for text in ("FROM evil/image\n", f"FROM {IMAGE}\nCOPY --from=evil/image /a /a\n",
                     f"FROM {IMAGE}\nRUN --mount=type=bind,from=evil/image true\n", f"from {IMAGE}\nFROM \\\n evil/image\n",
                     f"# syntax=evil/image\nFROM {IMAGE}\n"):
            self.assertIn("evil/image", self.refused(self.built(text)), text)

    def test_another_escape_character_is_refused(self):
        self.assertIn("escape", self.refused(self.built(f"# escape=`\nFROM {IMAGE}\n")))

    def test_an_image_name_with_a_variable_is_refused(self):
        self.assertIn("variable", self.refused(self.built("ARG BASE=evil\nFROM $BASE\n")))

    def test_builds_outside_the_lab_are_refused(self):
        for over in ({"context": "/"}, {"context": "https://example.com/x.git"}, {"dockerfile": "../../Dockerfile"}):
            self.assertIn("outside the lab", self.refused(self.built(f"FROM {IMAGE}\n", **over)), over)
        for over in ({"dockerfile_inline": "FROM x"}, {"network": "host"}, {"ssh": ["default"]}):
            self.assertIn(next(iter(over)), self.refused(self.built(f"FROM {IMAGE}\n", **over)), over)

    def test_settings_that_are_not_json_are_refused(self):
        self.program(self.bin / "docker", FAKE_DOCKER.replace("print(json.dumps(settings", "print('{oops') if 1 else print(json.dumps(settings"))
        self.assertIn("printed no services", self.run_cli("verify", self.spec_path, code=1))
        self.assertNotIn("up", self.subs())

    def test_a_missing_dockerfile_and_a_build_with_an_image_name_are_refused(self):
        self.assertIn("nope", self.refused(self.built(f"FROM {IMAGE}\n", dockerfile="nope")))
        config = self.built(f"FROM {IMAGE}\n")
        config["services"]["check"]["image"] = IMAGE
        self.assertIn("image and build", self.refused(config))

    # ----- cleaning up

    def test_a_timeout_is_reported_and_cleaned_up(self):
        self.docker(sleep=["up"])
        out = self.run_cli("verify", self.spec_path, "--timeout", "1", code=1)
        self.assertIn("timed out", out)
        self.assertEqual(self.subs().count("down"), 2)

    def test_a_download_has_its_own_time_limit(self):
        self.docker(sleep=["pull"])
        with unittest.mock.patch.object(labs, "DOWNLOAD_TIMEOUT", 1):
            out = self.run_cli("verify", self.spec_path, code=1)
        self.assertIn("download", out)
        self.assertNotIn("up", self.subs())
        self.assertGreater(labs.DOWNLOAD_TIMEOUT, 60)

    def test_a_download_that_fails_is_reported_and_cleaned_up(self):
        self.docker(pull=1)
        self.assertIn("pull went wrong", self.run_cli("verify", self.spec_path, code=1))
        self.assertEqual(self.subs(), ["config", "pull", "down"])  # one try, not one more for the starter

    def test_a_cleanup_that_fails_is_reported_with_the_command_to_run(self):
        self.docker(down=1)
        out = self.run_cli("verify", self.spec_path, code=1)
        self.assertIn(f"docker compose -p {self.calls()[0]['project']} down -v", out)

    def test_stopping_verify_still_cleans_up(self):
        for stop, code in ((signal.SIGINT, 130), (signal.SIGTERM, 143)):
            self.docker(sleep=["up"])
            verify = subprocess.Popen([sys.executable, str(SCRIPT), "verify", str(self.spec_path)],
                                      stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            deadline = time.monotonic() + 20
            while "up" not in self.subs() and time.monotonic() < deadline:
                time.sleep(0.05)
            verify.send_signal(stop)
            out, _ = verify.communicate(timeout=20)
            self.assertEqual(verify.returncode, code, out)
            self.assertEqual(self.subs(), ["config", "pull", "up", "down"])
            self.assertNotIn("Traceback", out)

    # ----- the reader's copy, and Docker that isn't there

    def test_the_readers_copy_has_its_own_project_name(self):
        sheet = self.sheet()
        mine = (self.base / "lab-01/compose.yaml").read_text("utf-8")
        self.assertRegex(mine, r"(?m)^name: b-ch01-lab-01$")
        self.assertTrue(mine.endswith(COMPOSE))
        self.assertEqual((self.base / "starters/lab-01/compose.yaml").read_text("utf-8"), COMPOSE)
        self.assertNotIn("kept", self.run_cli("render", self.spec_path))
        self.assertIn("docker compose up --build --exit-code-from check", sheet)
        self.assertIn("(cd b-ch01/lab-01 && docker compose down -v)", sheet)
        self.assertIn(IMAGE, sheet)

    def test_a_book_name_that_docker_does_not_allow_is_changed(self):
        path = self.dir / "Émile & Co.labs.json"
        shutil.copy(self.spec_path, path)
        shutil.copytree(self.base, self.dir / "Émile & Co")
        self.run_cli("render", path)
        mine = (self.dir / "Émile & Co/lab-01/compose.yaml").read_text("utf-8")
        self.assertRegex(mine, r"(?m)^name: [a-z0-9][a-z0-9_-]*-lab-01$")

    def test_docker_that_is_missing_or_not_running_skips_the_labs(self):
        self.docker(info=1)
        self.assertIn("isn't running", self.run_cli("verify", self.spec_path, code=3))
        self.assertEqual(self.calls(), [])
        (self.bin / "docker").unlink()
        self.assertIn("https://docs.docker.com/", self.run_cli("verify", self.spec_path, code=3))


# ---------- the real tools

ADD_TESTS = "from calc import add\n\n\ndef test_add():\n    assert add(2, 3) == 5\n"


@unittest.skipUnless(works("python3", "-m", "pytest", "--version"), "needs pytest")
class RealPytestTests(Workspace):
    def build(self, starter):
        lab = plan_lab(1, steps=["S"], files=["calc.py", "test_calc.py"], hints=["H"],
                       solution={"explanation": "E", "files": ["calc.py"]})
        self.save(plan(status="approved", setup={**plan()["setup"], "framework": "pytest"}, labs=[lab]),
                  {"calc.py": starter, "test_calc.py": ADD_TESTS}, {"calc.py": "def add(a, b):\n    return a + b\n"})

    def test_a_good_lab_is_verified_inside_a_project_with_other_settings(self):
        self.build("def add(a, b):\n    return a - b\n")
        with unittest.mock.patch.dict(os.environ, TMPDIR=str(self.dir)), \
                unittest.mock.patch.object(tempfile, "tempdir", None):
            (self.dir / "pytest.ini").write_text("[pytest]\naddopts = --no-such-option\n", "utf-8")
            self.assertIn("ok: 1 lab verified", self.run_cli("verify", self.spec_path))

    def test_a_starter_that_cannot_be_imported_is_reported(self):
        self.build("def ad(a, b):\n    return a - b\n")
        self.assertIn("never ran", self.run_cli("verify", self.spec_path, code=1))


@unittest.skipUnless(shutil.which("jupyter") and works("jupyter", "execute", "--version"), "needs JupyterLab")
class RealJupyterTests(Workspace):
    def spec(self, *entries, **over):
        return plan(status="approved", setup={**plan()["setup"], "framework": "jupyter"}, labs=list(entries), **over)

    def test_an_exercise_notebook_is_verified(self):
        lab = plan_lab(1, steps=["S"], files=["lab.ipynb"], hints=["H"],
                       solution={"explanation": "E", "files": ["lab.ipynb"]})
        self.save(self.spec(lab), {"lab.ipynb": notebook(GAP, ASSERT)}, {"lab.ipynb": notebook(DONE, ASSERT)})
        self.assertIn("ok: 1 lab verified", self.run_cli("verify", self.spec_path))

    def test_a_guided_notebook_is_verified(self):
        lab = plan_lab(1, type="guided-demo", steps=["S"], files=["demo.ipynb"], experiments=[
            {"file": "demo.ipynb", "from": "n = 2", "to": "n = 3", "see": "result 30", "why": "W"}])
        self.save(self.spec(lab, mode="guided"), {"demo.ipynb": notebook("n = 2\n", "print('result', n * 10)\n")}, {})
        self.assertIn("ok: 1 lab verified", self.run_cli("verify", self.spec_path))


@unittest.skipUnless(shutil.which("docker") and works("docker", "info"), "needs Docker, running")
class RealDockerTests(Workspace):
    COMPOSE = f"""services:
  check:
    image: {IMAGE}
    command: ["sh", "/lab/check.sh"]
    volumes:
      - ./:/lab
      - data:/data
volumes:
  data:
"""

    def build(self, compose, starter="exit 1\n", solution="echo done\n", files=(), **extra):
        lab = plan_lab(1, steps=["S"], files=["compose.yaml", "check.sh", *extra], hints=["H"],
                       solution={"explanation": "E", "files": ["check.sh"]})
        setup = {**plan()["setup"], "framework": "docker", "images": [IMAGE]}
        self.save(plan(status="approved", setup=setup, labs=[lab]),
                  {"compose.yaml": compose, "check.sh": starter, **extra}, {"check.sh": solution})

    def leftovers(self):
        lists = (["ps", "-a", "--format", "{{.Names}}"], ["volume", "ls", "-q"], ["network", "ls", "--format", "{{.Name}}"],
                 ["images", "--format", "{{.Repository}}"])
        return {name for args in lists for name in
                subprocess.run(["docker", *args], capture_output=True, text=True, check=True).stdout.split()
                if name.startswith("labs-verify-")}

    def test_a_good_lab_is_verified_and_leaves_nothing_behind(self):
        self.build(self.COMPOSE)
        self.assertIn("ok: 1 lab verified", self.run_cli("verify", self.spec_path))
        self.assertEqual(self.leftovers(), set())

    def test_a_built_image_is_removed_again(self):
        compose = "services:\n  check:\n    build: .\n"
        self.build(compose, Dockerfile=f'FROM {IMAGE}\nCOPY check.sh /check.sh\nCMD ["sh", "/check.sh"]\n')
        self.assertIn("ok: 1 lab verified", self.run_cli("verify", self.spec_path))
        self.assertEqual(self.leftovers(), set())

    def test_a_timeout_leaves_nothing_behind(self):
        self.build(self.COMPOSE, solution="sleep 300\n")
        self.assertIn("timed out", self.run_cli("verify", self.spec_path, "--timeout", "10", code=1))
        self.assertEqual(self.leftovers(), set())

    def test_the_settings_that_docker_prints_are_understood(self):
        for line, why in (("    privileged: true\n", "privileged"), ("    network_mode: host\n", "network_mode"),
                          ("    ports: ['8080:80']\n", "127.0.0.1"), ("    pid: host\n", "pid")):
            self.build(self.COMPOSE.replace("    volumes:\n", line + "    volumes:\n"))
            self.assertIn(why, self.run_cli("verify", self.spec_path, code=1))
        self.build(self.COMPOSE.replace("./:/lab", "/:/lab"))
        self.assertIn("outside the lab", self.run_cli("verify", self.spec_path, code=1))
        for old, new in (("  data:\n", "  data: {external: true}\n"), ("  data:\n", "  data: {name: mine}\n")):
            self.build(self.COMPOSE.replace("volumes:\n" + old, "volumes:\n" + new))
            self.assertIn("volume 'data'", self.run_cli("verify", self.spec_path, code=1))


if __name__ == "__main__":
    unittest.main()
