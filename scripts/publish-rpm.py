#!/usr/bin/env python3
"""Publish a validated Frankenbrowser RPM to the configured Gitea registry."""

import argparse
import base64
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import shlex
import stat
import struct
import subprocess
import sys
import tempfile
from urllib.parse import quote, urlsplit


ROOT = Path(__file__).resolve().parents[1]
REQUIRED_CHECKS = ('policy', 'service', 'containers', 'browser')


class PublishError(Exception):
    pass


@dataclass(repr=False)
class Settings:
    base_url: str
    username: str
    owner: str
    token: str = field(repr=False)
    group: str = ''

    @classmethod
    def load(cls, path):
        metadata = path.stat()
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_mode & 0o077:
            raise PublishError('Credentials must be a regular owner-only file (chmod 600).')
        values = {}
        for number, line in enumerate(path.read_text().splitlines(), 1):
            if not line.strip() or line.lstrip().startswith('#'):
                continue
            match = re.fullmatch(r'\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)', line)
            if not match:
                raise PublishError(f'Invalid credentials assignment on line {number}.')
            try:
                words = shlex.split(match[2], comments=True, posix=True)
            except ValueError:
                raise PublishError(f'Invalid credentials quoting on line {number}.') from None
            if len(words) > 1 or match[1] in values:
                raise PublishError(f'Invalid or duplicate credentials assignment on line {number}.')
            values[match[1]] = words[0] if words else ''
        names = ('GITEA_BASE_URL', 'GITEA_USERNAME', 'GITEA_PACKAGE_OWNER', 'GITEA_TOKEN')
        if any(not values.get(name) for name in names):
            raise PublishError('Required Gitea configuration is missing; see docs/rpm-publishing.md.')
        settings = cls(*(values[name] for name in names), values.get('GITEA_RPM_GROUP', ''))
        url = urlsplit(settings.base_url)
        if (url.scheme not in ('http', 'https') or not url.hostname or url.username or
                url.password or url.query or url.fragment):
            raise PublishError('GITEA_BASE_URL must be an HTTP(S) server URL without credentials or query.')
        if any(ord(c) < 32 for value in values.values() for c in value):
            raise PublishError('Configuration contains an invalid control character.')
        if ':' in settings.username or any(p in ('.', '..', '') for p in settings.owner.split('/')):
            raise PublishError('Invalid Gitea username or package owner.')
        if '/' in settings.owner:
            raise PublishError('GITEA_PACKAGE_OWNER must be one user or organization name.')
        if settings.group and any(p in ('.', '..', '') for p in settings.group.split('/')):
            raise PublishError('Invalid RPM group path.')
        settings.base_url = settings.base_url.rstrip('/')
        return settings

    @property
    def registry(self):
        path = '/api/packages/' + quote(self.owner, safe='') + '/rpm'
        if self.group:
            path += '/' + '/'.join(quote(p, safe='') for p in self.group.split('/'))
        return path


class Client:
    def __init__(self, settings):
        self.settings = settings
        self.url = urlsplit(settings.base_url)

    @contextmanager
    def request(self, method, path, body=None, length=None):
        connection_type = (http.client.HTTPSConnection if self.url.scheme == 'https'
                           else http.client.HTTPConnection)
        connection = connection_type(self.url.hostname, self.url.port, timeout=120)
        credentials = self.settings.username + ':' + self.settings.token
        headers = {'Authorization': 'Basic ' + base64.b64encode(credentials.encode()).decode(),
                   'User-Agent': 'Frankenbrowser-RPM-publisher/1'}
        if body is not None:
            headers.update({'Content-Type': 'application/octet-stream', 'Content-Length': str(length)})
        try:
            connection.request(method, self.url.path.rstrip('/') + path, body=body, headers=headers)
            response = connection.getresponse()
            if 300 <= response.status < 400:
                raise PublishError('Registry redirect refused; configure its final base URL.')
            yield response
        except (OSError, http.client.HTTPException):
            # Network/proxy error strings and response bodies can contain secrets.
            raise PublishError('Registry connection failed; publication may be ambiguous. Check before retrying.') from None
        finally:
            connection.close()

    def check(self):
        owner = quote(self.settings.owner, safe='')
        with self.request('GET', '/api/v1/packages/' + owner + '?type=rpm&limit=1') as response:
            if response.status != 200:
                raise PublishError(f'Package API authentication/read check failed (HTTP {response.status}).')
            try:
                data = json.loads(response.read(1024 * 1024))
            except (ValueError, UnicodeError):
                raise PublishError('The package API returned invalid JSON.') from None
            if not isinstance(data, list):
                raise PublishError('The server did not return a Gitea-compatible package list.')
        with self.request('GET', self.settings.registry + '.repo') as response:
            if response.status != 200:
                raise PublishError(f'RPM registry check failed (HTTP {response.status}).')
            if b'baseurl=' not in response.read(1024 * 1024):
                raise PublishError('The RPM registry did not return repository configuration.')


def sha256_file(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def rpm_content_digest(path):
    """Hash the complete main header and payload, allowing registry re-signing."""
    with path.open('rb') as stream:
        lead = stream.read(96)
        signature = stream.read(16)
        if (len(lead) != 96 or lead[:4] != b'\xed\xab\xee\xdb' or
                len(signature) != 16 or signature[:4] != b'\x8e\xad\xe8\x01'):
            raise PublishError('Invalid RPM lead or signature header.')
        entries, size = struct.unpack('>II', signature[8:])
        if entries > 65536 or size > 16 * 1024 * 1024:
            raise PublishError('RPM signature header is unexpectedly large.')
        signature_size = (16 + 16 * entries + size + 7) & ~7
        stream.seek(96 + signature_size)
        header = stream.read(16)
        if len(header) != 16 or header[:4] != b'\x8e\xad\xe8\x01':
            raise PublishError('Invalid RPM main header.')
        digest = hashlib.sha256(header)
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
        return digest.hexdigest()


def rpm_metadata(path):
    result = subprocess.run(['rpm', '-qp', '--qf',
                             '%{NAME}\n%{EPOCHNUM}\n%{VERSION}\n%{RELEASE}\n%{ARCH}\n', str(path)],
                            capture_output=True, text=True, timeout=30)
    fields = result.stdout.splitlines()
    if result.returncode or len(fields) != 5:
        raise PublishError('rpm could not read package metadata.')
    name, epoch, version, release, arch = fields
    if name != 'frankenbrowser':
        raise PublishError('Only the frankenbrowser RPM package may be published by this tool.')
    if any(not re.fullmatch(r'[A-Za-z0-9_.+~^-]+', value) for value in fields):
        raise PublishError('RPM metadata contains an unsupported value.')
    # Gitea's RPM version key uses hyphens, including before a nonzero epoch.
    registry_version = f'{version}-{release}'
    if epoch != '0':
        registry_version = epoch + '-' + registry_version
    return {'name': name, 'epoch': epoch, 'version': version, 'release': release,
            'architecture': arch, 'registry_version': registry_version}


def validate_receipt(receipt_path, source_lock, rpm, digest):
    receipt = json.loads(receipt_path.read_text())
    lock = json.loads(source_lock.read_text())
    if receipt.get('schema_version') != 1 or receipt.get('rpm_sha256') != digest:
        raise PublishError('Validation receipt does not identify this exact RPM.')
    expected = {'implementation': lock['implementation']['revision'],
                'chromium': lock['engine_dependencies']['chromium']['revision']}
    if receipt.get('source') != expected:
        raise PublishError('Validation receipt does not match the selected source lock.')
    if receipt.get('rpm') != rpm:
        raise PublishError('Validation receipt does not match the RPM metadata.')
    if rpm['version'] != lock['brave_version']:
        raise PublishError('RPM version does not match the selected Brave source version.')
    if any(receipt.get('checks', {}).get(check) is not True for check in REQUIRED_CHECKS):
        raise PublishError('Policy, service, container and browser checks must all pass.')
    build = receipt.get('build', {})
    if build.get('component') is not False or build.get('configuration') not in ('Release', 'Static'):
        raise PublishError('Publication requires a validated non-component Release or Static build.')
    if build.get('configuration') == 'Release':
        if build.get('source') != expected or str(build.get('rpm_release')) != rpm['release']:
            raise PublishError('Build configuration does not match the selected source or RPM release.')
        optimizations = build.get('optimizations', {})
        if (optimizations.get('is_official_build') is not True or
                optimizations.get('use_thin_lto') is not True or
                optimizations.get('chrome_pgo_phase') != 2 or
                optimizations.get('v8_enable_builtins_optimization') is not True):
            raise PublishError('Release publication requires verified official, ThinLTO, browser and V8 PGO settings.')


def remote_matches(client, path, digest, max_size):
    with client.request('GET', path) as response:
        if response.status == 404:
            return False
        if response.status != 200:
            raise PublishError(f'Remote package verification failed (HTTP {response.status}).')
        with tempfile.TemporaryDirectory(prefix='franken-rpm-verify-') as directory:
            download = Path(directory) / 'remote.rpm'
            size = 0
            with download.open('wb') as output:
                while chunk := response.read(1024 * 1024):
                    size += len(chunk)
                    if size > max_size:
                        raise PublishError('Remote RPM is unexpectedly large; refusing publication.')
                    output.write(chunk)
            if rpm_content_digest(download) != digest:
                raise PublishError('This RPM version already exists with different content; it will not be overwritten.')
    return True


def publish(client, path, rpm, dry_run=False):
    digest = rpm_content_digest(path)
    download = client.settings.registry + '/package/' + '/'.join(
        quote(rpm[key], safe='') for key in ('name', 'registry_version', 'architecture'))
    # Signing can enlarge the signature header while leaving the main header intact.
    max_size = path.stat().st_size + 16 * 1024 * 1024
    if remote_matches(client, download, digest, max_size):
        return 'already_published'
    if dry_run:
        return 'dry_run'
    with path.open('rb') as stream:
        with client.request('PUT', client.settings.registry + '/upload', stream,
                            path.stat().st_size) as response:
            if response.status not in (201, 409):
                raise PublishError(f'RPM upload failed (HTTP {response.status}); verify remote state before retrying.')
    if not remote_matches(client, download, digest, max_size):
        raise PublishError('Upload completed but the RPM cannot be verified; do not retry blindly.')
    return 'published'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rpm', nargs='?', type=Path)
    parser.add_argument('--credentials', type=Path, default=ROOT / 'publish.env')
    parser.add_argument('--source-lock', type=Path, default=ROOT / 'sources.lock.json')
    parser.add_argument('--validation-report', type=Path)
    parser.add_argument('--record', type=Path, default=ROOT / 'artifacts/publication/last-published.json')
    parser.add_argument('--check', action='store_true', help='Read-only credential and registry check')
    parser.add_argument('--receipt-template', action='store_true',
                        help='Print an unfinished validation receipt for an RPM; no network access')
    parser.add_argument('--dry-run', action='store_true', help='Verify the RPM and receipt without uploading')
    parser.add_argument('--verify-only', action='store_true',
                        help='Check a validation receipt locally without registry access')
    args = parser.parse_args()
    if args.verify_only and (args.receipt_template or args.check or args.dry_run):
        parser.error('--verify-only cannot be combined with another operation')
    if args.check and (args.rpm or args.dry_run or args.receipt_template):
        parser.error('--check cannot be combined with an RPM or --dry-run')
    if not args.check and (not args.rpm or (not args.validation_report and not args.receipt_template)):
        parser.error('an RPM and --validation-report are required (or use --check)')
    try:
        if args.receipt_template:
            lock = json.loads(args.source_lock.read_text())
            metadata = rpm_metadata(args.rpm)
            source = {'implementation': lock['implementation']['revision'],
                      'chromium': lock['engine_dependencies']['chromium']['revision']}
            build = {'configuration': 'Static', 'component': False}
            configuration = args.rpm.parent / 'build-configuration.json'
            if configuration.is_file():
                build = json.loads(configuration.read_text())
                if (build.get('source') != source or
                        str(build.get('rpm_release')) != metadata['release']):
                    raise PublishError('Build configuration record does not match this RPM source/release.')
            print(json.dumps({'schema_version': 1, 'rpm': metadata,
                              'rpm_sha256': sha256_file(args.rpm),
                              'source': source,
                              'build': build,
                              'checks': {name: False for name in REQUIRED_CHECKS}}, indent=2))
            return 0
        if args.check:
            Client(Settings.load(args.credentials)).check()
            print('Gitea credentials and RPM registry read access verified. Write access is checked during upload.')
            return 0
        path = args.rpm.resolve(strict=True)
        rpm = rpm_metadata(path)
        digest = sha256_file(path)
        validate_receipt(args.validation_report, args.source_lock, rpm, digest)
        if args.verify_only:
            print('RPM validation receipt verified locally.')
            return 0
        settings = Settings.load(args.credentials)
        client = Client(settings)
        client.check()
        result = publish(client, path, rpm, args.dry_run)
        record = {'status': result, 'rpm': rpm, 'rpm_sha256': digest,
                  'rpm_content_sha256': rpm_content_digest(path),
                  'artifact': str(path), 'registry': settings.base_url + settings.registry,
                  'recorded_at': datetime.now(timezone.utc).isoformat()}
        if not args.dry_run:
            args.record.parent.mkdir(parents=True, exist_ok=True)
            temporary = args.record.with_suffix('.tmp')
            temporary.write_text(json.dumps(record, indent=2) + '\n')
            os.replace(temporary, args.record)
        print(json.dumps(record, indent=2))
        return 0
    except (PublishError, OSError, ValueError, KeyError, subprocess.SubprocessError):
        error = sys.exc_info()[1]
        # Only our controlled messages are safe; suppress raw parser/network details.
        print(str(error) if isinstance(error, PublishError) else
              'Publication failed while reading configuration, validation evidence or RPM data.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
