"""Exercise live Git comparisons without link registrations or baseline writes."""
import base64
import hashlib
import json
import io
import html
import os
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path, PureWindowsPath
import subprocess
import sys
import tempfile
import threading
import unittest
from html.parser import HTMLParser
import urllib.error
import urllib.parse
import urllib.request
from unittest.mock import Mock, patch
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "runtime"))
from local_web import ORIGIN, config, HOST, artifacts, cli, http_server, service, storage
from local_web.apps import comparisons, diff
from local_web_test_support import isolate_local_web


def file_uri_path(uri: str) -> Path:
    parts = urllib.parse.urlsplit(uri)
    if parts.scheme != "file":
        raise ValueError("expected a local file URI")
    return Path(urllib.request.url2pathname(parts.path))


class DiffFixture:
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="live diff 中文 ")
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.environment = patch.dict(os.environ, {
            "HOME": str(self.base), "USERPROFILE": str(self.base), "LOCALAPPDATA": str(self.base / "local"),
            "XDG_CONFIG_HOME": str(self.base / "config"),
            "XDG_CACHE_HOME": str(self.base / "cache"), "XDG_STATE_HOME": str(self.base / "state"),
            "DISPLAY": ":smartkit-test",
        })
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.repo = self.base / "repo & 中文"
        self.repo.mkdir()
        self.run_git("init")
        self.name = "a_中文 & #.py"
        self.file = self.repo / self.name
        self.file.write_bytes(b"baseline\n")
        self.run_git("add", "--", self.name)
        self.oid = self.run_git("rev-parse", ":" + self.name).decode().strip()
        self.target = diff.Target(self.repo, self.name, "blob:" + self.oid)
        self.file.write_bytes(b"first edit\n")
        self.launcher = self.base / "Code.exe"
        self.cli_entry = self.base / "resources/app/out/cli.js"
        self.cli_entry.parent.mkdir(parents=True)
        self.cli_entry.touch()

    def run_git(self, *arguments):
        result = subprocess.run(["git", "-C", str(self.repo)] + list(arguments), capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def entry(self, **extra):
        return dict({"id": "M1", "path": self.name}, **extra)

    def batch(self, *entries, **extra):
        return dict({"repo": str(self.repo), "base": "blob:" + self.oid,
                     "files": list(entries) if entries else [self.entry()]}, **extra)

    @contextmanager
    def editor_dispatch(self, status=0):
        # Keep real Git subprocesses separate from the mocked editor launch.
        process = Mock()
        process.wait.return_value = status
        editor = SimpleNamespace(Popen=Mock(return_value=process), DEVNULL=subprocess.DEVNULL,
                                 TimeoutExpired=subprocess.TimeoutExpired)
        with patch.object(diff, "find_vscode", return_value=self.launcher), patch.object(diff, "subprocess", editor):
            yield editor.Popen

class TargetValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.repo = Path(self.temporary.name)
        self.name = "a_中文 & #.py"
        self.file = self.repo / self.name
        self.oid = 'a' * 40
        self.target = diff.Target(self.repo, self.name, 'blob:' + self.oid)
        self.head = 'b' * 40
        self.github = 'https://github.com/o/r/pull/1/files'
        self.context = diff.Target(self.repo, self.name, 'commit:' + 'c' * 40, self.github, self.head)

    def test_native_commit_metadata_is_fixed_and_confined(self):
        fields = dict(repo=str(self.repo), path=self.name, base=self.target.base,
                      base_commit="a" * 40, base_path="old.py")
        target = diff.target_from_fields(fields)
        self.assertEqual(diff.target_from_query(target.query()), target)
        for change in ({"base_commit": "HEAD"}, {"base_commit": "abc"}, {"base_path": "../old.py"},
                       {"base": "absent"}, {"base": "index"}, {"base": "commit:" + "b" * 40}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                diff.target_from_fields(dict(fields, **change))

    def test_html_escapes_content_and_preserves_newline_information(self):
        comparison = diff.Comparison(self.target, b"<script>x</script>\r\n", b"<script>x</script>\n", self.file)
        output = diff.render_diff(comparison).decode("utf-8")
        self.assertIn("&lt;script&gt;", output)
        self.assertNotIn("<script>x", output)
        self.assertIn("CRLF 1", output)
        with self.assertRaises(UnicodeDecodeError):
            diff.render_diff(diff.Comparison(self.target, b"\xff", b"x", self.file))

    def test_diff_marks_complete_tokens(self):
        comparison = diff.Comparison(self.target, b"  await writer.free();", b"  await ownedWriter?.free();", self.file)
        output = diff.render_diff(comparison).decode()
        self.assertIn("<mark>writer</mark>", output)
        self.assertIn("<mark>ownedWriter</mark><mark>?</mark>", output)
        unrelated = diff.Comparison(self.target, b"           return false", b"           print(value)", self.file)
        self.assertNotIn("<mark>", diff.render_diff(unrelated).decode())

    def test_diff_folds_only_context_beyond_five_lines_and_keeps_both_line_numbers(self):
        context = "".join(f"line {i}\n" for i in range(12)).encode()
        comparison = diff.Comparison(self.target, b"old\n" + context + b"end",
                                     b"new\nextra\n" + context + b"done", self.file)
        output = diff.render_diff(comparison).decode()
        folded = output.split('<details class="fold">')[1].split("</details>")[0]
        self.assertEqual(folded.count('class="pair context"'), 2)
        self.assertIn('aria-label="修改前第 7 行"', folded)
        self.assertIn('aria-label="修改后第 9 行"', folded)
        self.assertIn('class="plus">+3', output)
        self.assertIn('class="minus">−2', output)

    def test_pr_context_requires_fixed_head_github_and_safe_before_path(self):
        fields = dict(repo=str(self.repo), path=self.name, base=self.context.base, head=self.head, github=self.github)
        for change in ({"head": "HEAD"}, {"head": "abc"}, {"github": ""},
                       {"base": "index"}, {"base_path": "../old.py"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                diff.target_from_fields(dict(fields, **change))
        with patch.object(service, "ensure_service"), self.assertRaises(ValueError):
            diff.links({"repo": str(self.repo), "base": self.context.base,
                        "files": [{"id": "M1", "path": self.name}],
                        "pr": {"repository": "o/r", "number": 1}})


class DiffTests(DiffFixture, unittest.TestCase):
    @unittest.skipUnless(os.name == "nt", "requires native Windows consoles")
    def test_git_comparison_runs_without_a_console(self):
        source = '''
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
from local_web.apps import comparisons
run = subprocess.run
def probe_console(command, **options):
    return run([sys.executable, "-c", "import ctypes; print(bool(ctypes.windll.kernel32.GetConsoleWindow()))"],
               **options)
with patch.object(comparisons.subprocess, "run", side_effect=probe_console):
    print(comparisons.git(Path(sys.argv[2]), "rev-parse", "--show-toplevel").decode().strip())
'''
        result = subprocess.run([sys.executable, "-B", "-c", source, str(ROOT / "runtime"), str(self.repo)],
                                capture_output=True, timeout=10, creationflags=subprocess.DETACHED_PROCESS)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), b"False")

    @unittest.skipUnless(sys.platform.startswith("linux"), "requires Linux directory descriptors")
    def test_owner_git_never_switches_to_a_replacement_checkout_path(self):
        checkout = os.open(self.repo, os.O_RDONLY | os.O_DIRECTORY)
        try:
            self.repo.rename(self.base / "original")
            self.repo.mkdir()
            self.run_git("init")
            self.file.write_bytes(b"replacement index\n")
            self.run_git("add", "--", self.name)
            self.assertNotEqual(self.run_git("rev-parse", ":" + self.name).decode().strip(), self.oid)
            anchored = comparisons.git(self.repo, "rev-parse", ":" + self.name, checkout_fd=checkout)
            self.assertEqual(anchored.decode().strip(), self.oid)
            with self.assertRaisesRegex(ValueError, "exact worktree root"):
                comparisons.worktree_root(self.repo, checkout_fd=checkout)
        finally:
            os.close(checkout)

    def test_index_context_is_resolved_once_without_mutable_url_state(self):
        with patch.object(service, "ensure_service"):
            result = diff.links(self.batch(base="index"))[0]
        target = diff.target_from_query(result["url"].split("?", 1)[1])
        self.assertEqual(target.base, "blob:" + self.oid)
        self.file.write_bytes(b"later index\n")
        self.run_git("add", "--", self.name)
        self.assertEqual(diff.read_comparison(target).before, b"baseline\n")
        with self.assertRaises(ValueError):
            diff.target_from_query(self.target.query().replace("blob%3A" + self.oid, "index"))

    def test_live_after_and_fixed_index_blob_without_link_storage(self):
        index_before = self.run_git("ls-files", "--stage")
        with patch.object(service, "ensure_service") as ensure:
            links = diff.links(self.batch())
        ensure.assert_called_once_with(port=config.load().port)
        self.assertNotIn("sig=", links[0]["url"])
        self.assertNotIn("expires", links[0]["url"])
        self.assertIn("&#95;", links[0]["markdown"])
        parsed = diff.target_from_query(links[0]["url"].split("?", 1)[1])
        self.assertEqual(parsed, self.target)
        self.assertEqual(diff.read_comparison(parsed).before, b"baseline\n")
        self.file.write_bytes(b"later edit\n")
        self.run_git("add", "--", self.name)
        current = diff.read_comparison(parsed)
        self.assertEqual(current.before, b"baseline\n")
        self.assertEqual(current.after, b"later edit\n")
        after_index = self.run_git("ls-files", "--stage")
        diff.read_comparison(parsed)
        self.assertEqual(self.run_git("ls-files", "--stage"), after_index)
        self.assertNotEqual(index_before, after_index)
        self.assertFalse(artifacts.cache_root().exists())
        self.assertFalse(storage.state_dir().exists())

    def test_add_delete_empty_and_rename_are_distinct(self):
        self.file.unlink()
        self.assertIsNone(diff.read_comparison(self.target).after)
        self.file.write_bytes(b"")
        self.assertEqual(diff.read_comparison(self.target).after, b"")
        addition = diff.Target(self.repo, self.name, "absent")
        self.assertIsNone(diff.read_comparison(addition).before)
        moved = self.file.with_name("renamed.py")
        self.file.rename(moved)
        self.assertIsNone(diff.read_comparison(self.target).after)
        self.assertEqual(moved.read_bytes(), b"")

    def test_missing_repository_or_object_is_not_an_empty_baseline(self):
        with self.assertRaises(OSError):
            diff.read_comparison(diff.Target(self.repo, self.name, "blob:" + "f" * len(self.oid)))
        missing = diff.Target(self.base / "missing", self.name, self.target.base)
        with self.assertRaises(FileNotFoundError):
            diff.read_comparison(missing)
        remote = diff.Target(missing.repo, missing.path, missing.base, "https://github.com/o/r/pull/1/files")
        with patch.object(diff, "find_vscode") as find:
            value = diff.open_editor(remote)
        find.assert_not_called()
        self.assertEqual(value["url"], remote.url())
        self.assertNotIn(remote.github.encode(), diff.render_page(remote).content)

    def test_validation_rejects_ambiguous_parameters_and_unsafe_paths(self):
        for fields in ({"repo": str(self.repo), "path": path, "base": self.target.base}
                       for path in ("../outside", "/absolute", "a//b", "a\\b", ".git/config", "x:y")):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                diff.target_from_fields(fields)
        for base in ("HEAD", ":path", "blob:abc", "blob:" + self.oid + ":x"):
            with self.subTest(base=base), self.assertRaises(ValueError):
                diff.target_from_fields({"repo": str(self.repo), "path": self.name, "base": base})
        for query in (self.target.query() + "&path=x", self.target.query() + "&executable=cmd.exe",
                      self.target.query() + "&sig=unwanted", "repo=x&path=x&base="):
            with self.subTest(query=query), self.assertRaises(ValueError):
                diff.target_from_query(query)
        with self.assertRaises(ValueError):
            diff.target_from_fields(dict(repo=str(self.repo), path=self.name, base=self.target.base, github="https://evil.example/"))
        with patch.object(service, "ensure_service") as ensure:
            with self.assertRaises(ValueError):
                diff.links(self.batch(self.entry(), self.entry()))
        ensure.assert_not_called()

    @unittest.skipIf(os.name == "nt", "POSIX symlinks; cache junctions are checked separately")
    def test_symlink_target_cannot_read_outside_the_worktree(self):
        outside = self.base / "private.py"
        outside.write_bytes(b"secret")
        self.file.unlink()
        self.file.symlink_to(outside)
        with self.assertRaisesRegex(ValueError, "redirect"):
            diff.read_comparison(self.target)

    def test_editor_dispatch_uses_real_worktree_and_preserves_temporary_base(self):
        comparison = diff.read_comparison(self.target)
        process = Mock()
        process.wait.return_value = 0
        with patch.object(diff, "read_comparison", return_value=comparison), patch.object(diff, "find_vscode", return_value=self.launcher), patch.object(diff.subprocess, "Popen", return_value=process) as launch, patch.dict(os.environ, ELECTRON_RUN_AS_NODE="1"):
            value = diff.open_editor(self.target)
        self.assertEqual(value["viewer"], "vscode")
        self.assertNotIn("url", value)
        command = launch.call_args[0][0]
        self.assertEqual(command[-7:-4], ["--folder-uri", self.repo.as_uri(), "--diff"])
        self.assertEqual(file_uri_path(command[-3]).read_bytes(), b"baseline\n")
        self.assertEqual(file_uri_path(command[-1]), self.file)
        environment = launch.call_args.kwargs["env"]
        if sys.platform == "win32":
            self.assertEqual(command[:-7], [str(self.launcher), str(self.cli_entry)])
            self.assertEqual(environment["ELECTRON_RUN_AS_NODE"], "1")
        else:
            self.assertEqual(command[:-7], [str(self.launcher)])
            self.assertNotIn("ELECTRON_RUN_AS_NODE", environment)
        temporary = artifacts.load_artifact(file_uri_path(command[-3]).parent.parent.name)
        self.assertFalse(temporary.published)
        artifacts.cleanup_expired(temporary.expires_at)
        self.assertFalse(file_uri_path(command[-3]).exists())

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux desktop session recovery")
    def test_linux_background_editor_recovers_desktop_environment(self):
        launcher = self.base / "code"
        receipt = self.base / "editor-environment.json"
        authority = str(self.base / "desktop authority")
        launcher.write_text(
            f"#!{sys.executable}\n"
            "import json, os, sys\n"
            "from pathlib import Path\n"
            "keys = ('DISPLAY', 'XAUTHORITY', 'PATH', 'UNRELATED_VALUE', 'ELECTRON_RUN_AS_NODE')\n"
            f"Path({str(receipt)!r}).write_text(json.dumps({{k: os.environ[k] for k in keys if k in os.environ}}))\n"
            "sys.exit(0 if os.environ.get('DISPLAY') == ':73' else 9)\n",
            encoding="utf-8",
        )
        launcher.chmod(0o700)
        background = dict(os.environ)
        for name in ("DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY", "DBUS_SESSION_BUS_ADDRESS"):
            background.pop(name, None)
        background["PATH"] = os.defpath
        background["XDG_RUNTIME_DIR"] = str(self.base / "session")
        desktop = (f"DISPLAY=:73\nXAUTHORITY='{authority}'\n"
                   "UNRELATED_VALUE=not-inherited\nPATH=/not-the-launch-path\nELECTRON_RUN_AS_NODE=1\n")
        editor = SimpleNamespace(
            run=Mock(return_value=subprocess.CompletedProcess([], 0, desktop, "")),
            Popen=subprocess.Popen, DEVNULL=subprocess.DEVNULL, TimeoutExpired=subprocess.TimeoutExpired,
        )
        with patch.dict(os.environ, background, clear=True), \
             patch.object(diff, "find_vscode", return_value=launcher), \
             patch.object(diff, "subprocess", editor):
            result = diff.open_editor(self.target)
            self.assertNotIn("DISPLAY", os.environ)
        self.assertEqual(result["viewer"], "vscode", result)
        environment = json.loads(receipt.read_text())
        self.assertEqual(environment["DISPLAY"], ":73")
        self.assertEqual(environment["XAUTHORITY"], authority)
        self.assertEqual(environment["PATH"], os.defpath)
        self.assertNotIn("UNRELATED_VALUE", environment)
        self.assertNotIn("ELECTRON_RUN_AS_NODE", environment)
        editor.run.assert_called_once()
        self.assertEqual(editor.run.call_args.args[0], ["systemctl", "--user", "show-environment"])
        query_environment = editor.run.call_args.kwargs["env"]
        self.assertEqual(query_environment["DBUS_SESSION_BUS_ADDRESS"],
                         "unix:path=" + str(self.base / "session/bus"))
        self.assertLessEqual(editor.run.call_args.kwargs["timeout"], 5)

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux desktop session recovery")
    def test_linux_editor_preserves_existing_desktop_environment(self):
        with self.editor_dispatch() as launch:
            result = diff.open_editor(self.target)
        self.assertEqual(result["viewer"], "vscode")
        self.assertEqual(launch.call_args.kwargs["env"]["DISPLAY"], ":smartkit-test")

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux desktop session recovery")
    def test_linux_editor_accepts_a_wayland_session_without_x11(self):
        background = dict(os.environ)
        for name in ("DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY", "XDG_RUNTIME_DIR",
                     "DBUS_SESSION_BUS_ADDRESS"):
            background.pop(name, None)
        process = Mock()
        process.wait.return_value = 0
        desktop = "WAYLAND_DISPLAY=wayland-9\nXDG_RUNTIME_DIR=/run/user/1234\n"
        editor = SimpleNamespace(
            run=Mock(return_value=subprocess.CompletedProcess([], 0, desktop, "")),
            Popen=Mock(return_value=process), DEVNULL=subprocess.DEVNULL,
            TimeoutExpired=subprocess.TimeoutExpired,
        )
        with patch.dict(os.environ, background, clear=True), \
             patch.object(diff, "find_vscode", return_value=self.launcher), \
             patch.object(diff, "subprocess", editor):
            result = diff.open_editor(self.target)
        self.assertEqual(result["viewer"], "vscode")
        environment = editor.Popen.call_args.kwargs["env"]
        self.assertEqual(environment["WAYLAND_DISPLAY"], "wayland-9")
        self.assertEqual(environment["XDG_RUNTIME_DIR"], "/run/user/1234")
        self.assertNotIn("DISPLAY", environment)
        self.assertEqual(editor.run.call_args.kwargs["env"]["DBUS_SESSION_BUS_ADDRESS"],
                         "unix:path=/run/user/" + str(os.getuid()) + "/bus")

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux desktop session recovery")
    def test_linux_editor_falls_back_when_desktop_recovery_fails(self):
        background = dict(os.environ)
        background.pop("DISPLAY", None)
        background.pop("WAYLAND_DISPLAY", None)
        failures = [
            subprocess.CompletedProcess([], 1, "", "no user manager"),
            subprocess.CompletedProcess([], 0, "LANG=C\n", ""),
            subprocess.CompletedProcess([], 0, "DISPLAY=\n", ""),
            subprocess.CompletedProcess([], 0, "DISPLAY='unclosed\n", ""),
            subprocess.TimeoutExpired("systemctl", 2),
            FileNotFoundError("systemctl is not installed"),
        ]
        for failure in failures:
            with self.subTest(failure=failure):
                editor = SimpleNamespace(
                    run=Mock(), Popen=Mock(), DEVNULL=subprocess.DEVNULL,
                    TimeoutExpired=subprocess.TimeoutExpired,
                )
                if isinstance(failure, Exception):
                    editor.run.side_effect = failure
                else:
                    editor.run.return_value = failure
                with patch.dict(os.environ, background, clear=True), \
                     patch.object(diff, "find_vscode", return_value=self.launcher), \
                     patch.object(diff, "subprocess", editor):
                    result = diff.open_editor(self.target)
                self.assertEqual(result["viewer"], "web")
                self.assertEqual(result["url"], self.target.url(html_only=True))
                self.assertFalse(editor.Popen.called)

    def test_windows_editor_uses_the_cli_selected_by_the_installed_launcher(self):
        comparison = diff.read_comparison(self.target)
        for executable, script in (("Code.exe", "code.cmd"), ("Code - Insiders.exe", "code-insiders.cmd")):
            with self.subTest(executable=executable):
                install = self.base / Path(executable).stem
                launcher = install / executable
                script_path = install / "bin" / script
                script_path.parent.mkdir(parents=True)
                script_path.write_text(
                    rf'"%~dp0..\{executable}" "%~dp0..\261c84cb1e\resources\app\out\cli.js" %*',
                    encoding="utf-8",
                )
                stale = install / "resources/app/out/cli.js"
                stale.parent.mkdir(parents=True)
                stale.touch()
                entry = install / "261c84cb1e/resources/app/out/cli.js"
                entry.parent.mkdir(parents=True)
                entry.touch()
                process = Mock()
                process.wait.return_value = 0
                with patch.object(diff, "sys", SimpleNamespace(platform="win32")), \
                     patch.object(diff, "read_comparison", return_value=comparison), \
                     patch.object(diff, "find_vscode", return_value=launcher), \
                     patch.object(diff.subprocess, "Popen", return_value=process) as launch, \
                     patch.dict(os.environ, VSCODE_DEV="1", ELECTRON_RUN_AS_NODE="0"):
                    value = diff.open_editor(self.target)
                    self.assertEqual(value["viewer"], "vscode")
                    command = launch.call_args.args[0]
                    self.assertEqual(command[:2], [str(launcher), str(entry)])
                    self.assertEqual(command[-1], self.file.as_uri())
                    self.assertEqual(launch.call_args.kwargs["env"]["ELECTRON_RUN_AS_NODE"], "1")
                    self.assertNotIn("VSCODE_DEV", launch.call_args.kwargs["env"])

                    entry.unlink()
                    launch.reset_mock()
                    value = diff.open_editor(self.target)
                    self.assertEqual(value["url"], self.target.url(html_only=True))
                    launch.assert_not_called()

    def test_editor_fallback_on_absence_failure_or_materialization_error(self):
        with patch.object(diff, "find_vscode", return_value=None):
            self.assertEqual(diff.open_editor(self.target)["url"], self.target.url(html_only=True))
        remote = diff.Target(self.repo, self.name, self.target.base, "https://github.com/o/r/pull/1/files#diff-real")
        with patch.object(diff, "find_vscode", return_value=None):
            self.assertEqual(diff.open_editor(remote)["url"], remote.url(html_only=True))
        comparison = diff.read_comparison(self.target)
        with patch.object(diff, "read_comparison", return_value=comparison), patch.object(diff, "find_vscode", return_value=self.launcher), patch.object(diff.subprocess, "Popen", side_effect=OSError("launcher failed")):
            self.assertEqual(diff.open_editor(self.target)["url"], self.target.url(html_only=True))
        with patch.object(diff, "find_vscode", return_value=self.launcher), patch.object(artifacts, "create_artifact", side_effect=OSError("cache failed")):
            self.assertEqual(diff.open_editor(self.target)["url"], self.target.url(html_only=True))

    def test_deletion_does_not_recreate_the_worktree_file(self):
        self.file.unlink()
        comparison = diff.read_comparison(self.target)
        process = Mock()
        process.wait.return_value = 0
        with patch.object(diff, "read_comparison", return_value=comparison), patch.object(diff, "find_vscode", return_value=self.launcher), patch.object(diff.subprocess, "Popen", return_value=process) as launch:
            diff.open_editor(self.target)
        self.assertEqual(file_uri_path(launch.call_args[0][0][-1]).read_bytes(), b"")
        self.assertFalse(self.file.exists())

    def test_added_file_compares_empty_base_with_real_worktree(self):
        with self.editor_dispatch() as launch, patch.object(artifacts, "create_artifact", wraps=artifacts.create_artifact) as capture:
            result = diff.open_editor(replace(self.target, base="absent"))
        self.assertEqual(result["viewer"], "vscode")
        capture.assert_called_once_with({"before.py": b""})
        command = launch.call_args[0][0]
        self.assertEqual(file_uri_path(command[-3]).read_bytes(), b"")
        self.assertEqual(file_uri_path(command[-1]), self.file)

    def test_nonzero_editor_exit_falls_back_and_live_process_is_dispatched(self):
        comparison = diff.read_comparison(self.target)
        process = Mock()
        process.wait.return_value = 2
        with patch.object(diff, "read_comparison", return_value=comparison), patch.object(diff, "find_vscode", return_value=self.launcher), patch.object(diff.subprocess, "Popen", return_value=process):
            self.assertEqual(diff.open_editor(self.target)["url"], self.target.url(html_only=True))
        process.wait.side_effect = [subprocess.TimeoutExpired("Code.exe", 1), 0]
        with patch.object(diff, "read_comparison", return_value=comparison), patch.object(diff, "find_vscode", return_value=self.launcher), patch.object(diff.subprocess, "Popen", return_value=process):
            self.assertEqual(diff.open_editor(self.target)["viewer"], "vscode")

    @unittest.skipUnless(os.name == "nt", "requires native Windows junctions")
    def test_windows_worktree_junction_cannot_escape(self):
        outside = self.base / "outside"
        outside.mkdir()
        (outside / "secret.py").write_bytes(b"secret")
        link = self.repo / "linked"
        result = subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", str(link), str(outside)], capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        try:
            with self.assertRaisesRegex(ValueError, "redirect"):
                diff.read_comparison(diff.Target(self.repo, "linked/secret.py", "absent"))
            self.assertEqual((outside / "secret.py").read_bytes(), b"secret")
        finally:
            link.rmdir()


class BatchInputTests(DiffFixture, unittest.TestCase):
    def test_shared_context_and_file_overrides_preserve_distinct_baselines(self):
        added = self.repo / "added.py"
        added.write_bytes(b"new file\n")
        batch = self.batch(self.entry(), self.entry(id="F2", path="added.py", base="absent", title="New file"))
        with patch.object(service, "ensure_service") as ensure:
            results = diff.links(batch)
        ensure.assert_called_once_with(port=config.load().port)
        self.assertEqual([result["id"] for result in results], ["M1", "F2"])
        self.assertEqual([result["title"] for result in results], [self.name, "New file"])
        targets = [diff.target_from_query(result["url"].split("?", 1)[1]) for result in results]
        self.assertEqual(diff.read_comparison(targets[0]).before, b"baseline\n")
        self.assertIsNone(diff.read_comparison(targets[1]).before)
        self.assertEqual(diff.read_comparison(targets[1]).after, b"new file\n")
        self.assertTrue(all(set(result) == {"id", "title", "url", "markdown"} for result in results))

    def test_per_file_baseline_without_a_batch_default(self):
        batch = self.batch(self.entry(base="blob:" + self.oid))
        del batch["base"]
        with patch.object(service, "ensure_service"):
            result = diff.links(batch)[0]
        self.assertEqual(diff.target_from_query(result["url"].split("?", 1)[1]), self.target)

    def test_complete_batch_is_validated_before_service_start(self):
        for batch in (
            [], [self.entry()], {}, self.batch(files=[]), self.batch(files={}),
            self.batch(repo="relative"), self.batch(base="HEAD"),
            self.batch(self.entry(base="absent"), base="HEAD"),
            self.batch(self.entry(title=None)), self.batch(self.entry(path="../outside")),
            self.batch(self.entry(github="https://github.com/o/r/pull/1.diff")),
            self.batch(github="https://github.com/o/r/pull/1/files"),
            self.batch(head="f" * 40), self.batch(self.entry(repo=str(self.repo))),
            self.batch(self.entry(github_anchor="diff-observed")),
            self.batch(self.entry(base_path="old.py")),
            {"repo": str(self.repo), "files": [self.entry()]},
            self.batch(self.entry(), self.entry(id="F2", path="other.py", base=None)),
        ):
            with self.subTest(batch=batch), patch.object(service, "ensure_service") as ensure:
                with self.assertRaises(ValueError):
                    diff.links(batch)
                ensure.assert_not_called()

    def test_pr_metadata_generates_files_changed_and_observed_anchor(self):
        pr = {"repository": "Owner/Repo.Name", "number": 507, "head": "f" * 40}
        batch = self.batch(self.entry(), self.entry(id="F2", github_anchor="diff-observedR12-R18"), pr=pr)
        with patch.object(service, "ensure_service"):
            results = diff.links(batch)
        url = "https://github.com/Owner/Repo.Name/pull/507/files"
        expected = [
            url + "#diff-0d3dd6727fedba508a77015e633b5790ffccb390ffb6a760dc2dfc774e1284ec",
            url + "#diff-observedR12-R18",
        ]
        for result, github in zip(results, expected):
            target = diff.target_from_query(result["url"].split("?", 1)[1])
            self.assertEqual(set(result), {"id", "title", "url", "markdown"})
            self.assertEqual(target.github, github)
            self.assertEqual(target.head, pr["head"])
            page = diff.render_page(target)
            self.assertIsNone(page.redirect)
            self.assertNotIn(github.encode(), page.content)

    def test_pr_context_is_complete_and_cannot_supply_a_url(self):
        pr = {"repository": "o/r", "number": 507, "head": "f" * 40}
        invalid = [None, {}, dict(pr, url="https://github.com/o/r/pull/507/files")]
        invalid.extend({key: value for key, value in pr.items() if key != missing} for missing in pr)
        invalid.extend(dict(pr, repository=value) for value in (
            "https://github.com/o/r/pull/507.diff", "o", "o/r/extra", "o/..", "o/r#fragment", "o/r?query"))
        invalid.extend(dict(pr, number=value) for value in (0, -1, True, "507", 1.5))
        invalid.extend(dict(pr, head=value) for value in ("HEAD", "abc", None))
        invalid.extend((dict(pr, branch="topic"), dict(pr, source_repository="o/r"),
                        dict(pr, branch=None, source_repository=None),
                        dict(pr, branch="../topic", source_repository="o/r"),
                        dict(pr, branch="topic", source_repository="https://github.com/o/r")))
        for context in invalid:
            with self.subTest(pr=context), patch.object(service, "ensure_service") as ensure:
                with self.assertRaises(ValueError):
                    diff.links(self.batch(pr=context))
                ensure.assert_not_called()
        for anchor in ("#diff-observed", "https://github.com/o/r/pull/507/files#diff-observed", "", "diff-x\n"):
            with self.subTest(anchor=anchor), patch.object(service, "ensure_service") as ensure:
                with self.assertRaises(ValueError):
                    diff.links(self.batch(self.entry(github_anchor=anchor), pr=pr))
                ensure.assert_not_called()

    def test_pr_effective_baselines_must_be_fixed(self):
        pr = {"repository": "o/r", "number": 1, "head": "f" * 40}
        for batch in (self.batch(base="index", pr=pr), self.batch(self.entry(base="index"), pr=pr)):
            with self.subTest(batch=batch), patch.object(service, "ensure_service") as ensure:
                with self.assertRaises(ValueError):
                    diff.links(batch)
                ensure.assert_not_called()
        with patch.object(service, "ensure_service"):
            result = diff.links(self.batch(self.entry(base="blob:" + self.oid), base="index", pr=pr))[0]
        self.assertEqual(diff.target_from_query(result["url"].split("?", 1)[1]).base, "blob:" + self.oid)

    def test_cli_reads_batch_stdin_and_returns_generated_urls(self):
        batch = self.batch(pr={"repository": "o/r", "number": 507, "head": "f" * 40})
        output = io.StringIO()
        with patch("sys.stdin", io.StringIO(json.dumps(batch))), patch("sys.stdout", output), patch.object(service, "ensure_service"):
            status = cli.main(["diff", "--input", "-"])
        self.assertEqual(status, 0)
        result = json.loads(output.getvalue())[0]
        self.assertEqual(set(result), {"id", "title", "url", "markdown"})
        self.assertEqual(urllib.parse.urlsplit(result["url"]).netloc, "127.0.0.1:47821")
        self.assertEqual(urllib.parse.urlsplit(result["url"]).path, "/diff")
        self.assertTrue(result["markdown"].endswith("](" + result["url"] + ")"))
        target = diff.target_from_query(urllib.parse.urlsplit(result["url"]).query)
        self.assertEqual(target.github,
                         "https://github.com/o/r/pull/507/files#diff-0d3dd6727fedba508a77015e633b5790ffccb390ffb6a760dc2dfc774e1284ec")


class PrDiffTests(DiffFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.run_git("config", "user.name", "Diff Test")
        self.run_git("config", "user.email", "diff@example.test")
        self.run_git("config", "core.autocrlf", "false")
        self.run_git("commit", "-m", "baseline")
        self.before = self.run_git("rev-parse", "HEAD").decode().strip()
        self.run_git("add", "--", self.name)
        self.run_git("commit", "-m", "reviewed PR")
        self.head = self.run_git("rev-parse", "HEAD").decode().strip()
        self.github = "https://github.com/o/r/pull/1/files"
        self.github_file = self.github + "#diff-0d3dd6727fedba508a77015e633b5790ffccb390ffb6a760dc2dfc774e1284ec"
        self.context = diff.Target(self.repo, self.name, "commit:" + self.before, self.github, self.head)

    def prepare(self, context=None):
        target = context or self.context
        entry = self.entry(path=target.path)
        if target.base_path:
            entry["base_path"] = target.base_path
        if urllib.parse.urlsplit(target.github).fragment:
            entry["github_anchor"] = urllib.parse.urlsplit(target.github).fragment
        pr = {"repository": "o/r", "number": 1, "head": target.head}
        if target.branch:
            pr.update(branch=target.branch, source_repository=target.source_repository)
        batch = self.batch(entry, repo=str(target.repo), base=target.base,
                           pr=pr, view=target.view)
        with patch.object(service, "ensure_service"):
            result = diff.links(batch)[0]
        return diff.target_from_query(result["url"].split("?", 1)[1])

    def linked(self, name):
        path = self.base / name
        self.run_git("worktree", "add", "--detach", str(path), self.head)
        return path

    def test_commit_editor_uses_native_git_uri_without_temporary_files(self):
        target = self.prepare()
        with self.editor_dispatch() as launch, patch.object(artifacts, "create_artifact") as capture:
            result = diff.open_editor(target)
        self.assertEqual(result["viewer"], "vscode")
        capture.assert_not_called()
        launch.assert_called_once()
        command = launch.call_args[0][0]
        self.assertEqual(command[-7:-4], ["--folder-uri", self.repo.as_uri(), "--diff"])
        before = urllib.parse.urlsplit(command[-3])
        self.assertEqual(before.scheme, "git")
        self.assertEqual(json.loads(urllib.parse.unquote(before.query)), {"path": str(self.file), "ref": self.before})
        self.assertEqual(command[-1], self.file.as_uri())

    def test_native_diff_keeps_process_git_overrides_out_of_the_editor(self):
        target = self.prepare()
        overrides = {
            "GIT_CONFIG_COUNT": "2",
            "GIT_CONFIG_KEY_0": "review.empty", "GIT_CONFIG_VALUE_0": "",
            "GIT_CONFIG_KEY_1": "review.other", "GIT_CONFIG_VALUE_1": "temporary",
        }
        global_config = str(self.base / "user.gitconfig")
        with patch.dict(os.environ, overrides, GIT_CONFIG_GLOBAL=global_config), self.editor_dispatch() as launch:
            result = diff.open_editor(target)
            self.assertEqual(result["viewer"], "vscode")
            environment = launch.call_args.kwargs["env"]
            self.assertFalse(overrides.keys() & environment.keys())
            self.assertEqual(environment["GIT_CONFIG_GLOBAL"], global_config)
            for key, value in overrides.items():
                self.assertEqual(os.environ[key], value)

    def test_linked_checkout_is_explicitly_targeted_with_its_live_file(self):
        for name in (self.repo / ".worktrees" / "nested review", self.base / "external review"):
            with self.subTest(path=name):
                linked = self.linked(name)
                target = self.prepare(replace(self.context, repo=linked, view="worktree"))
                current = linked / self.name
                current.write_bytes(b"later linked edit\n")
                index = comparisons.git(linked, "ls-files", "--stage")
                with self.editor_dispatch() as launch:
                    result = diff.open_editor(target)
                self.assertEqual(result["viewer"], "vscode")
                launch.assert_called_once()
                command = launch.call_args[0][0]
                self.assertEqual(command[-7:-4], ["--folder-uri", linked.as_uri(), "--diff"])
                before = urllib.parse.urlsplit(command[-3])
                self.assertEqual(before.scheme, "git")
                self.assertEqual(json.loads(urllib.parse.unquote(before.query)),
                                 {"path": str(current), "ref": self.before})
                self.assertEqual(command[-1], current.as_uri())
                self.assertEqual(current.read_bytes(), b"later linked edit\n")
                self.assertEqual(comparisons.git(linked, "ls-files", "--stage"), index)

    def test_index_snapshot_uses_only_a_matching_fixed_commit(self):
        with patch.object(service, "ensure_service"):
            target = diff.target_from_query(urllib.parse.urlsplit(diff.links(self.batch(base="index"))[0]["url"]).query)
        self.assertEqual(target.base_commit, self.head)
        self.file.write_bytes(b"staged snapshot\n")
        self.run_git("add", "--", self.name)
        with patch.object(service, "ensure_service"):
            staged = diff.target_from_query(urllib.parse.urlsplit(diff.links(self.batch(base="index"))[0]["url"]).query)
        self.assertIsNone(staged.base_commit)
        self.file.write_bytes(b"later staged change\n")
        self.run_git("add", "--", self.name)
        self.assertEqual(diff.read_comparison(target).before, b"first edit\n")
        self.assertEqual(diff.read_comparison(staged).before, b"staged snapshot\n")

    def test_native_metadata_mismatch_or_missing_commit_uses_file_comparison(self):
        target = self.prepare()
        for commit in (self.head, "f" * 40):
            with self.subTest(commit=commit), self.editor_dispatch() as launch:
                result = diff.open_editor(replace(target, base_commit=commit))
            self.assertEqual(result["viewer"], "vscode")
            command = launch.call_args[0][0]
            self.assertEqual(file_uri_path(command[-3]).read_bytes(), b"baseline\n")
            self.assertEqual(file_uri_path(command[-1]), self.file)
            launch.assert_called_once()

    def test_native_launch_failure_falls_back_to_web_without_relaunch(self):
        target = self.prepare()
        with self.editor_dispatch() as launch, patch.object(artifacts, "create_artifact") as capture:
            launch.side_effect = OSError("launcher failed")
            result = diff.open_editor(target)
        self.assertEqual(result["url"], target.url(html_only=True))
        page = diff.render_page(target, html_only=True).content
        self.assertIn(diff.published_destination(target.fields()).encode(), page)
        self.assertIn("在 GitHub 查看".encode(), page)
        capture.assert_not_called()
        launch.assert_called_once()

    def test_native_deletion_materializes_only_the_absent_current_side(self):
        self.file.unlink()
        target = self.prepare()
        with self.editor_dispatch() as launch, patch.object(artifacts, "create_artifact", wraps=artifacts.create_artifact) as capture:
            result = diff.open_editor(target)
        self.assertEqual(result["viewer"], "vscode")
        capture.assert_called_once_with({"after.py": b""})
        command = launch.call_args[0][0]
        self.assertEqual(urllib.parse.urlsplit(command[-3]).scheme, "git")
        self.assertEqual(file_uri_path(command[-1]).read_bytes(), b"")
        self.assertFalse(self.file.exists())

    def test_textconv_uses_files_without_executing_the_converter(self):
        target = self.prepare()
        (self.repo / ".gitattributes").write_text("*.py diff=custom\n")
        marker = self.repo / "converter-ran"
        script = self.repo / "converter.py"
        script.write_text("from pathlib import Path\nPath(__file__).with_name('converter-ran').touch()\nprint('converted')\n")
        self.run_git("config", "diff.custom.textconv", '"' + Path(sys.executable).as_posix() + '" "' + script.as_posix() + '"')
        with self.editor_dispatch() as launch:
            result = diff.open_editor(target)
        self.assertEqual(result["viewer"], "vscode")
        command = launch.call_args[0][0]
        self.assertEqual(file_uri_path(command[-3]).read_bytes(), b"baseline\n")
        self.assertFalse(marker.exists())

    def test_replacement_refs_do_not_change_the_fixed_baseline(self):
        target = self.prepare()
        self.run_git("replace", self.before, self.head)
        with self.editor_dispatch() as launch:
            result = diff.open_editor(target)
        self.assertEqual(result["viewer"], "vscode")
        self.assertEqual(file_uri_path(launch.call_args[0][0][-3]).read_bytes(), b"baseline\n")

    def test_current_checkout_and_commit_baseline_are_bound_without_git_writes(self):
        index = self.run_git("ls-files", "--stage")
        objects = self.run_git("count-objects", "-v")
        target = self.prepare()
        self.assertEqual(target.repo, self.repo.resolve())
        self.assertEqual(target.base, "blob:" + self.oid)
        self.assertEqual(target.base_commit, self.before)
        self.assertEqual(target.head, self.head)
        self.assertEqual(target.view, "worktree")
        self.assertEqual(diff.read_comparison(target).before, b"baseline\n")
        self.assertEqual(self.run_git("ls-files", "--stage"), index)
        self.assertEqual(self.run_git("count-objects", "-v"), objects)

    def test_live_link_only_carries_published_fallback_for_the_reviewed_checkout_and_file(self):
        self.assertTrue(self.prepare().published)

        self.file.write_bytes(b"uncommitted repair\n")
        self.assertFalse(self.prepare().published)

        self.run_git("add", "--", self.name)
        self.run_git("commit", "-m", "unpublished repair")
        context = replace(self.context, view="worktree")
        self.assertFalse(self.prepare(context).published)

    def test_html_rechecks_the_live_file_after_link_creation(self):
        target = self.prepare()
        self.assertTrue(target.published)
        self.file.write_text("a new unpushed edit")
        self.assertNotIn("在 GitHub 查看".encode(), diff.render_page(target, html_only=True).content)
        with patch.object(diff, "find_vscode", return_value=None):
            self.assertEqual(diff.open_editor(target)["url"], target.url(html_only=True))

    def test_pr_without_checkout_compares_fixed_sides_without_reading_current_file(self):
        self.run_git("checkout", "--detach", self.before)
        self.assertEqual(self.run_git("cat-file", "-t", self.head).strip(), b"commit")
        target = self.prepare()
        self.assertEqual(target.head, self.head)
        self.assertEqual(target.view, "snapshot")
        self.file.write_bytes(b"unrelated local content\n")
        comparison = diff.read_comparison(target)
        self.assertEqual((comparison.before, comparison.after), (b"baseline\n", b"first edit\n"))
        self.assertIsNone(comparison.worktree_file)
        self.assertIn("固定 PR 快照".encode(), diff.render_page(target, html_only=True).content)
        with self.editor_dispatch() as launch:
            self.assertEqual(diff.open_editor(target)["viewer"], "vscode")
        command = launch.call_args[0][0]
        self.assertEqual(file_uri_path(command[-3]).read_bytes(), b"baseline\n")
        self.assertEqual(file_uri_path(command[-1]).read_bytes(), b"first edit\n")
        self.assertNotEqual(file_uri_path(command[-1]), self.file)
        self.assertEqual(command[-6:-4], ["--reuse-window", "--diff"])
        with patch.object(diff, "find_vscode", return_value=None):
            self.assertEqual(diff.open_editor(target)["url"], target.url(html_only=True))
        self.assertIn(diff.published_destination(target.fields()).encode(),
                      diff.render_page(target, html_only=True).content)

    def test_linked_detached_checkout_is_found_and_binding_survives_later_commits(self):
        self.run_git("checkout", "--detach", self.before)
        linked = self.linked("linked & checkout")
        target = self.prepare()
        self.assertEqual(target.repo, linked.resolve())
        self.assertEqual(target.head, self.head)
        self.assertEqual(target.view, "worktree")
        file = linked / self.name
        file.write_bytes(b"later committed content\n")
        for args in (("add", "--", self.name), ("commit", "-m", "later local commit")):
            result = subprocess.run(["git", "-C", str(linked)] + list(args), capture_output=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
        content = diff.render_page(target, html_only=True).content
        self.assertIn(b"later", content)
        self.assertIn(b"baseline", content)
        self.assertEqual(target.repo, linked.resolve())

    def test_multiple_checkouts_require_explicit_page_selection(self):
        linked = self.linked("other & 'checkout'")
        (linked / self.name).write_bytes(b"different local edit\n")
        target = self.prepare()
        self.assertEqual(target.head, self.head)
        with patch.object(diff, "find_vscode") as find:
            page = diff.render_page(target).content.decode("utf-8")
            response = diff.open_editor(target)
        find.assert_not_called()
        self.assertIn("选择", page)
        self.assertIn("other &amp; &#x27;checkout&#x27;", page)
        self.assertEqual(response["url"], target.url())

        class Links(HTMLParser):
            def __init__(self):
                super().__init__()
                self.urls = []

            def handle_starttag(self, tag, attrs):
                if tag == "a":
                    self.urls.append(dict(attrs)["href"])

        parser = Links()
        parser.feed(diff.render_page(target, html_only=True).content.decode("utf-8"))
        local = [url for url in parser.urls if url.startswith(ORIGIN)]
        self.assertEqual(len(local), 2)
        selected = [diff.target_from_query(url.split("?", 1)[1]) for url in local]
        self.assertEqual({choice.repo for choice in selected}, {self.repo.resolve(), linked.resolve()})
        self.assertTrue(all(choice.view == "worktree" and choice.head == self.head for choice in selected))
        self.assertTrue(all("/diff/html?" in url for url in local))
        self.assertIn(self.github_file, parser.urls)

    def test_rename_uses_before_path_and_new_file_uses_absent_baseline(self):
        renamed = "renamed.py"
        self.file.rename(self.repo / renamed)
        context = replace(self.context, path=renamed, base_path=self.name)
        target = self.prepare(context)
        self.assertEqual(target.base, "blob:" + self.oid)
        self.assertEqual(target.base_commit, self.before)
        self.assertEqual(target.base_path, self.name)
        with self.editor_dispatch() as launch:
            self.assertEqual(diff.open_editor(target)["viewer"], "vscode")
            before_uri = urllib.parse.urlsplit(launch.call_args[0][0][-3])
        self.assertEqual(json.loads(urllib.parse.unquote(before_uri.query))["path"], str(self.repo / self.name))
        self.assertEqual(target.github, self.github + "#diff-b1cb4c2fea8f27faabf83123f17e7e992ed88c065ec16deaef2c77891f8da40d")
        self.assertEqual(diff.read_comparison(target).after, b"first edit\n")
        addition = self.repo / "new.py"
        addition.write_bytes(b"new file\n")
        target = self.prepare(replace(self.context, path="new.py"))
        self.assertEqual(target.base, "absent")
        self.assertIsNone(diff.read_comparison(target).before)

    def test_missing_before_commit_or_repository_does_not_offer_unverified_comparison(self):
        for target in (replace(self.context, base="commit:" + "f" * 40),
                       replace(self.context, repo=self.base / "missing")):
            with self.subTest(target=target):
                prepared = self.prepare(target)
                page = diff.render_page(prepared)
                self.assertIsNone(page.redirect)
                self.assertIn("无法读取比较".encode(), page.content)
                anchor = urllib.parse.urlsplit(self.github_file).fragment
                fixed = "https://github.com/o/r/compare/" + target.base[7:] + ".." + target.head + "#" + anchor
                self.assertNotIn(fixed.encode(), page.content)
                self.assertEqual(diff.open_editor(prepared)["url"], prepared.url())

    def source_context(self):
        self.run_git("branch", "-M", "review/target")
        self.run_git("remote", "add", "origin", "https://github.com/o/r.git")
        return replace(self.context, branch="review/target", source_repository="o/r")

    def inspect_context(self, context):
        return {"repo": str(context.repo), "pr": {"repository": "o/r", "number": 1,
                "head": context.head, "branch": context.branch, "source_repository": context.source_repository}}

    def test_inspect_keeps_wrong_current_branch_at_the_same_commit(self):
        context = self.source_context()
        self.run_git("checkout", "-b", "another-branch")
        result = diff.inspect(self.inspect_context(context))
        self.assertEqual(result["worktrees"], [])
        current = result["current"]
        self.assertEqual(current["repo"], str(self.repo.resolve()))
        self.assertEqual(current["branch"], "another-branch")
        self.assertEqual((current["repository_status"], current["branch_status"], current["status"]),
                         ("related", "different", "same"))
        self.assertEqual(current["remotes"], [{"name": "origin", "repository": "o/r"}])

    def test_inspect_distinguishes_unrelated_and_unverified_repositories(self):
        context = self.source_context()
        request = self.inspect_context(context)
        for remote, repository_status, branch_status in (
                ("https://github.com/other/repository.git", "unrelated", "different"),
                ("/local/unverified/repository", "unknown", "unknown")):
            with self.subTest(remote=remote):
                self.run_git("remote", "set-url", "origin", remote)
                result = diff.inspect(request)
                self.assertEqual(result["worktrees"], [])
                self.assertEqual(result["current"]["repository_status"], repository_status)
                self.assertEqual(result["current"]["branch_status"], branch_status)
                self.assertEqual(result["current"]["status"], "same")
        self.run_git("remote", "remove", "origin")
        current = diff.inspect(request)["current"]
        self.assertEqual((current["repository_status"], current["branch_status"]), ("unknown", "unknown"))

    def test_inspect_source_fork_and_alias_without_exposing_remote_credentials(self):
        context = self.source_context()
        self.run_git("remote", "add", "fork", "https://secret:password@github.com/contributor/r.git")
        self.run_git("branch", "-m", "local-review")
        self.run_git("config", "branch.local-review.remote", "fork")
        self.run_git("config", "branch.local-review.merge", "refs/heads/review/target")
        request = self.inspect_context(replace(context, source_repository="contributor/r"))
        result = diff.inspect(request)
        self.assertEqual(result["current"]["repository_status"], "related")
        self.assertEqual(result["current"]["branch_status"], "matching")
        self.assertEqual(result["current"], result["worktrees"][0])
        self.assertNotIn("secret", json.dumps(result))
        self.assertNotIn("password", json.dumps(result))
        self.run_git("remote", "remove", "origin")
        self.assertEqual(diff.inspect(request)["current"]["repository_status"], "related")

    def test_inspect_detached_current_checkout_and_another_matching_worktree(self):
        context = self.source_context()
        self.run_git("checkout", "--detach", self.head)
        linked = self.base / "review workspace"
        self.run_git("worktree", "add", str(linked), "review/target")
        result = diff.inspect(self.inspect_context(context))
        self.assertIsNone(result["current"]["branch"])
        self.assertEqual((result["current"]["branch_status"], result["current"]["status"]), ("detached", "same"))
        self.assertEqual([entry["repo"] for entry in result["worktrees"]], [str(linked.resolve())])
        self.assertEqual(result["worktrees"][0]["branch_status"], "matching")

    def test_inspect_from_another_task_finds_registered_pr_workspace_without_changes(self):
        context = self.source_context()
        self.run_git("checkout", "-b", "main-fixture", self.before)
        target = self.base / "existing PR task"
        self.run_git("worktree", "add", str(target), "review/target")
        current = self.base / "another task"
        self.run_git("worktree", "add", "-b", "another-task", str(current), self.before)
        current_file = current / self.name
        current_file.write_bytes(b"unrelated task edit\n")
        (target / self.name).write_bytes(b"local PR task edit\n")

        def state(path):
            index = Path(os.fsdecode(self.run_git(
                "-C", str(path), "rev-parse", "--path-format=absolute", "--git-path", "index",
            )).strip())
            return (
                self.run_git("-C", str(path), "symbolic-ref", "HEAD"),
                self.run_git("-C", str(path), "rev-parse", "HEAD"),
                index.read_bytes(),
                (path / self.name).read_bytes(),
            )

        tree_list = self.run_git("worktree", "list", "--porcelain")
        before = (state(current), state(target))
        result = diff.inspect(self.inspect_context(replace(context, repo=current)))
        self.assertEqual(result["current"]["repo"], str(current.resolve()))
        self.assertEqual(result["current"]["branch_status"], "different")
        self.assertTrue(result["current"]["dirty"])
        selected, = result["worktrees"]
        self.assertEqual(selected["repo"], str(target.resolve()))
        self.assertEqual((selected["branch_status"], selected["status"]), ("matching", "same"))
        self.assertEqual(selected["changes"]["unstaged"], [{"path": self.name, "status": "M"}])
        self.assertEqual(selected["changes"]["conflicted"], [])
        self.assertEqual((state(current), state(target)), before)
        self.assertEqual(self.run_git("worktree", "list", "--porcelain"), tree_list)

    def test_inspect_same_name_with_ambiguous_remotes_needs_source_evidence(self):
        context = self.source_context()
        self.run_git("remote", "add", "fork", "https://github.com/contributor/r.git")
        result = diff.inspect(self.inspect_context(context))
        self.assertEqual(result["current"]["repository_status"], "related")
        self.assertEqual(result["current"]["branch_status"], "unknown")
        self.assertEqual(result["worktrees"], [])

    def test_inspect_inventories_partial_staging_renames_and_untracked_files_read_only(self):
        context = self.source_context()
        renamed = "renamed 中文.py"
        self.run_git("mv", self.name, renamed)
        changed = self.repo / renamed
        changed.write_bytes(b"unstaged change after rename\n")
        partial = self.repo / "partial.txt"
        partial.write_bytes(b"staged\n")
        self.run_git("add", "--", partial.name)
        partial.write_bytes(b"staged and unstaged\n")
        folder = self.repo / "untracked directory"
        folder.mkdir()
        (folder / "child 中文.txt").write_bytes(b"untracked\n")
        index = (self.repo / ".git/index").read_bytes()
        objects = self.run_git("count-objects", "-v")
        current = diff.inspect(self.inspect_context(context))["current"]
        self.assertTrue(current["dirty"])
        self.assertEqual(current["status"], "same")
        changes = current["changes"]
        self.assertIn({"path": renamed, "status": "R", "original_path": self.name}, changes["staged"])
        self.assertIn({"path": renamed, "status": "M", "original_path": self.name}, changes["unstaged"])
        self.assertIn({"path": "partial.txt", "status": "A"}, changes["staged"])
        self.assertIn({"path": "partial.txt", "status": "M"}, changes["unstaged"])
        self.assertEqual(changes["untracked"], [{"path": "untracked directory/child 中文.txt", "status": "?"}])
        self.assertEqual(changes["conflicted"], [])
        self.assertEqual((self.repo / ".git/index").read_bytes(), index)
        self.assertEqual(self.run_git("count-objects", "-v"), objects)
        self.assertEqual(changed.read_bytes(), b"unstaged change after rename\n")
        self.assertEqual(partial.read_bytes(), b"staged and unstaged\n")

    @unittest.skipIf(os.name == "nt", "Windows filenames cannot contain newlines")
    def test_inspect_preserves_newlines_in_untracked_paths(self):
        context = self.source_context()
        name = "untracked\nname.txt"
        (self.repo / name).write_bytes(b"untracked\n")
        changes = diff.inspect(self.inspect_context(context))["current"]["changes"]
        self.assertEqual(changes["untracked"], [{"path": name, "status": "?"}])

    def test_inspect_reports_unmerged_paths_as_conflicts(self):
        context = self.source_context()
        self.run_git("checkout", "-b", "other")
        self.file.write_bytes(b"other edit\n")
        self.run_git("commit", "-am", "other edit")
        self.run_git("checkout", "review/target")
        self.file.write_bytes(b"source edit\n")
        self.run_git("commit", "-am", "source edit")
        merged = subprocess.run(["git", "-C", str(self.repo), "merge", "other"], capture_output=True, timeout=10)
        self.assertEqual(merged.returncode, 1, merged.stderr)
        changes = diff.inspect(self.inspect_context(context))["current"]["changes"]
        self.assertEqual(changes["conflicted"], [{"path": self.name, "status": "UU"}])
        self.assertEqual(changes["staged"], [])
        self.assertEqual(changes["unstaged"], [])

    def test_inspect_status_failure_keeps_changes_unknown(self):
        context = self.source_context()
        original = comparisons.git

        def unavailable_status(repo, *arguments):
            if arguments[0] == "status":
                raise PermissionError("status denied")
            return original(repo, *arguments)

        with patch.object(comparisons, "git", side_effect=unavailable_status):
            current = diff.inspect(self.inspect_context(context))["current"]
        self.assertIsNone(current["dirty"])
        self.assertIsNone(current["changes"])
        self.assertEqual(current["status"], "same")
        self.assertIn("status denied", current["message"])

    def test_inspect_head_only_context_does_not_claim_branch_identity(self):
        request = {"repo": str(self.repo), "pr": {"repository": "o/r", "number": 1, "head": self.head}}
        current = diff.inspect(request)["current"]
        self.assertEqual(current["branch_status"], "unknown")
        self.assertEqual(current["repository_status"], "unknown")
        self.assertEqual(current["status"], "same")

    def test_head_discovery_does_not_probe_unrelated_or_prunable_checkouts(self):
        other = self.base / "unrelated"
        self.run_git("worktree", "add", "--detach", str(other), self.before)
        stale = self.linked("stale")
        (stale / ".git").unlink()
        with patch.object(comparisons, "git", wraps=comparisons.git) as git:
            self.assertEqual(comparisons.pr_worktrees(self.context), [self.repo.resolve()])
        self.assertEqual({call.args[0] for call in git.call_args_list}, {self.repo.resolve()})

    def test_matching_registration_cannot_select_a_replacement_repository(self):
        linked = self.linked("replaced")
        linked.rename(self.base / "moved")
        self.run_git("init", str(linked))
        self.assertEqual(comparisons.pr_worktrees(self.context), [self.repo.resolve()])

    def test_stale_registration_cannot_select_another_checkout_of_the_same_repository(self):
        linked = self.linked("stale")
        other = self.base / "other"
        self.run_git("worktree", "add", "--detach", str(other), self.before)
        # Git for Windows hides .git, so update the existing file without recreating it.
        with (linked / ".git").open("r+b") as pointer:
            pointer.write((other / ".git").read_bytes())
            pointer.truncate()
        self.assertEqual(comparisons.pr_worktrees(self.context), [self.repo.resolve()])

    def test_source_branch_discovery_allows_newer_commits_and_dirty_worktree(self):
        context = self.source_context()
        self.file.write_bytes(b"newer committed fix\n")
        self.run_git("add", "--", self.name)
        self.run_git("commit", "-m", "local fix")
        self.file.write_bytes(b"dirty fix\n")
        index = self.run_git("ls-files", "--stage")
        objects = self.run_git("count-objects", "-v")
        prepared = self.prepare(context)
        self.assertEqual(prepared.view, "worktree")
        self.assertEqual(prepared.head, self.head)
        self.assertEqual(diff.read_comparison(prepared).after, b"dirty fix\n")
        output = diff.inspect(self.inspect_context(context))
        observed = output["worktrees"][0]
        self.assertEqual((observed["status"], observed["ahead"], observed["behind"], observed["dirty"]),
                         ("ahead", 1, 0, True))
        self.assertEqual(self.run_git("ls-files", "--stage"), index)
        self.assertEqual(self.run_git("count-objects", "-v"), objects)

    def test_inspect_current_checkout_same_behind_diverged_and_unknown(self):
        context = self.source_context()
        request = self.inspect_context(context)
        self.assertEqual(diff.inspect(request)["worktrees"][0]["status"], "same")
        self.run_git("reset", "--hard", self.before)
        self.assertEqual(diff.inspect(request)["worktrees"][0]["status"], "behind")
        self.file.write_bytes(b"different history\n")
        self.run_git("add", "--", self.name)
        self.run_git("commit", "-m", "diverged local commit")
        observed = diff.inspect(request)["worktrees"][0]
        self.assertEqual((observed["status"], observed["ahead"], observed["behind"]), ("diverged", 1, 1))
        request["pr"]["head"] = "f" * 40
        observed = diff.inspect(request)["worktrees"][0]
        self.assertEqual(observed["status"], "unknown")
        self.assertFalse(observed["dirty"])
        self.assertIn("message", observed)

    def test_inspect_cli_is_read_only_and_starts_no_host(self):
        context = self.source_context()
        output = io.StringIO()
        with patch("sys.stdin", io.StringIO(json.dumps(self.inspect_context(context)))), patch("sys.stdout", output), patch.object(service, "ensure_service") as ensure:
            self.assertEqual(cli.main(["diff", "--inspect", "--input", "-"]), 0)
        ensure.assert_not_called()
        self.assertEqual(json.loads(output.getvalue())["worktrees"][0]["status"], "same")
        self.assertEqual(json.loads(output.getvalue())["current"]["branch_status"], "matching")

    def test_inspection_failure_is_not_reported_as_no_matching_worktree(self):
        context = self.source_context()
        output, diagnostics = io.StringIO(), io.StringIO()
        with patch("sys.stdin", io.StringIO(json.dumps(self.inspect_context(context)))), patch("sys.stdout", output), patch("sys.stderr", diagnostics), patch.object(comparisons, "registered_worktrees", side_effect=PermissionError("lookup denied")), patch.object(service, "ensure_service") as ensure:
            self.assertEqual(cli.main(["diff", "--inspect", "--input", "-"]), 1)
        ensure.assert_not_called()
        self.assertEqual(output.getvalue(), "")
        self.assertIn("lookup denied", diagnostics.getvalue())

    def test_source_identity_rejects_same_name_branch_from_another_fork(self):
        context = self.source_context()
        self.run_git("remote", "add", "fork", "git@github.com:other/r.git")
        self.run_git("config", "branch.review/target.remote", "fork")
        self.run_git("config", "branch.review/target.merge", "refs/heads/review/target")
        result = diff.inspect(self.inspect_context(context))
        self.assertEqual(result["worktrees"], [])
        self.assertEqual(result["current"]["branch_status"], "different")
        self.assertEqual(self.prepare(context).view, "snapshot")

    def test_tracking_identifies_local_branch_alias_and_external_worktree(self):
        context = self.source_context()
        self.run_git("checkout", "--detach", self.before)
        linked = self.base / "external checkout"
        self.run_git("worktree", "add", "-b", "local-alias", str(linked), self.head)
        self.run_git("config", "branch.local-alias.remote", "origin")
        self.run_git("config", "branch.local-alias.merge", "refs/heads/review/target")
        prepared = self.prepare(context)
        self.assertEqual(prepared.repo, linked.resolve())
        self.assertEqual(prepared.view, "worktree")

    def test_registered_worktrees_prefer_project_directory_and_show_lettered_choices(self):
        context = self.source_context()
        preferred = self.repo / ".worktrees" / "arbitrary-folder"
        self.run_git("worktree", "add", "--force", str(preferred), "review/target")
        prepared = self.prepare(context)
        page = diff.render_page(prepared).content.decode()
        self.assertLess(page.index(html.escape(str(preferred.resolve()))), page.index(html.escape(str(self.repo.resolve())) + "</a>"))
        self.assertIn('<ol type="A">', page)
        self.assertEqual(page.count("<li>"), 3)
        self.assertIn("存在未提交修改", page)

    def test_forced_snapshot_and_explicit_worktree_preserve_the_users_selection(self):
        context = self.source_context()
        self.file.write_bytes(b"local live edit\n")
        snapshot = self.prepare(replace(context, view="snapshot"))
        self.assertEqual(diff.read_comparison(snapshot).after, b"first edit\n")
        self.run_git("branch", "-M", "user-selected-alias")
        bound = self.prepare(replace(context, view="worktree"))
        self.assertEqual(bound.view, "worktree")
        self.assertEqual(diff.read_comparison(bound).after, b"local live edit\n")

    def test_snapshot_rename_addition_and_deletion_use_committed_paths(self):
        self.run_git("mv", self.name, "renamed.py")
        (self.repo / "new.py").write_bytes(b"new committed file\n")
        self.run_git("add", "--", "new.py")
        self.run_git("commit", "-m", "rename and add")
        head = self.run_git("rev-parse", "HEAD").decode().strip()
        context = replace(self.context, head=head, view="snapshot")
        renamed = self.prepare(replace(context, path="renamed.py", base_path=self.name))
        self.assertEqual((diff.read_comparison(renamed).before, diff.read_comparison(renamed).after),
                         (b"baseline\n", b"first edit\n"))
        added = diff.read_comparison(self.prepare(replace(context, path="new.py")))
        self.assertEqual((added.before, added.after), (None, b"new committed file\n"))
        deleted = diff.read_comparison(self.prepare(context))
        self.assertEqual((deleted.before, deleted.after), (b"baseline\n", None))

    def test_discovery_failure_can_still_display_a_fixed_snapshot(self):
        with patch.object(comparisons, "pr_worktrees", side_effect=OSError("worktree read failed")):
            target = self.prepare()
        self.assertEqual(target.view, "snapshot")
        self.assertEqual(diff.read_comparison(target).after, b"first edit\n")

    def test_bound_pr_link_retains_diagnostics_when_objects_become_unavailable(self):
        target = self.prepare()
        with patch.object(diff, "read_comparison", side_effect=OSError("retained blob unavailable")), patch.object(diff, "find_vscode") as find:
            page = diff.render_page(target)
            self.assertIn(b"retained blob unavailable", page.content)
            fragment = urllib.parse.urlsplit(target.github).fragment
            expected = "https://github.com/o/r/compare/" + self.before + ".." + self.head + "#" + fragment
            self.assertIn(expected.encode(), page.content)
            self.assertNotIn(b"fetch(", page.content)
            self.assertEqual(diff.open_editor(target)["url"], target.url())
        find.assert_not_called()

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class DiffHttpTests(DiffFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        isolate_local_web(self, self.base)
        self.origin = config.load().origin
        self.server = http_server.WebServer((HOST, config.load().port), http_server.WebHandler)
        self.server.web_state = {"key": "a" * 64, "mode": "applications"}
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.close_server)

    def close_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)

    def request(self, url, *, post=False, headers=None, follow_redirects=True):
        handlers = [urllib.request.ProxyHandler({})]
        if not follow_redirects:
            handlers.append(NoRedirect())
        opener = urllib.request.build_opener(*handlers)
        request = urllib.request.Request(url, headers=headers or {}, data=b"" if post else None)
        try:
            response = opener.open(request, timeout=5)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            return response.status, response.headers, response.read()

    def test_get_does_not_launch_and_post_requires_same_origin(self):
        with patch.object(diff, "open_editor", return_value={"viewer": "vscode", "message": "dispatched"}) as launch:
            code, headers, body = self.request(self.target.url())
            self.assertEqual(code, 200)
            self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
            self.assertIn(b"const automatic=false", body)
            self.assertIn(b"const automatic=true", self.request(self.target.url(), headers={"Sec-Fetch-Site": "cross-site", "Sec-Fetch-User": "?1"})[2])
            self.assertIn(b"const automatic=false", self.request(self.target.url(), headers={"Sec-Fetch-Site": "cross-site"})[2])
            launch.assert_not_called()
            endpoint = self.origin + "/api/diff/open?" + self.target.query()
            self.assertEqual(self.request(endpoint, post=True)[0], 403)
            self.assertEqual(self.request(endpoint, post=True, headers={"Origin": "https://evil.example"})[0], 403)
            launch.assert_not_called()
            result = self.request(endpoint, post=True, headers={"Origin": self.origin, "Sec-Fetch-Site": "same-origin"})
            self.assertEqual(result[0], 200)
            self.assertEqual(json.loads(result[2])["viewer"], "vscode")
            launch.assert_called_once_with(self.target, origin=self.origin)

    def test_html_refresh_reads_current_content_and_rejects_foreign_hosts(self):
        url = self.target.url(html_only=True)
        self.assertEqual(self.request(url)[0], 200)
        self.file.write_bytes(b"latest\n")
        code, headers, content = self.request(url)
        self.assertEqual(code, 200)
        script = content.split(b"<script>")[1].split(b"</script>")[0]
        digest = base64.b64encode(hashlib.sha256(script).digest()).decode()
        self.assertIn(f"script-src 'sha256-{digest}'", headers["Content-Security-Policy"])
        self.assertIn(b"latest", content)
        self.assertIn(b"baseline", content)
        self.assertEqual(self.request(url, headers={"Host": "evil.example"})[0], 403)
        self.assertEqual(self.request(url, headers={"Origin": "null"})[0], 403)

    def test_native_locator_survives_the_web_launch_endpoint(self):
        target = replace(self.target, base_commit="a" * 40, base_path="old.py")
        with patch.object(diff, "open_editor", return_value={"viewer": "vscode", "message": "dispatched"}) as launch:
            code, _, body = self.request(self.origin + "/api/diff/open?" + target.query(),
                                         post=True, headers={"Origin": self.origin})
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(body)["viewer"], "vscode")
        launch.assert_called_once_with(target, origin=self.origin)

    def test_fixed_snapshot_get_and_editor_post_preserve_both_committed_sides(self):
        self.run_git("config", "user.name", "Diff Test")
        self.run_git("config", "user.email", "diff@example.test")
        self.run_git("config", "core.autocrlf", "false")
        self.run_git("commit", "-m", "fixed before")
        before = self.run_git("rev-parse", "HEAD").decode().strip()
        self.run_git("add", "--", self.name)
        self.run_git("commit", "-m", "fixed after")
        head = self.run_git("rev-parse", "HEAD").decode().strip()
        self.file.write_bytes(b"unrelated current contents\n")
        target = diff.Target(self.repo, self.name, self.target.base, "https://github.com/o/r/pull/1/files",
                             head, base_commit=before, view="snapshot")
        with patch.object(diff, "find_vscode") as find:
            status, _, body = self.request(target.url(html_only=True))
        find.assert_not_called()
        self.assertEqual(status, 200)
        self.assertIn(b"baseline", body)
        self.assertIn(b"first", body)
        self.assertNotIn(b"unrelated", body)
        with self.editor_dispatch() as launch:
            status, _, body = self.request(self.origin + "/api/diff/open?" + target.query(),
                                           post=True, headers={"Origin": self.origin})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["viewer"], "vscode")
        command = launch.call_args[0][0]
        self.assertEqual(file_uri_path(command[-3]).read_bytes(), b"baseline\n")
        self.assertEqual(file_uri_path(command[-1]).read_bytes(), b"first edit\n")
        self.assertIn(before[:12], file_uri_path(command[-3]).name)
        self.assertIn(head[:12], file_uri_path(command[-1]).name)

    def test_missing_pr_objects_show_reason_without_substituting_remote_content(self):
        github = "https://github.com/o/r/pull/1/files"
        target = diff.Target(self.repo, self.name, self.target.base, github, "f" * 40)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
        with patch.object(diff, "find_vscode") as find:
            for url in (target.url(), target.url(html_only=True)):
                with opener.open(url, timeout=5) as response:
                    self.assertEqual(response.code, 200)
                    body = response.read()
                    self.assertIn("无法读取比较".encode(), body)
                    self.assertNotIn(github.encode(), body)
                    self.assertIn("没有可验证的远端审阅版本".encode(), body)
                    self.assertNotIn(b"fetch(", body)
        find.assert_not_called()

    def test_foreign_worktree_uses_fixed_github_file_only_on_get(self):
        # This is a Pin Server URL shape with the actual base/head and file
        # from SmartKit PR #55. On Linux, use pathlib's Windows path semantics.
        path = "skills/review-for-humans/SKILL.md"
        anchor = diff.github_file_anchor(path)
        base = "f093983bd9c97ae6511e4923ffc4b78ba81df5aa"
        head = "c30a106d121b2a5407b33a24663ca1909b084d15"
        github = "https://github.com/wenyue/SmartKit/pull/55/files" + anchor
        fields = dict(repo="/root/work/SmartKit", path=path, base="blob:fe1d72c6a2e8ca243740421fed02b3d1bac20e41",
                      github=github, base_commit=base, head=head, view="snapshot")
        query = urllib.parse.urlencode(fields)
        compare = ("https://github.com/wenyue/SmartKit/compare/" + base + ".." + head + anchor).encode()
        with patch.object(comparisons, "Path", Path if os.name == "nt" else PureWindowsPath), \
                patch.object(diff, "read_comparison") as read, patch.object(diff, "open_editor") as launch:
            for route in ("/diff", "/diff/html"):
                status, headers, body = self.request(self.origin + route + "?" + query)
                self.assertEqual(status, 200)
                self.assertNotIn("Location", headers)
                self.assertIn(compare, body)
                self.assertNotIn(github.encode(), body)
                self.assertNotIn(b"fetch(", body)
            self.assertEqual(self.request(self.origin + "/diff?" + query, headers={"Origin": "null"})[0], 403)
            self.assertEqual(self.request(self.origin + "/api/diff/open?" + query, post=True,
                                          headers={"Origin": self.origin})[0], 400)
        read.assert_not_called()
        launch.assert_not_called()

    def test_pin_server_live_review_redirects_only_for_a_published_user_navigation(self):
        path = "lib/workshop/services/workshop_service/service_internal_cache_pool.dart"
        base = "1e28eb7af0c299bde2c358ae1d4b8a7d8695d07c"
        head = "594b339fd867b47322d690b511bb350079d17305"
        fields = dict(
            repo="/root/work/OtakuRoom/.worktrees/workshop-cache-reclaim-admission",
            path=path,
            base="blob:65c585a40fb95e950694926f4314daefed6b7934",
            github="https://github.com/wenyue/OtakuRoom/pull/653/files" + diff.github_file_anchor(path),
            base_commit=base, head=head, view="worktree",
            branch="codex/workshop-cache-reclaim-admission", source_repository="wenyue/OtakuRoom",
        )
        expected = f"https://github.com/wenyue/OtakuRoom/compare/{base}..{head}" + diff.github_file_anchor(path)
        navigation = {"Sec-Fetch-User": "?1", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-Dest": "document"}
        with patch.object(comparisons, "Path", Path if os.name == "nt" else PureWindowsPath):
            for overrides, headers, redirects in (
                ({"published": "1"}, navigation, True),
                ({"published": "1"}, {}, False),
                ({"published": "1"}, dict(navigation, **{"Sec-Fetch-Dest": "iframe"}), False),
                ({}, navigation, False),
                ({"published": "1", "base_commit": head}, navigation, False),
            ):
                with self.subTest(overrides=overrides, headers=headers):
                    query = urllib.parse.urlencode(dict(fields, **overrides))
                    status, response, body = self.request(
                        self.origin + "/diff?" + query, headers=headers, follow_redirects=False,
                    )
                    if redirects:
                        self.assertEqual(status, 303)
                        self.assertEqual(response["Location"], expected)
                        self.assertEqual(response["Referrer-Policy"], "no-referrer")
                    else:
                        self.assertEqual(status, 200)
                        self.assertNotIn("Location", response)
                        if not overrides or overrides.get("base_commit") == head:
                            self.assertNotIn(b"https://github.com", body)
                        else:
                            self.assertIn(expected.encode(), body)

    def test_missing_same_os_worktree_redirects_but_a_usable_worktree_stays_local(self):
        self.run_git("config", "user.name", "SmartKit Test")
        self.run_git("config", "user.email", "smartkit-test@example.test")
        self.file.write_bytes(b"baseline\n")
        self.run_git("add", "--", self.name)
        self.run_git("commit", "-m", "comparison baseline")
        before = self.run_git("rev-parse", "HEAD").decode().strip()
        self.file.write_bytes(b"published edit\n")
        self.run_git("add", "--", self.name)
        self.run_git("commit", "-m", "published update")
        head = self.run_git("rev-parse", "HEAD").decode().strip()
        batch = self.batch(base="commit:" + before, view="worktree",
                           pr={"repository": "o/r", "number": 1, "head": head})
        with patch.object(service, "ensure_service"):
            target = diff.target_from_query(urllib.parse.urlsplit(diff.links(batch)[0]["url"]).query)
        self.assertTrue(target.published)
        navigation = {"Sec-Fetch-User": "?1", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-Dest": "document"}
        code, headers, body = self.request(target.url(html_only=True), headers=navigation, follow_redirects=False)
        self.assertEqual(code, 200)
        self.assertNotIn("Location", headers)
        self.assertIn(b"published&nbsp;edit", body)

        missing = replace(target, repo=self.base / "missing")
        code, headers, _ = self.request(missing.url(), headers=navigation, follow_redirects=False)
        self.assertEqual(code, 303)
        self.assertEqual(headers["Location"],
                         f"https://github.com/o/r/compare/{before}..{head}" + diff.github_file_anchor(self.name))

    def test_foreign_added_snapshot_links_to_the_fixed_file(self):
        head = "b" * 40
        fields = dict(repo="/root/work/SmartKit", path=self.name, base="absent", head=head, view="snapshot",
                      github="https://github.com/wenyue/SmartKit/pull/55/files")
        query = urllib.parse.urlencode(fields)
        with patch.object(comparisons, "Path", Path if os.name == "nt" else PureWindowsPath):
            status, _, body = self.request(self.origin + "/diff?" + query)
        self.assertEqual(status, 200)
        expected = "https://github.com/wenyue/SmartKit/blob/" + head + "/" + urllib.parse.quote(self.name)
        self.assertIn(expected.encode(), body)

    def test_foreign_worktree_distinguishes_legacy_unpublished_and_invalid_links(self):
        github = "https://github.com/wenyue/SmartKit/pull/55/files#diff-observedR12-R18"
        fields = dict(repo="/root/work/SmartKit", path="skills/review-for-humans/SKILL.md",
                      base="blob:" + self.oid)
        with patch.object(comparisons, "Path", Path if os.name == "nt" else PureWindowsPath):
            for old in (github, "https://github.com/wenyue/SmartKit/pull/55"):
                status, headers, body = self.request(
                    self.origin + "/diff?" + urllib.parse.urlencode(dict(fields, github=old)))
                self.assertEqual(status, 400)
                self.assertNotIn("Location", headers)
                self.assertNotIn(old.encode(), body)
                self.assertIn(b"fixed head", body)

            status, _, body = self.request(self.origin + "/diff?" + urllib.parse.urlencode(fields))
            self.assertEqual(status, 200)
            self.assertIn("原机器上查看".encode(), body)
            self.assertNotIn(b"https://github.com", body)

            for invalid in (dict(github="https://example.com/wenyue/SmartKit/pull/55/files"),
                            dict(github="https://github.com/wenyue/../pull/55/files"),
                            dict(github=github, path="../SKILL.md"),
                            dict(github=github, base="index"),
                            dict(github=github, head="master"),
                            dict(github=github, repo="relative/SmartKit")):
                with self.subTest(invalid=invalid):
                    query = urllib.parse.urlencode(dict(fields, **invalid))
                    status, headers, body = self.request(self.origin + "/diff?" + query)
                    self.assertEqual(status, 400)
                    self.assertNotIn("Location", headers)
                    self.assertNotIn(b"<a ", body)

    def test_unpublished_missing_native_worktree_has_no_remote_comparison(self):
        target = replace(self.target, repo=self.base / "unavailable")
        status, _, body = self.request(target.url())
        self.assertEqual(status, 404)
        self.assertIn("原机器上查看".encode(), body)
        self.assertNotIn(b"https://github.com", body)


if __name__ == "__main__":
    unittest.main()
