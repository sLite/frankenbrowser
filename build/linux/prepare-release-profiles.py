#!/usr/bin/env python3
"""Fetch the pinned Linux browser and V8 PGO data without pruning old profiles."""

import argparse
import base64
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import urllib.request


STORAGE = 'https://storage.googleapis.com/'


def download(url, destination):
    if destination.is_file() and destination.stat().st_size:
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    print(f'Downloading {destination.name}', file=sys.stderr, flush=True)
    temporary = None
    try:
        with urllib.request.urlopen(url, timeout=120) as response, \
                tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as stream:
            temporary = Path(stream.name)
            digest = hashlib.md5(usedforsecurity=False)
            size = 0
            while chunk := response.read(1024 * 1024):
                stream.write(chunk)
                digest.update(chunk)
                size += len(chunk)
            expected_size = response.headers.get('Content-Length')
            if not size or (expected_size and size != int(expected_size)):
                raise ValueError(f'Incomplete profile download: {destination.name}')
            hashes = dict(part.strip().split('=', 1) for part in
                          response.headers.get('x-goog-hash', '').split(',') if '=' in part)
            if 'md5' in hashes and base64.b64encode(digest.digest()).decode() != hashes['md5']:
                raise ValueError(f'Profile checksum mismatch: {destination.name}')
        os.replace(temporary, destination)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def sha256(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def source_revision(path):
    return subprocess.check_output(['git', '-C', str(path), 'rev-parse', 'HEAD'],
                                   text=True).strip()


def prepare(root):
    src = root / 'brave/src'
    lock = json.loads((root / 'sources.lock.json').read_text())
    if source_revision(src) != lock['engine_dependencies']['chromium']['revision']:
        raise ValueError('Chromium checkout does not match sources.lock.json.')
    deps = (src / 'DEPS').read_text()
    revision = re.search(r"'v8_revision':\s*'([0-9a-f]{40})'", deps).group(1)
    if source_revision(src / 'v8') != revision:
        raise ValueError('V8 checkout does not match the pinned Chromium DEPS.')
    version_header = (src / 'v8/include/v8-version.h').read_text()
    version = '.'.join(re.search(rf'#define V8_{part}\s+(\d+)', version_header).group(1)
                       for part in ['MAJOR_VERSION', 'MINOR_VERSION', 'BUILD_NUMBER', 'PATCH_LEVEL'])
    profile_name = (src / 'chrome/build/linux.pgo.txt').read_text().strip()
    if Path(profile_name).name != profile_name or not profile_name.endswith('.profdata'):
        raise ValueError('Invalid pinned Linux PGO profile name.')
    browser = src / 'chrome/build/pgo_profiles' / profile_name
    # Each V8 version retains its own profiles; an upgrade never removes old data.
    v8_folder = src / 'v8/tools/builtins-pgo/profiles/versions' / version
    cache = root / 'artifacts/optimization-profiles'
    cache.mkdir(parents=True, exist_ok=True)
    with (cache / 'prepare.lock').open('a') as guard:
        fcntl.flock(guard, fcntl.LOCK_EX)
        download(STORAGE + 'chromium-optimization-profiles/pgo_profiles/' + profile_name,
                 browser)
        subprocess.run([str(src / 'third_party/llvm-build/Release+Asserts/bin/llvm-profdata'),
                        'show', str(browser)], check=True, stdout=subprocess.DEVNULL)
        base = STORAGE + 'chromium-v8-builtins-pgo/by-version/' + version + '/'
        metadata = v8_folder / 'meta.json'
        download(base + 'meta.json', metadata)
        meta = json.loads(metadata.read_text())
        if meta.get('version') != version or meta.get('revision') != revision:
            raise ValueError('V8 PGO metadata does not match the pinned V8 version and revision.')
        if 'x64' not in meta.get('profile', []):
            raise ValueError('The pinned V8 profiles do not support Linux x64.')
        v8_profile = v8_folder / 'x64.profile'
        download(base + 'x64.profile', v8_profile)
        report = {
            'chromium_revision': lock['engine_dependencies']['chromium']['revision'],
            'browser': {'gn_path': '//' + str(browser.relative_to(src)),
                        'sha256': sha256(browser), 'bytes': browser.stat().st_size},
            'v8': {'version': version, 'revision': revision,
                   'gn_path': '//' + str(v8_profile.relative_to(src)),
                   'sha256': sha256(v8_profile), 'bytes': v8_profile.stat().st_size},
        }
        (cache / 'linux-x64.json').write_text(json.dumps(report, indent=2) + '\n')
        return report


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(json.dumps(prepare(Path(__file__).resolve().parents[2])))
    return 0


if __name__ == '__main__':
    sys.exit(main())
