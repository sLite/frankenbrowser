#!/usr/bin/env python3
"""Check that incomplete builds cannot be advertised as launchable."""

import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


HELPER = Path(__file__).resolve().parents[1] / 'build/linux/build-browser.py'
spec = importlib.util.spec_from_file_location('build_browser', HELPER)
helper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(helper)


class BuildReadinessTest(unittest.TestCase):
    def run_build(self, arguments=(), fail_call=None):
        with tempfile.TemporaryDirectory(prefix='franken-build-state-') as scratch:
            root = Path(scratch)
            state = root / 'artifacts/builds/frankenbrowser/status.json'
            calls = []

            def execute(command, **kwargs):
                self.assertEqual(json.loads(state.read_text())['status'], 'building')
                calls.append(command)
                if len(calls) == fail_call:
                    raise subprocess.CalledProcessError(1, command)

            with patch.object(helper, '__file__', str(root / 'build/linux/build-browser.py')), \
                    patch.object(sys, 'argv', [str(HELPER), *arguments]), \
                    patch.object(helper.subprocess, 'run', side_effect=execute):
                if fail_call:
                    with self.assertRaises(subprocess.CalledProcessError):
                        helper.main()
                else:
                    self.assertEqual(helper.main(), 0)
            return json.loads(state.read_text())['status'], calls

    def test_successful_browser_build_is_ready(self):
        status, calls = self.run_build()
        self.assertEqual(status, 'ready')
        self.assertEqual(len(calls), 1)

    def test_rpm_release_is_forwarded_to_gn(self):
        status, calls = self.run_build(['--rpm-release', '2'])
        self.assertEqual(status, 'ready')
        self.assertIn('frankenbrowser_rpm_release:2', calls[0])

    def test_packaged_configurations_disable_developer_assertions(self):
        for configuration in ['Static', 'Release']:
            with self.subTest(configuration=configuration):
                status, calls = self.run_build(['--configuration', configuration])
                self.assertEqual(status, 'ready')
                self.assertIn('dcheck_always_on:false', calls[0])
                self.assertIn('enable_expensive_dchecks:false', calls[0])

    def test_component_build_keeps_upstream_assertion_settings(self):
        _, calls = self.run_build()
        self.assertNotIn('dcheck_always_on:false', calls[0])
        self.assertNotIn('enable_expensive_dchecks:false', calls[0])

    def test_every_build_uses_public_component_updater(self):
        for arguments in [(), ('--full-brave-features',), ('--configuration', 'Static')]:
            with self.subTest(arguments=arguments):
                _, calls = self.run_build(arguments)
                self.assertIn('updater_prod_endpoint:'
                              'https://update.googleapis.com/service/update2/json', calls[0])

    def test_default_build_disables_brave_hosted_features(self):
        _, calls = self.run_build()
        for feature in ['enable_tor', 'enable_psst', 'enable_brave_stats_updater',
                        'enable_local_ai']:
            self.assertIn(f'{feature}:false', calls[0])

    def test_failed_build_stays_blocked(self):
        status, _ = self.run_build(fail_call=1)
        self.assertEqual(status, 'failed')

    def test_object_only_preflight_requires_full_browser_build(self):
        status, _ = self.run_build(['--target', 'obj/example.o'])
        self.assertEqual(status, 'needs_browser_build')

    def test_verification_must_finish_before_ready(self):
        status, calls = self.run_build(['--verify'])
        self.assertEqual(status, 'ready')
        self.assertEqual(len(calls), 2)
        status, _ = self.run_build(['--verify'], fail_call=2)
        self.assertEqual(status, 'failed')


if __name__ == '__main__':
    unittest.main()
