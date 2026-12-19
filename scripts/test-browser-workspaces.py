#!/usr/bin/env python3
"""Run the focused workspace suites from the component browser build."""

import argparse
import os
from pathlib import Path
import re
import shlex
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--suite', choices=['browser', 'service', 'containers', 'all'],
                        default='all')
    parser.add_argument('--build-dir', default='frankenbrowser')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    if not re.fullmatch(r'[A-Za-z0-9_-]+', args.build_dir):
        parser.error('--build-dir must be a simple directory name')
    output = root / 'brave/src/out' / args.build_dir
    targets = {'browser': ['workspace_browser_tests'],
               'service': ['workspace_service_tests'],
               'containers': ['workspace_container_tests'],
               'all': ['workspace_service_tests', 'workspace_container_tests',
                       'workspace_browser_tests']}[args.suite]
    missing = [target for target in targets if not (output / target).is_file()]
    if missing:
        raise SystemExit('Build the test executables first:\n'
                         'python3 build/linux/build-browser.py --target brave,'
                         + ','.join(targets))
    artifacts = root / 'artifacts/tests' / args.build_dir
    attempt = os.environ.get('FRANKEN_TEST_ATTEMPT')
    if attempt:
        if not re.fullmatch(r'[0-9a-f]{16}', attempt):
            parser.error('Invalid test attempt ID')
        artifacts = artifacts / attempt
    artifacts.mkdir(parents=True, exist_ok=not attempt)
    commands = []
    for target in targets:
        command = [str(output / target), '--test-launcher-jobs=1',
                   '--test-launcher-summary-output=' +
                   str(artifacts / (target + '-summary.json'))]
        if target == 'workspace_browser_tests':
            command = ['xvfb-run', '-a', *command,
                       '--gtest_filter=WorkspaceBrowserTest.*:'
                       'KeylessServicesBrowserTest.*:KeyboardShortcutsBrowserTest.*:'
                       'DefaultBrowserBrowserTest.*',
                       '--test-launcher-batch-limit=1', '--ozone-platform=x11']
        commands.append(shlex.join(command))
    private_files = []
    if (root / 'publish.env').exists():
        private_files = ['-v', f'/dev/null:{root / "publish.env"}:ro']
    subprocess.run(['podman', 'run', '--rm', '--init', '--userns=keep-id',
                    '--security-opt=label=disable', '--shm-size=1g',
                    '-v', f'{root}:{root}', *private_files, '-w', str(root / 'brave/src'),
                    'localhost/frankenbrowser-build:ubuntu24.04',
                    'bash', '-c', 'set -e\n' + '\n'.join(commands)], check=True)


if __name__ == '__main__':
    main()
