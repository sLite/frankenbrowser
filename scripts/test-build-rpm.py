#!/usr/bin/env python3
"""Check production packaging defaults and the explicit Static development mode."""

import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / 'build/linux/build-rpm.py'
spec = importlib.util.spec_from_file_location('build_rpm', SCRIPT)
helper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(helper)


class PackagingTest(unittest.TestCase):
    def build(self, arguments=()):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            core = root / 'brave/src/brave'
            core.mkdir(parents=True)
            (core / 'package.json').write_text(json.dumps({'version': '1.102.8'}))
            name = 'frankenbrowser-rpm' if 'Static' in arguments else 'frankenbrowser-rpm-release'
            output = root / 'brave/src/out' / name
            output.mkdir(parents=True)
            (output / 'frankenbrowser-1.102.8-11.x86_64.rpm').touch()

            def check(command, **kwargs):
                return '' if command[0] == 'podman' else 'frankenbrowser\n1.102.8\n11\n'

            with patch.object(helper, '__file__', str(root / 'build/linux/build-rpm.py')), \
                    patch.object(sys, 'argv', [str(SCRIPT), '--rpm-release', '11', *arguments]), \
                    patch.object(helper.subprocess, 'check_output', side_effect=check), \
                    patch.object(helper.subprocess, 'run') as run:
                helper.main()
            return [call.args[0] for call in run.call_args_list
                    if str(root / 'build/linux/build-browser.py') in call.args[0]]

    def test_default_rpm_builds_and_tests_release_in_separate_output(self):
        commands = self.build()
        self.assertEqual(len(commands), 2)
        for command in commands:
            self.assertEqual(command[command.index('--configuration') + 1], 'Release')
            self.assertEqual(command[command.index('--build-dir') + 1], 'frankenbrowser-rpm-release')
        self.assertIn('--verify', commands[0])
        self.assertIn('//chrome/installer/linux:stable_rpm', commands[1])

    def test_static_remains_an_explicit_development_option(self):
        commands = self.build(['--configuration', 'Static'])
        self.assertEqual(commands[0][commands[0].index('--configuration') + 1], 'Static')
        self.assertEqual(commands[0][commands[0].index('--build-dir') + 1], 'frankenbrowser-rpm')


if __name__ == '__main__':
    unittest.main()
