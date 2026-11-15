#!/usr/bin/env python3
"""Check download integrity and rejection of mismatched optimization profiles."""

import base64
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / 'build/linux/prepare-release-profiles.py'
spec = importlib.util.spec_from_file_location('release_profiles', SCRIPT)
profiles = importlib.util.module_from_spec(spec)
spec.loader.exec_module(profiles)


class Response(io.BytesIO):
    def __init__(self, data, headers=None):
        super().__init__(data)
        self.headers = headers or {}


class DownloadTest(unittest.TestCase):
    def test_incomplete_download_is_not_cached(self):
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / 'profile'
            with patch.object(profiles.urllib.request, 'urlopen',
                              return_value=Response(b'partial', {'Content-Length': '100'})):
                with self.assertRaisesRegex(ValueError, 'Incomplete'):
                    profiles.download('https://example.invalid/profile', destination)
            self.assertFalse(destination.exists())

    def test_wrong_checksum_is_not_cached(self):
        checksum = base64.b64encode(hashlib.md5(b'expected', usedforsecurity=False).digest()).decode()
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / 'profile'
            with patch.object(profiles.urllib.request, 'urlopen',
                              return_value=Response(b'wrong', {'x-goog-hash': 'md5=' + checksum})):
                with self.assertRaisesRegex(ValueError, 'checksum'):
                    profiles.download('https://example.invalid/profile', destination)
            self.assertFalse(destination.exists())

    def test_cached_download_and_older_profiles_are_preserved(self):
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / 'profile'
            destination.write_bytes(b'cached')
            older = Path(temporary) / 'older-profile'
            older.write_bytes(b'older')
            with patch.object(profiles.urllib.request, 'urlopen') as request:
                profiles.download('https://example.invalid/profile', destination)
            request.assert_not_called()
            self.assertEqual(destination.read_bytes(), b'cached')
            self.assertEqual(older.read_bytes(), b'older')


class PinnedProfilesTest(unittest.TestCase):
    def prepare(self, *, metadata_revision='b' * 40):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            src = root / 'brave/src'
            (src / 'chrome/build').mkdir(parents=True)
            (src / 'v8/include').mkdir(parents=True)
            (root / 'sources.lock.json').write_text(json.dumps({
                'engine_dependencies': {'chromium': {'revision': 'c' * 40}}}))
            (src / 'DEPS').write_text("'v8_revision': '" + 'b' * 40 + "',")
            (src / 'chrome/build/linux.pgo.txt').write_text('pinned.profdata')
            (src / 'v8/include/v8-version.h').write_text(
                '#define V8_MAJOR_VERSION 15\n#define V8_MINOR_VERSION 8\n'
                '#define V8_BUILD_NUMBER 62\n#define V8_PATCH_LEVEL 31\n')
            metadata = json.dumps({'version': '15.8.62.31', 'revision': metadata_revision,
                                   'profile': ['x64']}).encode()

            def request(url, **kwargs):
                return Response(metadata if url.endswith('meta.json') else b'profile data')

            with patch.object(profiles, 'source_revision', side_effect=['c' * 40, 'b' * 40]), \
                    patch.object(profiles.subprocess, 'run'), \
                    patch.object(profiles.urllib.request, 'urlopen', side_effect=request) as network:
                result = profiles.prepare(root)
            return result, [call.args[0] for call in network.call_args_list]

    def test_profiles_are_selected_from_pinned_state(self):
        result, requests = self.prepare()
        self.assertEqual(result['v8']['revision'], 'b' * 40)
        self.assertTrue(result['browser']['gn_path'].endswith('/pinned.profdata'))
        self.assertTrue(result['v8']['gn_path'].endswith('/15.8.62.31/x64.profile'))
        self.assertEqual(len(requests), 3)

    def test_v8_revision_mismatch_stops_preparation(self):
        with self.assertRaisesRegex(ValueError, 'V8 PGO metadata'):
            self.prepare(metadata_revision='a' * 40)


if __name__ == '__main__':
    unittest.main()
