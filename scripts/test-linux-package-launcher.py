#!/usr/bin/env python3
"""Check the real installer layout and execute its rendered Linux launcher."""

import argparse
import contextlib
import io
import importlib.util
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
import warnings


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'brave/src'
CORE = SRC / 'brave'
sys.path.insert(0, str(CORE / 'script'))
spec = importlib.util.spec_from_file_location(
    'franken_package_installer', SRC / 'chrome/installer/linux/common/installer.py')
installer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = installer
spec.loader.exec_module(installer)
WRAPPER = CORE / 'chromium_src/chrome/installer/linux/common/wrapper'


class PackageLauncherTest(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory(prefix='franken-package-launcher-')
        self.addCleanup(self.scratch.cleanup)
        self.directory = Path(self.scratch.name)
        output = self.directory / 'output'
        common = output / 'installer/common'
        common.mkdir(parents=True)
        shutil.copyfile(CORE / 'chromium_src/chrome/installer/linux/common/'
                        'brave-browser/chromium-browser.info', common / 'chromium-browser.info')
        theme = output / 'installer/theme'
        theme.mkdir()
        shutil.copyfile(CORE / 'app/theme/brave/BRANDING', theme / 'BRANDING')
        (output / 'installer/version.txt').write_text('MAJOR=158\nMINOR=1\nBUILD=102\nPATCH=8\n')
        self.output = output
        self.environment = os.environ.copy()
        self.environment['XDG_DATA_HOME'] = str(self.directory / 'xdg data')

    def config(self, channel, rpm_release=1):
        arguments = argparse.Namespace(
            branding='chromium', channel=channel, arch='amd64', target_os='linux',
            build_time='1700000000', official=False, use_static_angle='false',
            frankenbrowser_rpm_release=rpm_release)
        # Upstream's tiny metadata parser relies on file-object cleanup.
        with warnings.catch_warnings():
            warnings.filterwarnings('ignore', category=ResourceWarning,
                                    module=installer.__name__)
            return installer.InstallerConfig.from_args(
                arguments, self.output, installer.PackageFormat.RPM)

    def rendered_wrapper(self):
        config = self.config('stable')
        artifact = next(a for a in config.get_desktop_integration_artifacts()
                        if str(a.src) == 'installer/common/wrapper')
        path = self.directory / str(artifact.dst)
        installer.process_template(WRAPPER, path, config.get_template_context())
        path.chmod(artifact.mode)
        return path

    def launch(self, *arguments, exit_code=0):
        wrapper = self.rendered_wrapper()
        binary = self.directory / 'frankenbrowser'
        binary.write_text('#!/bin/bash\nprintf "%s\\0" "$@"\n'
                          f'exit {exit_code}\n')
        binary.chmod(0o755)
        result = subprocess.run([str(wrapper), *arguments], env=self.environment,
                                capture_output=True, timeout=10)
        return result, result.stdout.decode().rstrip('\0').split('\0')

    def test_stable_and_nonstable_files_do_not_overwrite_native_binary(self):
        for channel in ['stable', 'beta', 'dev', 'nightly']:
            with self.subTest(channel=channel):
                config = self.config(channel)
                artifacts = (config.get_binary_artifacts() +
                             config.get_desktop_integration_artifacts())
                destinations = [(a.dst_base, str(a.dst)) for a in artifacts]
                self.assertEqual(len(destinations), len(set(destinations)))
                self.assertEqual(sum(p == ('install_dir', 'frankenbrowser')
                                     for p in destinations), 1)

    def test_rpm_release_reaches_real_spec_and_package_configuration(self):
        config = self.config('stable', rpm_release=2)
        self.assertEqual(config.package_release, '2')
        self.assertEqual(config.version, '1.102.8')
        spec = self.directory / 'package.spec'
        installer.process_template(SRC / 'chrome/installer/linux/rpm/chrome.spec.template',
                                   spec, config.get_template_context())
        self.assertRegex(spec.read_text(), r'(?m)^Release\s*:\s*2$')

    def test_rpm_release_parser_rejects_invalid_versions(self):
        parser = installer.parse_common_args()
        arguments = ['-a', 'amd64', '-b', '1700000000', '-c', 'stable',
                     '-d', 'chromium', '-o', str(self.output), '-t', 'linux']
        parsed = parser.parse_args([*arguments, '--frankenbrowser-rpm-release', '2'])
        self.assertEqual(parsed.frankenbrowser_rpm_release, 2)
        for release in ['0', '-1', '1.2', '2/../1']:
            with self.subTest(release=release), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    parser.parse_args([*arguments, '--frankenbrowser-rpm-release', release])

    def test_native_command_symlink_points_at_separate_wrapper(self):
        for channel in ['stable', 'dev']:
            with self.subTest(channel=channel):
                config = self.config(channel)
                name = 'frankenbrowser-' + channel
                self.assertEqual(config.usr_bin_symlink_name, name)
                self.assertNotEqual(config.package_orig, name)
                self.assertEqual(config.desktop_exec, '/usr/bin/' + name)
                link = next(a for a in config.get_desktop_integration_artifacts()
                            if str(a.dst) == 'usr/bin/' + name)
                self.assertEqual(link.symlink_target,
                                 config.info_vars['INSTALLDIR'] + '/frankenbrowser-wrapper')

    @unittest.skipUnless(shutil.which('xdg-icon-resource'), 'xdg-utils is required')
    def test_rendered_icon_install_accepts_the_package_name(self):
        config = self.config('stable')
        directory = self.directory / 'app'
        directory.mkdir()
        logo = CORE / 'app/theme/default_100_percent/brave/linux/product_logo_16.png'
        shutil.copyfile(logo, directory / logo.name)
        context = config.get_template_context()
        context.update(INSTALLDIR=str(directory), logo_resources_png=logo.name)
        rendered = self.directory / 'postinst'
        installer.process_template(SRC / 'chrome/installer/linux/common/postinst.include',
                                   rendered, context)
        # Execute only icon registration, never host desktop/default-app setup.
        block = re.match(r'(?s)\A# Add icons .*?\ndone\n', rendered.read_text())
        self.assertIsNotNone(block)
        script = self.directory / 'icons.sh'
        script.write_text(block.group())
        tools = self.directory / 'bin'
        tools.mkdir()
        command = tools / 'xdg-icon-resource'
        command.write_text('#!/bin/sh\nexec ' +
                           shlex.quote(shutil.which('xdg-icon-resource')) +
                           ' "$@" --mode user --noupdate\n')
        command.chmod(0o755)
        environment = self.environment | {'PATH': str(tools) + os.pathsep + os.environ['PATH']}
        result = subprocess.run(['bash', str(script)], env=environment,
                                capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        icon = Path(environment['XDG_DATA_HOME']) / 'icons/hicolor/16x16/apps/frankenbrowser.png'
        self.assertEqual(icon.read_bytes(), logo.read_bytes())

    def test_default_launcher_enables_workspaces_without_python(self):
        result, arguments = self.launch('https://example.invalid/a path')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(arguments, ['--enable-features=FrankenbrowserWorkspaces',
                                     'https://example.invalid/a path'])

    def test_caller_features_are_merged(self):
        result, arguments = self.launch('--enable-features=First',
                                        '--enable-features=Second:param/value')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(arguments,
                         ['--enable-features=FrankenbrowserWorkspaces,First,Second:param/value'])

    def test_custom_directory_and_disable_switch_are_preserved(self):
        _, arguments = self.launch('--user-data-dir=/tmp/custom data',
                                   '--disable-features=FrankenbrowserWorkspaces')
        self.assertIn('--user-data-dir=/tmp/custom data', arguments)
        self.assertIn('--disable-features=FrankenbrowserWorkspaces', arguments)

    def test_literal_arguments_after_terminator_are_not_rewritten(self):
        _, arguments = self.launch('--', '--enable-features=literal')
        self.assertEqual(arguments, ['--enable-features=FrankenbrowserWorkspaces',
                                     '--', '--enable-features=literal'])

    def test_native_exit_status_is_propagated(self):
        result, _ = self.launch(exit_code=37)
        self.assertEqual(result.returncode, 37)


if __name__ == '__main__':
    unittest.main()
