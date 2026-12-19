#!/usr/bin/env python3
"""Exercise the release controller with isolated Git fixtures, no real server or registry."""

from contextlib import nullcontext
import json
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import release
import release_common as common
import release_evidence as evidence
import release_server as remote
import release_source as source
import release_worker as worker


ID = '20261219T153000Z-00000000'
OPTIONS = {'update': None, 'release': 1, 'jobs': 6, 'local': False}


class ReleaseTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.run_dir = self.root / ID
        self.work = self.run_dir / 'work'
        self.run_dir.mkdir()
        source.snapshot(release.ROOT, self.run_dir, OPTIONS)
        self.plan = common.read(self.run_dir / 'plan.json')
        source.prepare(self.run_dir, self.plan)
        self.digest = common.sha(self.work / 'job.json')
        self.job, self.lock = worker.verify_inputs(self.work, self.digest)
        self.server = remote.Server(self.run_dir)

    def test_discovery_rejects_a_moved_tag(self):
        version = self.lock['brave_version']
        tag = 'v' + version
        chrome = self.lock['engine_dependencies']['chromium']
        record = {'tag_name': tag, 'name': f"Release {tag} (Chromium {chrome['version']})",
                  'published_at': '2026-12-19', 'draft': False, 'prerelease': False}
        package = {'version': version, 'config': {'projects': {'chrome': {'tag': chrome['version']}}}}
        with patch.object(source, 'fetch', side_effect=[
                json.dumps(record), json.dumps({'commit': chrome['revision']}), json.dumps(package)]), \
                patch.object(subprocess, 'check_output', return_value='f' * 40 + ' refs/tags/' + tag):
            with self.assertRaisesRegex(ValueError, 'changed at the same version'):
                source.discover(self.lock)

    def test_remote_start_uses_transient_unprivileged_service(self):
        with patch.object(remote, 'ssh') as ssh:
            self.server.start()
        command = ssh.call_args.args[0]
        self.assertIn('/usr/bin/systemd-run', command)
        self.assertIn('--unit=frankenbrowser-' + ID, command)
        self.assertIn('--uid=daniel', command)
        self.assertIn('--collect', command)
        self.assertNotIn('--wait', command)
        self.assertEqual(command[-1], self.digest)

    def test_isolated_stable_replay_export_and_promotion(self):
        upstream = self.root / 'upstream'
        upstream.mkdir()
        common.git(upstream, 'init', '-q')

        def commit(message):
            common.git(upstream, 'add', 'package.json')
            common.git(upstream, '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
                       'commit', '-qm', message)

        package = {'version': '2.0.0', 'config': {'projects': {'chrome': {'tag': '160.0.0.0'}}}}
        common.save(upstream / 'package.json', package)
        commit('base')
        common.git(upstream, 'tag', 'v2.0.0')
        revision = common.git(upstream, 'rev-parse', 'HEAD')
        common.save(upstream / 'package.json', dict(package, patched=True))
        commit('fork')
        exported = common.git(upstream, 'format-patch', '-1', '--stdout', '--no-signature')
        name = common.patches(self.lock)[0]
        self.lock['implementation']['patches'] = [name]
        common.save(self.work / common.LOCK, self.lock)
        (self.work / name).write_text(exported + '\n')
        update = dict(version='2.0.0', revision=revision, chromium='160.0.0.0', commit='a' * 40)
        candidate = self.root / 'new'
        source.snapshot(self.work, candidate, dict(OPTIONS, update=update))
        plan = common.read(candidate / 'plan.json')
        with patch.object(common, 'BRAVE', upstream.as_uri()):
            source.prepare(candidate, plan)
            new = common.read(candidate / 'work' / common.LOCK)
            rebuilt = self.root / 'rebuilt'
            common.replay(rebuilt, '2.0.0', revision, [candidate / 'work' / name])
            common.check_core(rebuilt, new)
        self.assertEqual(new['implementation']['tree'], common.git(upstream, 'rev-parse', 'HEAD^{tree}'))
        (self.work / name).write_text('intervening edit')
        with self.assertRaisesRegex(ValueError, 'Intervening'):
            source.promote(self.work, candidate, plan)
        self.assertEqual(common.read(self.work / common.LOCK), self.lock)
        (self.work / name).write_text(exported + '\n')
        source.promote(self.work, candidate, plan)
        self.assertEqual(common.read(self.work / common.LOCK), new)

    def test_archive_excludes_credentials_profiles_and_unrelated_files(self):
        (self.work / 'publish.env').write_text('fixture')
        (self.work / 'profiles').mkdir()
        (self.work / 'profiles/data').write_text('private')

        def stage(command, **kwargs):
            releases = Path('/mnt/scratch/builds/frankenbrowser/artifacts/releases')
            self.assertEqual(command[-2:], [releases / ID, releases])
            with tarfile.open(fileobj=kwargs['stdin']) as tar:
                self.assertEqual(set(tar.getnames()), {'job.json', *self.job['files']})

        with patch.object(remote, 'ssh', side_effect=stage):
            self.server.stage()

    def test_changed_input_cannot_resume(self):
        (self.work / common.patches(self.lock)[0]).write_text('different')
        with self.assertRaisesRegex(ValueError, 'input changed'):
            worker.verify_inputs(self.work, self.digest)

    def test_reject_unsafe_paths(self):
        for name in ['../bad', 'x;exec', ID + '/..', '']:
            with self.assertRaises(ValueError):
                remote.check_id(name)
        self.lock['implementation']['patches'] = ['../publish.env']
        with self.assertRaises(ValueError):
            common.patches(self.lock)

    def test_reconnect_does_not_duplicate_a_running_job(self):
        done = {'status': 'complete'}
        with patch.object(self.server, 'inspect', side_effect=[('active', {}), ('inactive', done)]), \
                patch.object(self.server, 'start') as start:
            self.assertEqual(self.server.follow(), done)
            start.assert_not_called()

    def test_stage_once_wait_and_report_failure_without_retry(self):
        with patch.object(self.server, 'inspect', side_effect=[
                ('absent', {}), ('inactive', {}), ('active', {'step': 'rpm'}),
                ('inactive', {'status': 'failed'})]), patch.object(remote.time, 'sleep'), \
                patch.object(self.server, 'stage') as stage, patch.object(self.server, 'start') as start:
            with self.assertRaisesRegex(RuntimeError, 'Build stopped'):
                self.server.follow()
            start.assert_called_once()
            stage.assert_called_once()

    def test_completed_job_never_restarts(self):
        with patch.object(self.server, 'inspect', return_value=('inactive', {'status': 'complete'})), \
                patch.object(self.server, 'start') as start:
            self.server.follow()
            start.assert_not_called()

    def test_resume_reuses_verified_component_after_rpm_failure(self):
        initial = {'digest': self.digest, 'completed': {'checkout': 'b' * 40, 'sync': 'a' * 40}}
        common.save(self.work / 'state.json', initial)
        out = self.work / 'brave/src/out' / common.RPM_DIR
        out.mkdir(parents=True)
        for name in (worker.rpm_name(self.lock, self.job), 'build-configuration.json'):
            (out / name).write_text('artifact')
        with patch.object(worker, 'exclusive', return_value=nullcontext()), \
                patch.object(worker, 'check_core'), patch.object(worker, 'verify_sources'), \
                patch.object(worker.subprocess, 'check_output', return_value=''), \
                patch.object(worker.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0)), \
                patch.object(worker, 'policy', return_value={'plain': 1, 'sanitized': 1}) as policy, \
                patch.object(worker, 'run_tests', side_effect=[{}, RuntimeError('interrupted'), {}]) as tests:
            with self.assertRaisesRegex(RuntimeError, 'interrupted'):
                worker.execute(self.work, self.digest)
            self.assertEqual(common.read(self.work / 'state.json')['status'], 'failed')
            worker.execute(self.work, self.digest)
            self.assertEqual(common.read(self.work / 'state.json')['status'], 'complete')
            self.assertEqual([call.args[-1] for call in tests.call_args_list], [False, True, True])
            policy.assert_called_once()

    def test_summaries_handle_restart_and_reject_missing_or_failed_tests(self):
        sample = {'all_tests': ['Suite.PRE_PRE_Test', 'Suite.PRE_Test', 'Suite.Test'],
                  'per_iteration_data': [{'Suite.Test': [{'status': 'SUCCESS'}]}]}
        for target in common.SUITES.values():
            path = self.root / (target + '-summary.json')
            common.save(path, sample)
        self.assertEqual(worker.summaries(self.root)['browser']['cases'], 1)
        for iteration in [{}, {'Suite.Test': [{'status': 'FAILURE'}, {'status': 'SUCCESS'}]},
                          {'Suite.Test': [{'status': 'SKIPPED'}]}]:
            common.save(path, dict(sample, per_iteration_data=[iteration]))
            with self.assertRaises(ValueError):
                worker.summaries(self.root)

    def test_skip_in_log_despite_success_in_summary(self):
        log = self.root / 'test.log'
        log.write_text('[  SKIPPED ] WorkspaceBrowserTest.SemanticTabSearchStaysInsideWorkspace (15 ms)\n'
                       '[  SKIPPED ] 1 test, listed below:\n')
        self.assertEqual(len(worker.skips(log)), 1)
        log.write_text('[  SKIPPED ] WorkspaceBrowserTest.RestartKeepsWorkspaceLogins\n')
        with self.assertRaises(ValueError):
            worker.skips(log)

    def result(self):
        suites = {name: {'cases': 2, 'sha256': 'c' * 64} for name in common.SUITES}
        stage = {'suites': suites, 'skipped': [], 'log_sha256': 'd' * 64}
        completed = {'policy': {'plain': 18, 'sanitized': 18}, 'checkout': 'b' * 40,
                     'sync': self.lock['engine_dependencies']['chromium']['revision'],
                     'component': stage, 'rpm': stage}
        return {'digest': self.digest, 'status': 'complete', 'completed': completed}

    def test_evidence_rejects_missing_stale_or_failed_checks(self):
        state = self.result()
        for bad in [dict(state, digest='f' * 64), dict(state, status='failed')]:
            with self.assertRaises(ValueError):
                evidence.check_results(bad, self.lock, self.digest)
        state['completed']['policy']['sanitized'] = 0
        with self.assertRaises(ValueError):
            evidence.check_results(state, self.lock, self.digest)
        state = self.result()
        del state['completed']['rpm']['suites']['service']
        with self.assertRaises(ValueError):
            evidence.check_results(state, self.lock, self.digest)

    def test_transfer_checksum_failure_blocks_receipt(self):
        state = dict(self.result(), files={worker.rpm_name(self.lock, self.job): 'b' * 64})
        with patch.object(self.server, 'download', side_effect=lambda n, p: p.write_bytes(b'wrong')):
            with self.assertRaisesRegex(ValueError, 'checksum mismatch'):
                evidence.collect(self.run_dir, state, self.digest, self.server)
        self.assertFalse((self.run_dir / 'result/validation.json').exists())

    def test_receipt_from_worker_and_resume_after_publication_error(self):
        package = worker.rpm_name(self.lock, self.job)
        out = self.work / 'brave/src/out' / common.RPM_DIR
        out.mkdir(parents=True)
        (out / package).write_bytes(b'rpm fixture')
        (out / 'build-configuration.json').write_text('{}')
        state = dict(self.result(), files={p.name: common.sha(p) for p in out.iterdir()})
        common.save(self.run_dir / 'worker-result.json', state)
        template = {'rpm_sha256': state['files'][package], 'build': {'configuration': 'Release'},
                    'rpm': {'architecture': 'x86_64', 'epoch': '0', 'release': '1'}}
        args = type('Options', (), {'promote': False, 'publish': True})
        plan = dict(self.plan, local=True)
        with patch.object(evidence, 'inspect_rpm'), \
                patch.object(subprocess, 'check_output', return_value=json.dumps(template)), \
                patch.object(subprocess, 'run', side_effect=[
                    None, subprocess.CalledProcessError(1, []), None, None]) as run:
            with self.assertRaises(subprocess.CalledProcessError):
                release.release(self.run_dir, plan, args)
            release.release(self.run_dir, plan, args)
            self.assertEqual(run.call_count, 4)
            self.assertIn('--verify-only', run.call_args_list[0].args[0])
            self.assertIn('--record', run.call_args_list[1].args[0])
        checks = common.read(self.run_dir / 'result/validation.json')['checks']
        self.assertEqual(checks, dict.fromkeys(('service', 'browser', 'containers', 'policy'), True))


if __name__ == '__main__':
    unittest.main()
