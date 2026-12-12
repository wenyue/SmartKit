"""Current-user path selection, independent web addresses, and safe errors."""
from contextlib import ExitStack
from dataclasses import FrozenInstanceError
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "runtime"))
from local_web import config


class LocalWebConfigTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.config_root = self.root / "config"
        self.path = self.config_root / "smartkit" / "config.toml"
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.config_root)}))
        stack.enter_context(mock.patch.object(config.sys, "platform", "linux"))

    def write_config(self, text: str) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(text, encoding="utf-8")

    def test_no_config_keeps_default_without_creating_files(self):
        settings = config.load()
        self.assertEqual(settings.path, self.path)
        self.assertEqual(settings.port, 47821)
        self.assertEqual(settings.origin, "http://127.0.0.1:47821")
        self.assertEqual(settings.base_url, settings.origin)
        self.assertFalse(self.config_root.exists())
        with self.assertRaises(FrozenInstanceError):
            settings.port = 47822

    def test_empty_table_and_unrelated_settings_do_not_change_defaults(self):
        self.write_config("[unrelated]\nport = 1234\n[local_web]\n")
        settings = config.load()
        self.assertEqual(settings.port, 47821)
        self.assertEqual(settings.base_url, settings.origin)

    def test_linux_uses_home_for_unset_or_relative_xdg_config(self):
        with mock.patch.object(Path, "home", return_value=self.root / "home"):
            for value in (None, "", "relative/config"):
                with self.subTest(value=value), mock.patch.dict(os.environ):
                    if value is None:
                        os.environ.pop("XDG_CONFIG_HOME", None)
                    else:
                        os.environ["XDG_CONFIG_HOME"] = value
                    self.assertEqual(config.load().path, self.root / "home/.config/smartkit/config.toml")

    def test_windows_uses_local_appdata_not_xdg(self):
        local_appdata = self.root / "local"
        path = local_appdata / "smartkit/config.toml"
        path.parent.mkdir(parents=True)
        path.write_text("local_web.port = 47822\n", encoding="utf-8")
        with mock.patch.object(config.sys, "platform", "win32"), mock.patch.dict(
            os.environ, {"LOCALAPPDATA": str(local_appdata)}
        ):
            settings = config.load()
        self.assertEqual(settings.path, path)
        self.assertEqual(settings.origin, "http://127.0.0.1:47822")

    def test_only_loopback_port_changes_both_addresses(self):
        self.write_config("[local_web]\nport = 65535 # highest valid port\n")
        settings = config.load()
        self.assertEqual(settings.port, 65535)
        self.assertEqual(settings.origin, "http://127.0.0.1:65535")
        self.assertEqual(settings.base_url, settings.origin)

    def test_only_base_url_keeps_default_listener_and_normalizes_prefix(self):
        self.write_config("local_web.base_url = 'HTTPS://Tools.Example.test:8443/team/smartkit/'\n")
        settings = config.load()
        self.assertEqual(settings.port, 47821)
        self.assertEqual(settings.origin, "http://127.0.0.1:47821")
        self.assertEqual(settings.base_url, "https://tools.example.test:8443/team/smartkit")

    def test_both_fields_keep_link_and_loopback_ports_separate(self):
        self.write_config("[local_web]\nport = 1\nbase_url = 'http://[2001:db8::1]:8080/'\n")
        settings = config.load()
        self.assertEqual(settings.port, 1)
        self.assertEqual(settings.origin, "http://127.0.0.1:1")
        self.assertEqual(settings.base_url, "http://[2001:db8::1]:8080")

    @unittest.skipUnless(sys.platform.startswith("linux"), "proxy token permissions are Linux-only")
    def test_remote_link_requires_a_private_proxy_token_and_https(self):
        token = self.root / "token"
        secret = "1" * 64
        token.write_text(secret + "\n", encoding="ascii")
        token.chmod(0o600)
        settings = f'proxy_token_file = {json.dumps(str(token))}\n'
        self.write_config('[local_web]\nbase_url = "https://tools.example.test:443/prefix"\n' + settings)
        config_value = config.load()
        self.assertEqual(config_value.link_base_url, "https://tools.example.test:443/prefix")
        self.assertEqual(config_value.proxy_origin, "https://tools.example.test")
        self.assertNotIn(secret, repr(config_value))
        token.chmod(0o644)
        with self.assertRaisesRegex(ValueError, "private file"):
            config.load()
        token.chmod(0o600)
        self.write_config('[local_web]\nbase_url = "http://tools.example.test/prefix"\n' + settings)
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            config.load()

    def test_preview_roots_reject_unconfined_directory_syntax(self):
        for invalid in ("true", "['relative']", "['/']", "['/parent/../other']"):
            with self.subTest(invalid=invalid):
                self.write_config(f"[local_web]\npreview_roots = {invalid}\n")
                with self.assertRaises(ValueError):
                    config.load()

    def test_invalid_listener_ports_are_not_defaulted(self):
        for value in ("0", "65536", "true", "47821.0", '"47821"', "[]"):
            with self.subTest(value=value):
                self.write_config(f"[local_web]\nport = {value}\n")
                with self.assertRaisesRegex(ValueError, r"local_web\.port.*1 to 65535") as error:
                    config.load()
                self.assertIn(str(self.path), str(error.exception))

    def test_invalid_bases_do_not_echo_the_value(self):
        for value in (
            "", False, "//example.test", "ftp://example.test", "https:///example.test",
            "https://name:private-marker@example.test", "https://example.test?", "https://example.test#",
            "https://example.test:0", "https://example.test:", "https://example.test:65536",
            "https://example.test:not-a-port", "https://[1:2]", "https://[::1]extra", "https://-bad.test",
            "https://bad..test", "https://2130706433", "https://127.0.0.01", "https://%65xample.test",
            " https://example.test", "https://example.test\n/prefix", "https://example.test\\other",
            "https://example.test/./prefix", "https://example.test/a/../prefix", "https://example.test//prefix",
            "https://example.test/%2fprefix", "https://example.test/has space",
        ):
            with self.subTest(value=value):
                self.write_config(f"local_web.base_url = {json.dumps(value)}\n")
                with self.assertRaisesRegex(ValueError, r"local_web\.base_url.*absolute HTTP\(S\)") as error:
                    config.load()
                self.assertIn(str(self.path), str(error.exception))
                self.assertNotIn("private-marker", str(error.exception))

    def test_invalid_config_gives_path_and_no_file_contents(self):
        self.write_config("local_web = 'private-marker'\n")
        with self.assertRaisesRegex(ValueError, r"\[local_web\]"):
            config.load()
        for content in (b"broken = 'private-marker\n", b"\xff"):
            with self.subTest(content=content):
                self.path.write_bytes(content)
                with self.assertRaisesRegex(ValueError, "Invalid TOML") as error:
                    config.load()
                self.assertIn(str(self.path), str(error.exception))
                self.assertNotIn("private-marker", str(error.exception))
                self.assertTrue(error.exception.__suppress_context__)

    def test_unreadable_config_is_not_treated_as_absent(self):
        self.path.mkdir(parents=True)
        with self.assertRaises(OSError) as error:
            config.load()
        self.assertEqual(error.exception.filename, str(self.path))
