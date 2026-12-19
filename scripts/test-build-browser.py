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
    def run_build(self, arguments=(), fail_call=None, bad_optimizations=False):
        with tempfile.TemporaryDirectory(prefix='franken-build-state-') as scratch:
            root = Path(scratch)
            build_dir = ('frankenbrowser-release' if 'Release' in arguments else 'frankenbrowser')
            state = root / 'artifacts/builds' / build_dir / 'status.json'
            (root / 'sources.lock.json').write_text(json.dumps({
                'implementation': {'revision': 'implementation'},
                'engine_dependencies': {'chromium': {'revision': 'chromium'}}}))
            calls = []

            def execute(command, **kwargs):
                self.assertEqual(json.loads(state.read_text())['status'], 'building')
                calls.append(command)
                if len(calls) == fail_call:
                    raise subprocess.CalledProcessError(1, command)
                if '--list' in command:
                    values = dict(helper.PRODUCTION_SETTINGS)
                    values.update({'pgo_data_path': '//browser.profdata',
                                   'v8_builtins_profiling_log_file': '//x64.profile'})
                    if bad_optimizations:
                        values['chrome_pgo_phase'] = 0
                    stdout = '\n'.join(f'{key} = {json.dumps(value)}'
                                       for key, value in values.items())
                else:
                    stdout = json.dumps({'browser': {'gn_path': '//browser.profdata'},
                                         'v8': {'gn_path': '//x64.profile'}})
                return subprocess.CompletedProcess(command, 0, stdout=stdout)

            with patch.object(helper, '__file__', str(root / 'build/linux/build-browser.py')), \
                    patch.object(sys, 'argv', [str(HELPER), *arguments]), \
                    patch.object(helper.subprocess, 'run', side_effect=execute):
                if fail_call or bad_optimizations:
                    with self.assertRaises(RuntimeError if bad_optimizations else subprocess.CalledProcessError):
                        helper.main()
                else:
                    self.assertEqual(helper.main(), 0)
            return json.loads(state.read_text())['status'], calls

    def test_successful_browser_build_is_ready(self):
        status, calls = self.run_build()
        self.assertEqual(status, 'ready')
        self.assertEqual(len(calls), 1)

    def test_channel_defaults_to_stable_and_allows_explicit_override(self):
        for args, expected in [([], 'release'), (['--channel', 'dev'], 'dev')]:
            with self.subTest(args=args):
                _, calls = self.run_build(args)
                self.assertEqual(calls[0][calls[0].index('--channel') + 1], expected)

    def test_rpm_release_is_forwarded_to_gn(self):
        status, calls = self.run_build(['--rpm-release', '2'])
        self.assertEqual(status, 'ready')
        self.assertIn('frankenbrowser_rpm_release:2', calls[0])

    def test_packaged_configurations_disable_developer_assertions(self):
        for configuration in ['Static', 'Release']:
            with self.subTest(configuration=configuration):
                status, calls = self.run_build(['--configuration', configuration])
                self.assertEqual(status, 'ready')
                build = next(command for command in calls if 'pnpm' in command)
                self.assertIn('dcheck_always_on:false', build)
                self.assertIn('enable_expensive_dchecks:false', build)

    def test_release_prepares_profiles_and_enables_production_optimizations(self):
        status, calls = self.run_build(['--configuration', 'Release'])
        self.assertEqual(status, 'ready')
        self.assertTrue(any(str(arg).endswith('prepare-release-profiles.py') for arg in calls[0]))
        build = next(command for command in calls if 'pnpm' in command)
        for value in ['chrome_pgo_phase:2', 'use_thin_lto:true',
                      'v8_enable_builtins_optimization:true',
                      'pgo_data_path://browser.profdata',
                      'v8_builtins_profiling_log_file://x64.profile']:
            self.assertIn(value, build)
        self.assertIn('--list', calls[-1])

    def test_release_profile_failure_prevents_compilation(self):
        status, calls = self.run_build(['--configuration', 'Release'], fail_call=1)
        self.assertEqual(status, 'failed')
        self.assertFalse(any('pnpm' in command for command in calls))

    def test_release_cannot_be_ready_if_pgo_was_disabled(self):
        status, _ = self.run_build(['--configuration', 'Release'], bad_optimizations=True)
        self.assertEqual(status, 'failed')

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
