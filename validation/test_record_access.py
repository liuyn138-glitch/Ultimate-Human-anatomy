"""The closed gate for animal recordings: nothing may be touched before the refusal.

Only sentinels, fabricated bytes and empty temporary folders are used. The
unguarded adapters below are fakes written for these tests; they show that the
tripwires would catch a route that is not closed.
"""

import ast
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import record_access

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


class Touched(AssertionError):
    """Something looked at an argument, the disk or the network."""


def _touch(name):
    def trip(*_, **__):
        raise Touched(name)
    return trip


class Sentinel:
    """An argument that cannot be read, converted, compared, joined or formatted unnoticed."""

    for _name in ("__getattribute__", "__getattr__", "__fspath__", "__str__", "__repr__", "__format__", "__bytes__", "__bool__", "__len__", "__iter__", "__getitem__", "__contains__",
                  "__eq__", "__ne__", "__hash__", "__lt__", "__truediv__", "__rtruediv__", "__add__", "__radd__", "__int__", "__float__", "__index__", "__call__", "__enter__"):
        locals()[_name] = _touch(_name)
    del _name


WATCHED = ("builtins.open", "io.open", "os.open", "os.stat", "os.lstat", "os.access", "os.mkdir", "os.makedirs", "os.listdir", "os.scandir", "os.replace", "os.remove", "os.unlink",
           "os.path.exists", "os.path.isfile", "os.path.isdir", "pathlib.Path.exists", "pathlib.Path.is_file", "pathlib.Path.mkdir", "pathlib.Path.read_bytes", "pathlib.Path.read_text",
           "pathlib.Path.write_bytes", "pathlib.Path.iterdir", "urllib.request.urlopen", "socket.socket.connect", "socket.getaddrinfo", "hashlib.md5", "hashlib.sha256")


@contextlib.contextmanager
def tripwires():
    with contextlib.ExitStack() as stack:
        for name in WATCHED:
            stack.enter_context(mock.patch(name, _touch(name)))
        yield


def probe(call, *arguments):
    """What happened when the function was called: closed, touched or returned."""
    with tripwires():
        try:
            call(*arguments)
        except record_access.RecordAccessClosed as closed:
            return "closed", closed
        except Touched as touched:
            return "touched", touched
    return "returned", None


# Fakes that behave like routes without a gate. They only ever meet sentinels or an empty temporary folder.
def fake_lookup(entry, folder):
    return os.path.isfile("sentinel-record")


def fake_join(entry, folder):
    return folder / "sentinel-record"


def fake_folder(entry, folder):
    os.makedirs("sentinel-folder")


def fake_read(entry, folder):
    with open("sentinel-record", "rb") as f:
        return f.read()


def fake_hash(entry, folder):
    import hashlib
    return hashlib.md5(b"cached bytes").hexdigest()


def fake_request(entry, folder):
    import urllib.request
    return urllib.request.urlopen("https://sentinel.invalid/")


def fake_entry(entry, folder):
    return entry["md5"]


class DirectCalls(unittest.TestCase):
    def setUp(self):
        try:
            import renal_pulse
        except ImportError as missing:
            self.skipTest(f"{missing.name} not installed")
        self.module = renal_pulse

    def test_every_record_operation_refuses_before_touching_anything(self):
        for name in ("fetch", "load", "pilot"):
            for arguments in ((), (Sentinel(),), (Sentinel(), Sentinel())):
                with self.subTest(operation=name, arguments=len(arguments)):
                    outcome, closed = probe(getattr(self.module, name), *arguments)
                    self.assertEqual(outcome, "closed")
                    self.assertEqual(str(closed), record_access.REASON)
                    self.assertEqual(closed.as_dict()["operation"], f"renal_pulse.{name}")

    def test_main_called_directly_refuses_with_json(self):
        for arguments in ((), (Sentinel(),), (["--data", Sentinel(), "--out", Sentinel()],)):
            err = io.StringIO()
            with contextlib.redirect_stderr(err), tripwires():
                status = self.module.main(*arguments)
            self.assertEqual(status, record_access.EXIT_CLOSED)
            self.assertEqual(json.loads(err.getvalue())["status"], "BLOCKED_ACCESS")

    def test_refusal_is_not_mistaken_for_a_missing_file(self):
        self.assertFalse(issubclass(record_access.RecordAccessClosed, (OSError, ValueError)))

    def test_unguarded_routes_would_be_caught(self):
        for fake in (fake_lookup, fake_join, fake_folder, fake_read, fake_hash, fake_request, fake_entry):
            with self.subTest(fake=fake.__name__):
                self.assertEqual(probe(fake, Sentinel(), Sentinel())[0], "touched")


# Runs a program as __main__ and reports every look at the disk or the network except loading Python source.
WATCHER = '''
import os, runpy, sys
seen = []
def note(what, target=""):
    seen.append(f"{what} {target}")
    raise SystemExit(97)
def audit(event, args):
    if event == "open" and not str(args[0]).endswith((".py", ".pyc")) or event.startswith(("socket.", "urllib.", "os.mkdir", "os.listdir", "os.scandir", "os.remove", "os.rename", "shutil.", "subprocess.")):
        if event == "os.listdir" and "sentinel" not in str(args[0]):
            return  # import system
        note(event, args[0] if args else "")
real = os.stat
def stat(path, *a, **k):
    if "sentinel" in os.fsdecode(path):
        note("os.stat", path)
    return real(path, *a, **k)
program = sys.argv[1]
sys.argv = sys.argv[1:]
sys.path.insert(0, os.path.dirname(program))
os.stat = os.lstat = stat
sys.addaudithook(audit)
status = 0
try:
    runpy.run_path(program, run_name="__main__")
except SystemExit as stop:
    status = stop.code or 0
sys.stdout.write(repr({"status": status, "seen": seen, "loaded": sorted(m for m in ("argparse", "numpy", "scipy", "urllib.request", "hashlib") if m in sys.modules)}))
'''


class CommandLine(unittest.TestCase):
    def run_program(self, program: Path, *arguments: str) -> tuple[dict, str]:
        done = subprocess.run([sys.executable, "-B", "-c", WATCHER, str(program), *arguments], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return ast.literal_eval(done.stdout), done.stderr

    def test_command_refuses_before_parsing_or_importing(self):
        with tempfile.TemporaryDirectory() as folder:
            for arguments in ((), ("--data", "sentinel-data", "--out", "sentinel-out"), ("--data", f"{folder}/sentinel", "--out", f"{folder}/sentinel-out"), ("--force",), ("--unknown", "sentinel")):
                with self.subTest(arguments=arguments):
                    result, err = self.run_program(HERE / "renal_pulse.py", *arguments)
                    self.assertEqual(result, {"status": record_access.EXIT_CLOSED, "seen": [], "loaded": []})
                    refusal = json.loads(err)
                    self.assertEqual((refusal["status"], refusal["policy"], refusal["reason"]), ("BLOCKED_ACCESS", "1.1.0", record_access.REASON))
            self.assertEqual(os.listdir(folder), [])

    def test_unguarded_commands_would_be_caught(self):
        fakes = {"stat": "import os; os.path.isfile('sentinel-record')", "mkdir": "import os; os.mkdir(sys.argv[2])", "open": "open('sentinel-record','rb')",
                 "request": "import socket; socket.getaddrinfo('sentinel.invalid', 443)", "list": "import os; os.listdir(sys.argv[2])"}
        with tempfile.TemporaryDirectory() as folder:
            for name, body in fakes.items():
                with self.subTest(fake=name):
                    program = Path(folder, f"{name}.py")
                    program.write_text("import sys\n" + body + "\n", encoding="utf-8")
                    result, _ = self.run_program(program, "--data", f"{folder}/sentinel-out")
                    self.assertEqual((result["status"], len(result["seen"])), (97, 1))
            self.assertFalse(Path(folder, "sentinel-out").exists())

    def test_exit_status_of_the_real_process(self):
        done = subprocess.run([sys.executable, "-B", str(HERE / "renal_pulse.py")], capture_output=True, text=True, timeout=60)
        self.assertEqual((done.returncode, done.stdout), (record_access.EXIT_CLOSED, ""))


class Policy(unittest.TestCase):
    def test_agrees_with_the_policy_of_the_main_branch(self):
        """Read as data; no production module is imported."""
        policy = json.loads((ROOT / "examples/r5a/access.json").read_text(encoding="utf-8"))
        self.assertEqual(policy["version"], record_access.POLICY)
        for name in ("development_read", "development_fetch", "confirmation_read", "confirmation_fetch"):
            self.assertIs(policy[name], False)
        tree = ast.parse((ROOT / "hh/r5a/__init__.py").read_text(encoding="utf-8"))
        reasons = [n.value.value for n in ast.walk(tree) if isinstance(n, ast.Assign) and [getattr(t, "id", "") for t in n.targets] == ["PAUSED"]]
        self.assertEqual(reasons, [record_access.REASON])

    def test_gate_has_no_switch(self):
        source = (HERE / "record_access.py").read_text(encoding="utf-8")
        names = {n.id for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Name)} | {a.name for n in ast.walk(ast.parse(source)) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
        self.assertFalse(names & {"os", "open", "environ", "Path", "argparse", "getenv"})

    def test_no_other_file_reaches_the_record(self):
        """Only the gate, its tests and the closed module may speak of it, and none of them can fetch."""
        for path in sorted(HERE.glob("*.py")):
            source = path.read_text(encoding="utf-8")
            if path.name.startswith("test_"):
                continue
            with self.subTest(file=path.name):
                self.assertNotIn("rabbit_renal", source)
                self.assertNotIn("ndownloader", source)
        tree = ast.parse((HERE / "renal_pulse.py").read_text(encoding="utf-8"))
        imported = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names} | {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        self.assertFalse(imported & {"urllib", "pathlib", "os", "io", "socket", "http", "requests", "argparse", "json"})
        self.assertFalse({n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)} & {"open", "eval", "exec", "__import__"})


if __name__ == "__main__":
    unittest.main()
