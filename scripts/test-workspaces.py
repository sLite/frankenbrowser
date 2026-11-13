#!/usr/bin/env python3
"""Compile and run the production workspace policy without a Chromium build."""

import argparse
from pathlib import Path
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiler', default='g++')
    parser.add_argument('--sanitize', action='store_true')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    source_root = root / 'brave/src'
    component = source_root / 'brave/components/frankenbrowser/workspaces'
    output = root / 'artifacts/workspace_model_tests'
    if args.sanitize:
        output = output.with_name('workspace_model_tests_sanitized')
    output.parent.mkdir(exist_ok=True)
    command = [args.compiler, '-std=c++20', '-Wall', '-Wextra', '-Werror',
               '-pedantic', '-I', str(source_root)]
    if args.sanitize:
        command += ['-fsanitize=address,undefined', '-fno-omit-frame-pointer', '-g']
    command += [str(component / 'workspace_model.cc'),
                str(component / 'workspace_model_test.cc'), '-o', str(output)]
    subprocess.run(command, check=True)
    subprocess.run([str(output)], check=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
