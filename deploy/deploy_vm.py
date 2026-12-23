#!/usr/bin/env python3
"""Deploy only a main commit that has passed the GitHub CI workflow."""
import fcntl
import json
import re
import shutil
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path


ROOT = Path('/opt/upstox-oi-dashboard')
STATE = Path.home() / '.local/state/oi-dashboard-deploy'
REPO = 'https://github.com/shanunited/OI-Buildup-Dashboard.git'
RUNS_URL = 'https://api.github.com/repos/shanunited/OI-Buildup-Dashboard/actions/workflows/ci-cd.yml/runs?branch=main&per_page=10'
SERVICES = ['upstox-dashboard', 'upstox-collector']
# Mutable production configuration and scheduled deployment infrastructure stay in place.
SOURCE_DIRS = {'api', 'components', 'database', 'services', 'styles', 'utils', 'web', 'design-templates'}
SOURCE_SUFFIXES = {'.py', '.md', '.txt', '.service'}


def run(*args, cwd=None, capture=False):
    return subprocess.run(args, cwd=cwd, check=True, text=True,
                          stdout=subprocess.PIPE if capture else None).stdout


def source_files(checkout):
    names = run('git', 'ls-files', '-z', cwd=checkout, capture=True).split('\0')
    result = set()
    for name in filter(None, names):
        path = Path(name)
        if len(path.parts) > 1:
            allowed = path.parts[0] in SOURCE_DIRS
        else:
            allowed = path.suffix in SOURCE_SUFFIXES or name in {'.env.example', '.gitignore'}
        if allowed:
            if (checkout / path).is_symlink():
                raise RuntimeError(f'Symlink not allowed in deployment: {name}')
            result.add(name)
    return result


def health_check():
    for _ in range(30):
        http = subprocess.run(['curl', '-fsS', '--max-time', '3', '-o', '/dev/null',
                               'http://127.0.0.1:8501/'])
        dashboard = subprocess.run(['systemctl', 'is-active', '--quiet', SERVICES[0]])
        collector = subprocess.run(['systemctl', 'is-active', '--quiet', SERVICES[1]])
        if http.returncode == dashboard.returncode == collector.returncode == 0:
            return
        time.sleep(2)
    raise RuntimeError('Production health check failed')


def deploy(sha):
    STATE.mkdir(parents=True, exist_ok=True)
    with (STATE / 'deploy.lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        deploy_locked(sha)


def deploy_locked(sha):
    with tempfile.TemporaryDirectory(prefix='checkout-', dir=STATE) as temporary:
        checkout = Path(temporary) / 'repo'
        run('git', 'clone', '--quiet', '--depth', '1', '--branch', 'main', REPO, str(checkout))
        actual = run('git', 'rev-parse', 'HEAD', cwd=checkout, capture=True).strip()
        if actual != sha:
            raise RuntimeError('Requested commit is no longer main HEAD; deploy the latest tested commit')
        files = source_files(checkout)
        manifest = STATE / 'deployed.json'
        previous = json.loads(manifest.read_text()) if manifest.exists() else {'files': []}
        touched = set(files) | set(previous['files'])
        changed = {name for name in touched if name not in files or not (ROOT / name).is_file()
                   or (ROOT / name).read_bytes() != (checkout / name).read_bytes()}
        backup = STATE / 'previous-source'
        # Preserve one complete rollback copy of the files being changed.
        if backup.exists():
            shutil.rmtree(backup)
        backup.mkdir()
        present = set()
        for name in changed:
            target = ROOT / name
            if target.exists():
                saved = backup / name
                saved.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(target, saved)
                present.add(name)
        (backup / 'manifest.json').write_text(json.dumps({'present': sorted(present), 'changed': sorted(changed)}))
        requirements_changed = 'requirements.oracle-vm.txt' in changed
        backend_changed = requirements_changed or any(name.endswith('.py') and not name.startswith('test_') for name in changed)
        services = SERVICES if backend_changed else [SERVICES[0]]
        python = str(ROOT / '.venv/bin/python')
        old_dependencies = None
        try:
            if changed:
                run('sudo', '-n', 'systemctl', 'stop', *services)
            if requirements_changed:
                old_dependencies = run(python, '-m', 'pip', 'freeze', capture=True)
                (backup / 'dependencies.txt').write_text(old_dependencies)
            for name in changed:
                target = ROOT / name
                if name in files:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(checkout / name, target)
                elif target.exists():
                    target.unlink()
            if requirements_changed:
                run(python, '-m', 'pip', 'install', '-r', 'requirements.oracle-vm.txt', cwd=ROOT)
            if backend_changed:
                run(python, '-c', 'from database.connection import create_schema; create_schema()', cwd=ROOT)
            if changed:
                run('sudo', '-n', 'systemctl', 'start', *services)
            health_check()
        except Exception:
            run('sudo', '-n', 'systemctl', 'stop', *services)
            for name in changed:
                target = ROOT / name
                if name in present:
                    shutil.copy2(backup / name, target)
                elif target.exists():
                    target.unlink()
            if old_dependencies is not None:
                run(python, '-m', 'pip', 'install', '-r', str(backup / 'dependencies.txt'))
            run('sudo', '-n', 'systemctl', 'start', *services)
            health_check()
            print('Previous source restored after deployment failure.', flush=True)
            raise
        manifest.write_text(json.dumps({'sha': sha, 'files': sorted(files)}, indent=2))
        print(f'Deployed {sha}; {len(changed)} source files changed; health checks passed.', flush=True)


if __name__ == '__main__':
    head = run('git', 'ls-remote', REPO, 'refs/heads/main', capture=True).split()[0]
    if not re.fullmatch(r'[0-9a-f]{40}', head):
        raise SystemExit('Invalid main commit SHA')
    manifest = STATE / 'deployed.json'
    if manifest.exists() and json.loads(manifest.read_text()).get('sha') == head:
        raise SystemExit(0)
    failed = STATE / 'failed-sha'
    if failed.exists() and failed.read_text().strip() == head:
        print('This commit previously failed deployment; awaiting a newer commit.')
        raise SystemExit(0)
    request = urllib.request.Request(RUNS_URL, headers={'Accept': 'application/vnd.github+json', 'User-Agent': 'oi-dashboard-deployer'})
    with urllib.request.urlopen(request, timeout=20) as response:
        runs = json.load(response)['workflow_runs']
    if not any(item['head_sha'] == head and item['event'] in {'push', 'workflow_dispatch'}
               and item['head_branch'] == 'main' and item['conclusion'] == 'success' for item in runs):
        print('Current main commit has not passed CI yet.')
        raise SystemExit(0)
    try:
        deploy(head)
    except Exception:
        STATE.mkdir(parents=True, exist_ok=True)
        failed.write_text(head)
        raise
