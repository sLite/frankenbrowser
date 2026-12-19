#!/usr/bin/env python3
"""Check the channel and tag rules against offline release metadata."""

import importlib.util
from pathlib import Path
import unittest


SCRIPT = Path(__file__).with_name('check-stable-release.py')
spec = importlib.util.spec_from_file_location('stable', SCRIPT)
stable = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stable)


class StableReleaseTest(unittest.TestCase):
    release = {'name': 'Release v1.101.67 (Chromium 159.0.8154.113) ',
               'tag_name': 'v1.101.67', 'draft': False, 'prerelease': False,
               'published_at': '2026-12-18T07:25:15Z'}

    def test_stable_desktop(self):
        self.assertEqual(stable.check_release(self.release),
                         {'tag': 'v1.101.67', 'chromium': '159.0.8154.113'})

    def test_reject_other_channels_even_when_not_flagged_as_prereleases(self):
        for channel in ['Nightly', 'Beta', 'Release Candidate', 'Android']:
            with self.subTest(channel=channel), self.assertRaises(ValueError):
                name = self.release['name'].replace('Release', channel)
                stable.check_release(dict(self.release, name=name))

    def test_reject_unpublished_mismatched_and_incomplete_metadata(self):
        for override in [{'prerelease': True}, {'draft': True}, {'published_at': None},
                         {'tag_name': 'v1.102.72'}, {'prerelease': None}, {'name': None}]:
            with self.subTest(override=override), self.assertRaises(ValueError):
                stable.check_release(self.release | override)
        with self.assertRaises(ValueError):
            stable.check_release({'message': 'API rate limit exceeded'})


if __name__ == '__main__':
    unittest.main()
