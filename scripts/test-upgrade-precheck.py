#!/usr/bin/env python3
"""Exercise scheduled-upgrade admission without touching the real checkouts."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


PRECHECK = Path(__file__).with_name('upgrade-precheck.py').resolve()


class UpgradePrecheckTest(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory(prefix='franken-upgrade-check-')
        self.addCleanup(self.scratch.cleanup)
        self.directory = Path(self.scratch.name)
        self.root = self.directory / 'project'
        self.core = self.root / 'brave/src/brave'
        self.core.mkdir(parents=True)
        self.git(self.root, 'init', '--quiet')
        self.git(self.core, 'init', '--quiet')
        (self.root / '.gitignore').write_text('/brave/\n')
        self.git(self.root, 'add', '.gitignore')
        self.git(self.root, '-c', 'user.name=Precheck Test',
                 '-c', 'user.email=precheck@example.invalid',
                 'commit', '--quiet', '-m', 'Fixture')
        binaries = self.directory / 'bin'
        binaries.mkdir()
        podman = binaries / 'podman'
        podman.write_text('#!/usr/bin/env python3\n'
                          'import os,sys\n'
                          'print(os.environ.get("TEST_CONTAINERS", ""))\n'
                          'sys.exit(int(os.environ.get("TEST_PODMAN_EXIT", "0")))\n')
        podman.chmod(0o755)
        self.environment = dict(os.environ,
                                PATH=str(binaries) + os.pathsep + os.environ['PATH'])

    @staticmethod
    def git(directory, *arguments):
        subprocess.run(['git', *arguments], cwd=directory, check=True,
                       capture_output=True, timeout=10)

    def check(self):
        return subprocess.run([sys.executable, str(PRECHECK), '--root', str(self.root)],
                              env=self.environment, text=True, capture_output=True,
                              timeout=20)

    def test_clean_idle_checkout_is_admitted(self):
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_root_only_checkout_can_discover_updates(self):
        self.core.parents[1].rename(self.directory / 'unused')
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_partial_source_tree_cannot_fall_back_to_parent_repository(self):
        self.core.rename(self.directory / 'unused')
        self.core.mkdir()
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn('Brave fork: checkout is missing or incomplete', result.stdout)

    def test_root_edits_are_preserved(self):
        (self.root / 'uncommitted.txt').write_text('Keep this work')
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn('project: local changes', result.stdout)
        self.assertEqual((self.root / 'uncommitted.txt').read_text(), 'Keep this work')

    def test_nested_fork_edits_are_preserved(self):
        (self.core / 'uncommitted.cc').write_text('Keep nested work')
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn('Brave fork: local changes', result.stdout)

    def test_running_build_container_defers(self):
        self.environment['TEST_CONTAINERS'] = 'frankenbrowser-build'
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn('build container is running', result.stdout)

    def test_unknown_container_state_defers(self):
        self.environment['TEST_PODMAN_EXIT'] = '125'
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn('cannot verify Podman', result.stdout)

    def test_unfinished_git_operation_defers(self):
        (self.core / '.git/index.lock').touch()
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn('Git operation is in progress', result.stdout)

    def test_waiting_validation_process_defers(self):
        pending = self.core / 'verify-after-current-build.py'
        pending.write_text('import time\ntime.sleep(60)\n')
        # Make the fixture script tracked so Git cleanliness is not the gate.
        self.git(self.core, 'add', pending.name)
        self.git(self.core, '-c', 'user.name=Precheck Test',
                 '-c', 'user.email=precheck@example.invalid',
                 'commit', '--quiet', '-m', 'Pending validation fixture')
        process = subprocess.Popen([sys.executable, str(pending)], cwd=self.root)
        try:
            result = self.check()
            self.assertEqual(result.returncode, 1)
            self.assertIn('validation continuation is active', result.stdout)
            self.assertIsNone(process.poll())
        finally:
            process.terminate()
            process.wait(timeout=5)


if __name__ == '__main__':
    unittest.main()
