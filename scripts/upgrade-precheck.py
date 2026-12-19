#!/usr/bin/env python3
"""Defer a scheduled upstream upgrade while the working checkout is busy."""

import argparse
import os
from pathlib import Path
import subprocess
import sys


BUILD_SCRIPTS = {
    'build-browser.py', 'run-workspace-tests.py', 'test-browser-workspaces.py',
    'verify-after-current-build.py', 'sync.ts', 'autoninja.py',
    'autoninja', 'ninja', 'siso',
    'build-rpm.py', 'publish-rpm.py', 'release.py', 'release_worker.py',
}


def run(command, cwd):
    return subprocess.run(command, cwd=cwd, capture_output=True, text=True,
                          timeout=15, check=False)


def check_checkout(path, label):
    result = run(['git', 'status', '--porcelain', '--untracked-files=normal'], path)
    if result.returncode:
        return f'{label}: cannot read Git state'
    if result.stdout.strip():
        return f'{label}: local changes need to be preserved'
    for name in ['rebase-merge', 'rebase-apply', 'MERGE_HEAD', 'CHERRY_PICK_HEAD',
                 'BISECT_LOG', 'index.lock']:
        result = run(['git', 'rev-parse', '--git-path', name], path)
        if result.returncode:
            return f'{label}: cannot inspect in-progress Git operations'
        operation = Path(result.stdout.strip())
        if not operation.is_absolute():
            operation = path / operation
        if operation.exists():
            return f'{label}: a Git operation is in progress'
    return None


def active_build(root):
    # The named build container covers builds in the separate maintenance tree too.
    result = run(['podman', 'ps', '--format', '{{.Names}}'], root)
    if result.returncode:
        return 'cannot verify Podman build state'
    if 'frankenbrowser-build' in result.stdout.splitlines():
        return 'a Frankenbrowser build container is running'
    # Also catch sync, tests and the one-shot continuation waiting for a build.
    # Inspect only this user's processes and never print their command lines.
    for entry in Path('/proc').iterdir():
        if not entry.name.isdigit() or int(entry.name) == os.getpid():
            continue
        try:
            if entry.stat().st_uid != os.getuid():
                continue
            cwd = (entry / 'cwd').resolve(strict=True)
            arguments = (entry / 'cmdline').read_bytes().split(b'\0')
            if not cwd.is_relative_to(root):
                continue
            names = {Path(os.fsdecode(arg)).name for arg in arguments if arg}
            if names & BUILD_SCRIPTS:
                return 'a source sync, build, test or validation continuation is active'
        except (OSError, ValueError):
            # Processes can exit between the directory listing and these reads.
            continue
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path,
                        default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    root = args.root.resolve()
    try:
        checkouts = [(root, 'project')]
        # A root-only checkout can discover updates before downloading Brave.
        brave = root / 'brave'
        if brave.exists() or brave.is_symlink():
            checkouts.append((brave / 'src/brave', 'Brave fork'))
        for path, label in checkouts:
            if not (path / '.git').exists():
                raise RuntimeError(f'{label}: checkout is missing or incomplete')
            reason = check_checkout(path, label)
            if reason:
                raise RuntimeError(reason)
        reason = active_build(root)
        if reason:
            raise RuntimeError(reason)
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
        print(f'Upgrade deferred: {error}')
        return 1
    print('Upgrade precheck passed; the agent must recheck before mutation.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
