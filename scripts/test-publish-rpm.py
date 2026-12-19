#!/usr/bin/env python3
"""Test publication gates and Gitea-compatible HTTP behavior without real uploads."""

import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import io
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock


SPEC = importlib.util.spec_from_file_location('franken_rpm_publisher',
                                             Path(__file__).with_name('publish-rpm.py'))
publisher = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = publisher
SPEC.loader.exec_module(publisher)


def rpm_bytes(payload=b'validated browser', signature=b'local signature'):
    lead = b'\xed\xab\xee\xdb' + bytes(92)
    header = b'\x8e\xad\xe8\x01' + bytes(4) + struct.pack('>II', 0, len(signature))
    signed = header + signature
    signed += bytes((-len(signed)) % 8)
    return lead + signed + b'\x8e\xad\xe8\x01' + bytes(12) + payload


class Registry(BaseHTTPRequestHandler):
    def log_message(self, *arguments):
        pass

    def reply(self, status, content=b''):
        self.send_response(status)
        self.send_header('Content-Length', str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        self.server.requests.append((self.command, self.path, self.headers.get('Authorization')))
        if self.server.redirect:
            self.send_response(302)
            self.send_header('Location', 'http://127.0.0.1:1/untrusted')
            self.end_headers()
        elif self.path.startswith('/subpath/api/v1/packages/'):
            self.reply(200, b'[]')
        elif self.path.endswith('.repo'):
            self.reply(200, b'[test]\nbaseurl=http://example.invalid/rpm\n')
        elif '/package/' in self.path:
            self.reply(200, self.server.package) if self.server.package else self.reply(404)
        else:
            self.reply(404)

    def do_PUT(self):
        self.server.requests.append((self.command, self.path, self.headers.get('Authorization')))
        self.server.upload = self.rfile.read(int(self.headers['Content-Length']))
        self.server.puts += 1
        if self.server.upload_failure:
            self.reply(403, b'server error may contain a secret')
        else:
            # Gitea can re-sign an RPM, changing its file hash but not its contents.
            self.server.package = rpm_bytes(signature=b'registry signature, with a different size')
            self.reply(201)


class PublicationTest(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory(prefix='franken-rpm-test-')
        self.addCleanup(self.scratch.cleanup)
        self.root = Path(self.scratch.name)
        self.rpm = self.root / 'frankenbrowser.rpm'
        self.rpm.write_bytes(rpm_bytes())
        self.metadata = {'name': 'frankenbrowser', 'epoch': '0', 'version': '1.2.3',
                         'release': '1', 'architecture': 'x86_64', 'registry_version': '1.2.3-1'}
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Registry)
        self.server.requests = []
        self.server.puts = 0
        self.server.package = None
        self.server.redirect = False
        self.server.upload_failure = False
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        def stop_server():
            self.server.shutdown()
            thread.join(timeout=5)
            self.server.server_close()
        self.addCleanup(stop_server)
        self.settings = publisher.Settings(
            f'http://127.0.0.1:{self.server.server_port}/subpath',
            'test-user', 'test-owner', 'test-secret', 'opensuse/tumbleweed')
        self.client = publisher.Client(self.settings)

    def test_authenticated_registry_check_and_subpath(self):
        self.client.check()
        expected = 'Basic ' + base64.b64encode(b'test-user:test-secret').decode()
        self.assertTrue(all(row[2] == expected for row in self.server.requests))
        self.assertEqual(self.server.puts, 0)

    def test_upload_verifies_resigned_package(self):
        self.assertEqual(publisher.publish(self.client, self.rpm, self.metadata), 'published')
        self.assertEqual(self.server.puts, 1)
        self.assertEqual(self.server.upload, self.rpm.read_bytes())
        self.assertEqual(self.server.requests[-2][1],
                         '/subpath/api/packages/test-owner/rpm/opensuse/tumbleweed/upload')

    def test_identical_retry_does_not_upload_again(self):
        publisher.publish(self.client, self.rpm, self.metadata)
        self.assertEqual(publisher.publish(self.client, self.rpm, self.metadata), 'already_published')
        self.assertEqual(self.server.puts, 1)

    def test_existing_different_version_content_is_not_overwritten(self):
        self.server.package = rpm_bytes(payload=b'other build')
        with self.assertRaisesRegex(publisher.PublishError, 'different content'):
            publisher.publish(self.client, self.rpm, self.metadata)
        self.assertEqual(self.server.puts, 0)

    def test_dry_run_does_not_write_to_registry(self):
        self.assertEqual(publisher.publish(self.client, self.rpm, self.metadata, True), 'dry_run')
        self.assertEqual(self.server.puts, 0)

    def test_redirect_is_never_followed(self):
        self.server.redirect = True
        with self.assertRaisesRegex(publisher.PublishError, 'redirect refused'):
            self.client.check()
        self.assertEqual(len(self.server.requests), 1)

    def test_failed_upload_is_not_retried(self):
        self.server.upload_failure = True
        with self.assertRaisesRegex(publisher.PublishError, 'HTTP 403'):
            publisher.publish(self.client, self.rpm, self.metadata)
        self.assertEqual(self.server.puts, 1)

    def test_receipt_binds_checks_and_sources_to_artifact(self):
        lock = self.root / 'sources.lock.json'
        lock.write_text(json.dumps({'brave_version': '1.2.3', 'implementation': {'revision': 'a' * 40},
                                   'engine_dependencies': {'chromium': {'revision': 'b' * 40}}}))
        receipt = {'schema_version': 1, 'rpm_sha256': publisher.sha256_file(self.rpm),
                   'rpm': self.metadata, 'source': {'implementation': 'a' * 40, 'chromium': 'b' * 40},
                   'checks': {name: True for name in publisher.REQUIRED_CHECKS},
                   'build': {'configuration': 'Static', 'component': False}}
        evidence = self.root / 'validation.json'
        evidence.write_text(json.dumps(receipt))
        publisher.validate_receipt(evidence, lock, self.metadata, publisher.sha256_file(self.rpm))
        for name in ('policy', 'service', 'containers', 'browser'):
            for value in (False, None):
                with self.subTest(name=name, value=value):
                    if value is None:
                        del receipt['checks'][name]
                    else:
                        receipt['checks'][name] = value
                    evidence.write_text(json.dumps(receipt))
                    with self.assertRaisesRegex(publisher.PublishError, 'must all pass'):
                        publisher.validate_receipt(evidence, lock, self.metadata,
                                                   publisher.sha256_file(self.rpm))
                    receipt['checks'][name] = True
        evidence.write_text(json.dumps(receipt))
        with self.assertRaisesRegex(publisher.PublishError, 'exact RPM'):
            publisher.validate_receipt(evidence, lock, self.metadata, 'c' * 64)

    def production_receipt(self):
        source = {'implementation': 'a' * 40, 'chromium': 'b' * 40}
        lock = self.root / 'sources.lock.json'
        lock.write_text(json.dumps({'brave_version': '1.2.3',
                                   'implementation': {'revision': source['implementation']},
                                   'engine_dependencies': {'chromium': {'revision': source['chromium']}}}))
        build = {'configuration': 'Release', 'component': False, 'source': source,
                 'rpm_release': 1, 'optimizations': {
                     'is_official_build': True, 'use_thin_lto': True,
                     'chrome_pgo_phase': 2, 'v8_enable_builtins_optimization': True}}
        receipt = {'schema_version': 1, 'rpm_sha256': publisher.sha256_file(self.rpm),
                   'rpm': self.metadata, 'source': source, 'build': build,
                   'checks': {name: True for name in publisher.REQUIRED_CHECKS}}
        return lock, receipt

    def test_verify_only_does_not_read_credentials_or_contact_registry(self):
        lock, receipt = self.production_receipt()
        report = self.root / 'validation.json'
        report.write_text(json.dumps(receipt))
        with mock.patch.object(sys, 'argv', ['publish-rpm.py', str(self.rpm),
                                            '--source-lock', str(lock), '--verify-only',
                                            '--validation-report', str(report)]), \
                mock.patch.object(publisher, 'rpm_metadata', return_value=self.metadata), \
                mock.patch.object(publisher.Settings, 'load') as settings:
            self.assertEqual(publisher.main(), 0)
            settings.assert_not_called()
        self.assertEqual(self.server.requests, [])

    def test_publish_command_validates_uploads_and_records_verified_content(self):
        lock, receipt = self.production_receipt()
        report = self.root / 'validation.json'
        record = self.root / 'published.json'
        report.write_text(json.dumps(receipt))
        with mock.patch.object(sys, 'argv', ['publish-rpm.py', str(self.rpm),
                                            '--source-lock', str(lock), '--record', str(record),
                                            '--validation-report', str(report)]), \
                mock.patch.object(publisher, 'rpm_metadata', return_value=self.metadata), \
                mock.patch.object(publisher.Settings, 'load', return_value=self.settings), \
                mock.patch('sys.stdout', new_callable=io.StringIO):
            self.assertEqual(publisher.main(), 0)
            self.assertEqual(json.loads(record.read_text())['status'], 'published')
            self.assertEqual(publisher.main(), 0)
            self.assertEqual(json.loads(record.read_text())['status'], 'already_published')
        self.assertEqual(self.server.puts, 1)

    def test_receipt_rejects_build_configuration_from_wrong_release(self):
        lock, receipt = self.production_receipt()
        report = self.root / 'validation.json'
        receipt['build']['rpm_release'] = 2
        report.write_text(json.dumps(receipt))
        with self.assertRaisesRegex(publisher.PublishError, 'Build configuration'):
            publisher.validate_receipt(report, lock, self.metadata, publisher.sha256_file(self.rpm))

    def test_release_publication_requires_pgo_and_thinlto_evidence(self):
        lock, receipt = self.production_receipt()
        evidence = self.root / 'validation.json'
        evidence.write_text(json.dumps(receipt))
        publisher.validate_receipt(evidence, lock, self.metadata, publisher.sha256_file(self.rpm))
        receipt['build']['optimizations']['chrome_pgo_phase'] = 0
        evidence.write_text(json.dumps(receipt))
        with self.assertRaisesRegex(publisher.PublishError, 'PGO settings'):
            publisher.validate_receipt(evidence, lock, self.metadata, publisher.sha256_file(self.rpm))

    def test_template_uses_recorded_release_build_configuration(self):
        lock, receipt = self.production_receipt()
        (self.rpm.parent / 'build-configuration.json').write_text(json.dumps(receipt['build']))
        with mock.patch.object(sys, 'argv', ['publish-rpm.py', str(self.rpm),
                                            '--source-lock', str(lock), '--receipt-template']), \
                mock.patch.object(publisher, 'rpm_metadata', return_value=self.metadata), \
                mock.patch('sys.stdout', new_callable=io.StringIO) as stdout:
            self.assertEqual(publisher.main(), 0)
        template = json.loads(stdout.getvalue())
        self.assertEqual(template['checks'], {'policy': False, 'service': False,
                                              'containers': False, 'browser': False})
        self.assertEqual(template['build'], receipt['build'])
        self.assertFalse(any(template['checks'].values()))
        self.assertEqual(self.server.requests, [])

    def test_template_rejects_configuration_from_another_rpm_release(self):
        lock, receipt = self.production_receipt()
        receipt['build']['rpm_release'] = 2
        (self.rpm.parent / 'build-configuration.json').write_text(json.dumps(receipt['build']))
        with mock.patch.object(sys, 'argv', ['publish-rpm.py', str(self.rpm),
                                            '--source-lock', str(lock), '--receipt-template']), \
                mock.patch.object(publisher, 'rpm_metadata', return_value=self.metadata), \
                mock.patch('sys.stderr', new_callable=io.StringIO):
            self.assertEqual(publisher.main(), 1)
        self.assertEqual(self.server.requests, [])

    def test_secrets_are_parsed_as_data_and_never_logged_on_error(self):
        credentials = self.root / 'publish.env'
        credentials.write_text('GITEA_BASE_URL="https://example.invalid"\n'
                               'GITEA_USERNAME=test-user\nGITEA_PACKAGE_OWNER=test-owner\n'
                               'GITEA_TOKEN="$(touch should-not-exist)"\n')
        credentials.chmod(0o600)
        settings = publisher.Settings.load(credentials)
        self.assertEqual(settings.token, '$(touch should-not-exist)')
        self.assertFalse((self.root / 'should-not-exist').exists())
        credentials.chmod(0o644)
        with self.assertRaisesRegex(publisher.PublishError, 'owner-only'):
            publisher.Settings.load(credentials)

    def test_missing_validation_stops_before_network_upload(self):
        with mock.patch.object(sys, 'argv', ['publish-rpm.py', str(self.rpm)]), \
                mock.patch('sys.stderr', new_callable=io.StringIO):
            with self.assertRaises(SystemExit) as result:
                publisher.main()
        self.assertEqual(result.exception.code, 2)
        self.assertEqual(self.server.requests, [])


@unittest.skipUnless(shutil.which('rpmbuild'), 'rpmbuild is unavailable')
class RealRpmTest(unittest.TestCase):
    def test_reads_real_rpm_metadata_and_digest(self):
        with tempfile.TemporaryDirectory(prefix='franken-rpm-format-') as directory:
            root = Path(directory)
            spec = root / 'test.spec'
            spec.write_text('''Name: frankenbrowser
Version: 0.0.1
Release: 1
Summary: Local publication format test
License: MIT
BuildArch: noarch
%description
Test package, never published or installed.
%install
mkdir -p %{buildroot}/opt/frankenbrowser
echo test > %{buildroot}/opt/frankenbrowser/test.txt
%files
/opt/frankenbrowser/test.txt
''')
            result = subprocess.run(['rpmbuild', '-bb', '--quiet', '--define', f'_topdir {root}',
                                     str(spec)], capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stderr)
            rpm = next((root / 'RPMS').rglob('*.rpm'))
            metadata = publisher.rpm_metadata(rpm)
            self.assertEqual(metadata['name'], 'frankenbrowser')
            self.assertEqual(metadata['registry_version'], '0.0.1-1')
            self.assertEqual(len(publisher.rpm_content_digest(rpm)), 64)


if __name__ == '__main__':
    unittest.main()
