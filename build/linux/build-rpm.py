#!/usr/bin/env python3
"""Build and test a non-component Frankenbrowser, then create its RPM."""

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--jobs', type=int, default=6)
    parser.add_argument('--build-dir', help='Output directory name; defaults to frankenbrowser-rpm-release')
    parser.add_argument('--configuration', choices=['Static', 'Release'], default='Release')
    parser.add_argument('--rpm-release', type=int, default=1,
                        help='RPM release number; increment for fork changes at the same Brave version')
    parser.add_argument('--build-image', action='store_true')
    parser.add_argument('--full-brave-features', action='store_true')
    args = parser.parse_args()
    args.build_dir = args.build_dir or ('frankenbrowser-rpm-release'
                                       if args.configuration == 'Release' else 'frankenbrowser-rpm')
    if args.jobs < 1 or not re.fullmatch(r'[A-Za-z0-9_-]+', args.build_dir):
        parser.error('positive jobs and a simple build directory name are required')
    if args.rpm_release < 1:
        parser.error('--rpm-release must be positive')
    if args.build_dir == 'frankenbrowser':
        parser.error('use a separate output directory to retain the current component build')
    root = Path(__file__).resolve().parents[2]
    active = subprocess.check_output(['podman', 'ps', '--format', '{{.Names}}'], text=True)
    if 'frankenbrowser-build' in active.splitlines():
        raise SystemExit('A browser build is active; wait for it and its validation continuation.')
    core = root / 'brave/src/brave'
    subprocess.run([sys.executable, str(root / 'scripts/test-linux-package-launcher.py')],
                   cwd=root, check=True)
    version = json.loads((core / 'package.json').read_text())['version']
    # The bootstrap can leave a development PATCH=0 in the derived version file.
    # Use Brave's own generator so the package and its source lock agree.
    versioner = core / 'build/util/version.py'
    version_file = root / 'brave/src/chrome/VERSION'
    subprocess.run([sys.executable, str(versioner), 'update', str(version_file),
                    '--brave-version', version], check=True)
    subprocess.run([sys.executable, str(versioner), 'gen', str(version_file)], check=True)
    builder = root / 'build/linux/build-browser.py'
    common = [sys.executable, str(builder), '--configuration', args.configuration,
              '--build-dir', args.build_dir, '--jobs', str(args.jobs), '--channel', 'release',
              '--rpm-release', str(args.rpm_release)]
    if args.full_brave_features:
        common.append('--full-brave-features')
    image = ['--build-image'] if args.build_image else []
    if version == '1.101.67':
        # Ads Internals imports these JS modules without declaring the GN dependency.
        bindings = ('brave/components/services/bat_ads/public/interfaces:interfaces_js,'
                    'mojo/public/js:bindings_module')
        subprocess.run([*common, *image, '--target', bindings], cwd=root, check=True)
        image = []
    subprocess.run([*common, *image, '--verify'], cwd=root, check=True)
    subprocess.run([*common, '--target', '//chrome/installer/linux:stable_rpm'],
                   cwd=root, check=True)
    output = root / 'brave/src/out' / args.build_dir
    packages = sorted(output.glob(f'frankenbrowser-{version}-{args.rpm_release}.*.rpm'))
    if not packages:
        raise SystemExit('The RPM target returned without a Frankenbrowser RPM.')
    for package in packages:
        metadata = subprocess.check_output(
            ['rpm', '-qp', '--qf', '%{NAME}\n%{VERSION}\n%{RELEASE}\n', str(package)], text=True)
        if metadata.splitlines() != ['frankenbrowser', version, str(args.rpm_release)]:
            raise SystemExit('The generated RPM has an unexpected package identity or version.')
        print(package)
    print('Browser tests and RPM identity checks passed.')


if __name__ == '__main__':
    main()
