#!/usr/bin/env python3
"""Launch Frankenbrowser with isolated workspaces and its own user data directory."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    location = parser.add_mutually_exclusive_group()
    location.add_argument('--profile', help='Separate test profile under this checkout\'s profiles/ directory')
    location.add_argument('--user-data-dir', help='Custom browser data directory (default: $XDG_CONFIG_HOME/frankenbrowser or ~/.config/frankenbrowser)')
    parser.add_argument('--print-user-data-dir', action='store_true',
                        help='Print the selected data directory without launching or creating it')
    parser.add_argument('browser_args', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.profile is not None and not re.fullmatch(r'[A-Za-z0-9_-]+', args.profile):
        parser.error('--profile must contain only letters, digits, underscores or hyphens')
    if args.user_data_dir is not None and not args.user_data_dir.strip():
        parser.error('--user-data-dir must not be empty')
    root = Path(__file__).resolve().parents[1]
    environment = os.environ.copy()
    if args.profile is not None:
        profile = root / 'profiles' / args.profile
    elif args.user_data_dir is not None:
        profile = Path(args.user_data_dir).expanduser().resolve()
    else:
        config_dir = Path(environment.get('XDG_CONFIG_HOME') or '')
        if not config_dir.is_absolute():
            config_dir = Path.home() / '.config'
        profile = config_dir / 'frankenbrowser'
    extra = args.browser_args
    if extra[:1] == ['--']:
        extra = extra[1:]
    if any(arg == '--user-data-dir' or arg.startswith('--user-data-dir=') for arg in extra):
        parser.error('put --user-data-dir before -- to select the browser data directory')
    if args.print_user_data_dir:
        print(profile)
        return 0
    state = root / 'artifacts/builds/frankenbrowser/status.json'
    if state.exists():
        try:
            status = json.loads(state.read_text())['status']
        except (OSError, ValueError, KeyError, TypeError):
            status = 'unknown'
        if status != 'ready':
            raise SystemExit(
                f'Browser build is not ready ({status}). Wait for the build to finish '
                'successfully, or rerun python3 build/linux/build-browser.py --verify.')
    executable = root / 'brave/src/out/frankenbrowser/frankenbrowser'
    if not executable.is_file():
        raise SystemExit('Browser is not built yet. Run python3 build/linux/build-browser.py first.')
    profile.mkdir(mode=0o700, parents=True, exist_ok=True)
    environment.pop('APPIMAGE', None)
    environment.pop('APPDIR', None)
    return subprocess.call([str(executable), f'--user-data-dir={profile}',
                            '--enable-features=FrankenbrowserWorkspaces',
                            '--no-first-run', '--no-default-browser-check',
                            *extra], env=environment)


if __name__ == '__main__':
    raise SystemExit(main())
