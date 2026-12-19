"""Discover Stable and replay the ordered patch series in a private checkout."""

from datetime import date
import json
import re
import shutil
import subprocess

from release_common import (BRAVE, BUILD_FILES, LOCK, base, check_core, git, patches, read,
                            replay, save, sha)


def check_release(release):
    if (not isinstance(release, dict) or release.get('draft') is not False
            or release.get('prerelease') is not False or not release.get('published_at')):
        raise ValueError('Expected a published, non-prerelease Brave release.')
    match = re.fullmatch(r'Release (v[0-9]+\.[0-9]+\.[0-9]+) \(Chromium ([0-9]+(?:\.[0-9]+){3})\)',
                         str(release.get('name')).strip())
    if not match or release.get('tag_name') != match[1]:
        raise ValueError('Expected a Stable desktop release with a matching version tag.')
    return {'tag': match[1], 'chromium': match[2]}


def fetch(url):
    return subprocess.check_output(['/usr/bin/curl', '--disable', '--fail', '--silent',
                                    '--show-error', '--max-time', '60', url], text=True)


def numeric(value):
    return tuple(map(int, value.split('.')))


def discover(lock):
    raw = json.loads(fetch('https://api.github.com/repos/brave/brave-browser/releases/latest'))
    release = check_release(raw)
    tag = release['tag']
    version = tag[1:]
    chrome = release['chromium']
    current = lock['engine_dependencies']['chromium']
    if (numeric(version) < numeric(lock['brave_version'])
            or numeric(chrome) < numeric(current['version'])):
        raise ValueError('Stable is behind the lock. Refusing downgrade.')
    ref = 'refs/tags/' + tag
    lines = subprocess.check_output(['/usr/bin/git', 'ls-remote', BRAVE, ref, ref + '^{}'],
                                    text=True, timeout=90)
    refs = {name: sha for sha, name in (line.split() for line in lines.splitlines())}
    revision = refs.get(ref + '^{}', refs[ref])
    engine = fetch('https://chromium.googlesource.com/chromium/src/+/refs/tags/'
                   + chrome + '?format=JSON')
    commit = json.loads(engine.removeprefix(")]}'\n"))['commit']
    if not all(re.fullmatch('[a-f0-9]{40}', value) for value in (revision, commit)):
        raise ValueError('Invalid upstream revision')
    package = json.loads(fetch('https://raw.githubusercontent.com/brave/brave-core/'
                               + revision + '/package.json'))
    if package['version'] != version or package['config']['projects']['chrome']['tag'] != chrome:
        raise ValueError('Release and brave-core pins disagree')
    if version == lock['brave_version'] and (base(lock)['revision'] != revision or
            current['version'] != chrome or current['revision'] != commit):
        raise ValueError('Stable tag or Chromium pin changed at the same version')
    return {'version': version, 'revision': revision, 'chromium': chrome, 'commit': commit,
            'tag_object': refs[ref], 'published_at': raw['published_at']}


def snapshot(root, run, options):
    lock = read(root / LOCK)
    inputs = [LOCK, *patches(lock), *BUILD_FILES]
    paths = {name: sha(root / name) for name in inputs}
    for name in inputs:
        target = run / 'baseline' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / name, target)
    save(run / 'plan.json', {**options, 'inputs': paths})


def prepare(run, plan):
    work = run / 'work'
    if (work / 'job.json').exists():
        return
    original = run / 'baseline'
    for name, digest in plan['inputs'].items():
        if sha(original / name) != digest:
            raise ValueError(f'Baseline changed at {name}')
        target = work / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(original / name, target)
    lock = read(work / LOCK)
    update = plan['update']
    if update:
        version = update['version']
        core = run / 'prepare'
        replay(core, version, update['revision'], [original / name for name in patches(lock)])
        lock.update(recorded_on=date.today().isoformat(), brave_version=version)
        base(lock).update(revision=update['revision'], branch_at_checkout='v' + version)
        lock['engine_dependencies']['chromium'].update(
            version=update['chromium'], revision=update['commit'], status='Stable source pin')
        lock['implementation'].update(revision=git(core, 'rev-parse', 'HEAD'),
                                      tree=git(core, 'rev-parse', 'HEAD^{tree}'))
        check_core(core, lock)
        commits = git(core, 'rev-list', '--reverse', update['revision'] + '..HEAD').splitlines()
        for name, commit in zip(patches(lock), commits, strict=True):
            patch = subprocess.check_output(['/usr/bin/git', '-C', core, 'format-patch',
                                             '--no-stat', '--no-signature', '--stdout', '-1', commit])
            (work / name).write_bytes(patch)
        save(work / LOCK, lock)
    save(work / 'job.json', {'run': run.name, 'jobs': plan['jobs'], 'release': plan['release'],
                             'files': {name: sha(work / name) for name in plan['inputs']}})


def promote(root, run, plan):
    """Replace only unchanged baseline files, with the lock last. Allow interrupted promotion."""
    original = run / 'baseline'
    work = run / 'work'
    files = [*patches(read(original / LOCK)), LOCK]
    for name in files:
        if sha(root / name) not in (plan['inputs'][name], sha(work / name)):
            raise ValueError(f'Intervening changes in {name}. Candidate retained.')
    for name in files:
        target = root / name
        if sha(target) != sha(work / name):
            tmp = target.with_name('.' + target.name + '-' + run.name)
            shutil.copyfile(work / name, tmp)
            tmp.replace(target)
