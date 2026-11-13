#!/usr/bin/env python3
"""Check launcher data-directory selection without opening real browser profiles."""

import os
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


LAUNCHER = Path(__file__).with_name('run-frankenbrowser.py').resolve()
ROOT = LAUNCHER.parents[1]


class LauncherDirectoryTest(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory(prefix='franken-launcher-')
        self.addCleanup(self.scratch.cleanup)
        self.directory = Path(self.scratch.name)
        self.environment = os.environ.copy()
        self.environment.pop('XDG_CONFIG_HOME', None)

    def resolve(self, *arguments):
        return subprocess.run(
            [sys.executable, str(LAUNCHER), '--print-user-data-dir', *arguments],
            cwd=self.directory, env=self.environment, capture_output=True,
            text=True, timeout=10)

    def test_default_is_independent_frankenbrowser_directory(self):
        result = self.resolve()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), str(Path.home() / '.config/frankenbrowser'))

    def test_absolute_xdg_directory_is_honored_without_creating_it(self):
        config_dir = self.directory / 'custom config'
        self.environment['XDG_CONFIG_HOME'] = str(config_dir)
        result = self.resolve()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), str(config_dir / 'frankenbrowser'))
        self.assertFalse(config_dir.exists())

    def test_relative_xdg_directory_falls_back_to_user_config(self):
        self.environment['XDG_CONFIG_HOME'] = 'relative-config'
        result = self.resolve()
        self.assertEqual(result.stdout.strip(), str(Path.home() / '.config/frankenbrowser'))

    def test_named_test_profile_keeps_existing_checkout_location(self):
        self.environment['XDG_CONFIG_HOME'] = str(self.directory / 'config')
        result = self.resolve('--profile', 'workspaces-test')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), str(ROOT / 'profiles/workspaces-test'))

    def test_custom_directory_can_be_relative_and_contain_spaces(self):
        result = self.resolve('--user-data-dir', 'browser data')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), str(self.directory / 'browser data'))
        self.assertFalse((self.directory / 'browser data').exists())

    def test_profile_and_custom_directory_cannot_be_combined(self):
        result = self.resolve('--profile', 'test', '--user-data-dir', 'custom')
        self.assertEqual(result.returncode, 2)

    def test_test_profile_cannot_escape_checkout(self):
        self.assertEqual(self.resolve('--profile', '../elsewhere').returncode, 2)

    def test_empty_custom_directory_is_rejected(self):
        self.assertEqual(self.resolve('--user-data-dir', '').returncode, 2)

    def test_browser_arguments_cannot_silently_override_directory(self):
        result = self.resolve('--profile', 'test', '--', '--user-data-dir=elsewhere')
        self.assertEqual(result.returncode, 2)

    def test_incomplete_build_is_blocked_before_touching_profile(self):
        launcher = self.directory / 'scripts/run-frankenbrowser.py'
        launcher.parent.mkdir()
        launcher.write_bytes(LAUNCHER.read_bytes())
        state = self.directory / 'artifacts/builds/frankenbrowser/status.json'
        state.parent.mkdir(parents=True)
        profile = self.directory / 'profile'
        for status in ['building', 'failed', 'needs_browser_build', 'unknown']:
            with self.subTest(status=status):
                state.write_text(json.dumps({'status': status}))
                result = subprocess.run(
                    [sys.executable, str(launcher), '--user-data-dir', str(profile)],
                    capture_output=True, text=True, timeout=10)
                self.assertEqual(result.returncode, 1)
                self.assertIn('Browser build is not ready', result.stderr)
                self.assertFalse(profile.exists())


if __name__ == '__main__':
    unittest.main()
