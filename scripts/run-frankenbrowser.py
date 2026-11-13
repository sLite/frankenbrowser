#!/usr/bin/env python3
"""Launch the development browser with isolated workspaces and its own profile."""

import argparse
import os
from pathlib import Path
import re
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', default='prototype', help='Development profile name')
    parser.add_argument('browser_args', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if not re.fullmatch(r'[A-Za-z0-9_-]+', args.profile):
        parser.error('--profile must contain only letters, digits, underscores or hyphens')
    root = Path(__file__).resolve().parents[1]
    executable = root / 'brave/src/out/frankenbrowser/frankenbrowser'
    if not executable.is_file():
        raise SystemExit('Browser is not built yet. Run python3 build/linux/build-browser.py first.')
    profile = root / 'profiles' / args.profile
    profile.mkdir(parents=True, exist_ok=True)
    extra = args.browser_args
    if extra[:1] == ['--']:
        extra = extra[1:]
    environment = os.environ.copy()
    environment.pop('APPIMAGE', None)
    environment.pop('APPDIR', None)
    return subprocess.call([str(executable), f'--user-data-dir={profile}',
                            '--enable-features=FrankenbrowserWorkspaces',
                            '--no-first-run', '--no-default-browser-check',
                            *extra], env=environment)


if __name__ == '__main__':
    raise SystemExit(main())
