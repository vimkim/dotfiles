"""Exercise git-tier1-land against disposable repositories with a bare remote."""
import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'private_dot_config/my-scripts/bin/executable_git-tier1-land'
GIT_ENV = {
    'GIT_AUTHOR_NAME': 'Test', 'GIT_AUTHOR_EMAIL': 'test@example.invalid',
    'GIT_COMMITTER_NAME': 'Test', 'GIT_COMMITTER_EMAIL': 'test@example.invalid',
    'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_NOSYSTEM': '1',
}


def git(cwd, *args):
    return subprocess.run(['git', '-C', str(cwd), *args], capture_output=True, text=True,
                          check=True, env={**os.environ, **GIT_ENV}).stdout.strip()


@unittest.skipUnless(shutil.which('git'), 'git required')
class GitTier1LandTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='git-tier1-land-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.remote = self.root / 'remote.git'
        self.main = self.root / 'repo'
        git(self.root, 'init', '--quiet', '--bare', '-b', 'main', str(self.remote))
        git(self.root, 'clone', '--quiet', str(self.remote), str(self.main))
        git(self.main, 'checkout', '--quiet', '-b', 'main')
        self.commit(self.main, 'README.md', 'base\n')
        git(self.main, 'push', '--quiet', '-u', 'origin', 'main')

    def commit(self, cwd, name, text, message=None):
        path = Path(cwd) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        git(cwd, 'add', name)
        git(cwd, 'commit', '--quiet', '-m', message or f'add {name}')
        return git(cwd, 'rev-parse', 'HEAD')

    def task(self, name, files):
        path = self.root / f'repo-{name}'
        git(self.main, 'worktree', 'add', '--quiet', '-b', f'topic/{name}', str(path), 'main')
        for file_name, text in files.items():
            self.commit(path, file_name, text)
        return path

    def other_clone_push(self, name, text):
        other = self.root / f'other-{name}'
        if not other.exists():
            git(self.root, 'clone', '--quiet', str(self.remote), str(other))
        git(other, 'pull', '--quiet', '--ff-only')
        self.commit(other, name, text)
        git(other, 'push', '--quiet', 'origin', 'main')

    def land(self, cwd, *args):
        return subprocess.run([sys.executable, str(SCRIPT), '--json', *args], cwd=cwd,
                              capture_output=True, text=True, env={**os.environ, **GIT_ENV},
                              timeout=120)

    def land_ok(self, cwd, *args):
        result = self.land(cwd, *args)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        return json.loads(result.stdout)

    def remote_main(self):
        return git(self.remote, 'rev-parse', 'main')

    def assert_linear(self):
        merges = git(self.remote, 'rev-list', '--merges', 'main')
        self.assertEqual(merges, '')

    def test_lands_and_pushes(self):
        task = self.task('a', {'a.md': 'a\n'})
        result = self.land_ok(task)
        self.assertEqual(result['status'], 'landed')
        self.assertTrue(result['pushed'])
        self.assertEqual(git(self.main, 'rev-parse', 'main'), self.remote_main())
        self.assertEqual(self.remote_main(), git(task, 'rev-parse', 'HEAD'))

    def test_takes_remote_commits_then_rebases(self):
        task = self.task('a', {'a.md': 'a\n'})
        self.other_clone_push('elsewhere.md', 'x\n')
        result = self.land_ok(task)
        self.assertEqual(result['status'], 'landed')
        log = git(self.remote, 'log', '--format=%s', 'main')
        self.assertEqual(log.splitlines()[:2], ['add a.md', 'add elsewhere.md'])
        self.assert_linear()

    def test_parallel_landings_serialize(self):
        tasks = [self.task(name, {f'{name}.md': f'{name}\n', f'dir-{name}/x.md': 'x\n'})
                 for name in 'abcd']
        procs = [subprocess.Popen([sys.executable, str(SCRIPT), '--json', '--check', 'sleep 1'],
                                  cwd=task, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True, env={**os.environ, **GIT_ENV}) for task in tasks]
        for proc in procs:
            stdout, stderr = proc.communicate(timeout=120)
            self.assertEqual(proc.returncode, 0, stderr + stdout)
        files = git(self.remote, 'ls-tree', '-r', '--name-only', 'main').splitlines()
        for name in 'abcd':
            self.assertIn(f'{name}.md', files)
        self.assertEqual(git(self.main, 'rev-parse', 'main'), self.remote_main())
        self.assertEqual(len(git(self.remote, 'rev-list', 'main').splitlines()), 9)
        self.assert_linear()

    def test_retries_when_remote_advances_during_push(self):
        task = self.task('a', {'a.md': 'a\n'})
        marker = self.root / 'raced'
        other = self.root / 'other-race'
        git(self.root, 'clone', '--quiet', str(self.remote), str(other))
        race = (f'test -e {marker} || {{ touch {marker} && cd {other} && echo r > race.md && '
                f'git add race.md && git commit -qm race && git push -q origin main; }}')
        result = self.land_ok(task, '--check', race)
        self.assertEqual(result['attempts'], 2)
        self.assertIn('race.md', git(self.remote, 'ls-tree', '--name-only', 'main'))
        self.assertIn('a.md', git(self.remote, 'ls-tree', '--name-only', 'main'))
        self.assert_linear()

    def test_dirty_destination_blocks(self):
        task = self.task('a', {'a.md': 'a\n'})
        (self.main / 'README.md').write_text('edited directly on main\n')
        before = self.remote_main()
        result = self.land(task)
        self.assertEqual(result.returncode, 1)
        self.assertIn('nobody may edit main', result.stderr)
        self.assertEqual(self.remote_main(), before)

    def test_conflict_aborts_rebase(self):
        task = self.task('a', {'README.md': 'task\n'})
        original = git(task, 'rev-parse', 'HEAD')
        self.other_clone_push('README.md', 'remote\n')
        result = self.land(task)
        self.assertEqual(result.returncode, 1)
        self.assertIn('conflicts', result.stderr)
        self.assertEqual(git(task, 'rev-parse', 'HEAD'), original)
        self.assertEqual(git(task, 'status', '--porcelain'), '')

    def test_outgoing_commits_need_flag(self):
        self.commit(self.main, 'local.md', 'unpushed\n')
        task = self.task('a', {'a.md': 'a\n'})
        result = self.land(task)
        self.assertEqual(result.returncode, 1)
        self.assertIn('--allow-outgoing', result.stderr)
        self.assertEqual(self.land_ok(task, '--allow-outgoing')['status'], 'landed')

    def test_no_pull_blocks_when_remote_ahead(self):
        task = self.task('a', {'a.md': 'a\n'})
        self.other_clone_push('elsewhere.md', 'x\n')
        result = self.land(task, '--no-pull')
        self.assertEqual(result.returncode, 1)
        self.assertIn('--no-pull', result.stderr)

    def test_lock_timeout_blocks(self):
        task = self.task('a', {'a.md': 'a\n'})
        lock = self.main / '.git' / 'tier1-land.lock'
        with open(lock, 'a+') as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            result = self.land(task, '--lock-timeout', '1')
        self.assertEqual(result.returncode, 1)
        self.assertIn('timed out', result.stderr)

    def test_dry_run_changes_nothing(self):
        task = self.task('a', {'a.md': 'a\n'})
        before = self.remote_main()
        result = self.land_ok(task, '--dry-run')
        self.assertEqual(result['status'], 'dry-run')
        self.assertEqual(self.remote_main(), before)
        self.assertEqual(git(self.main, 'rev-parse', 'main'), before)

    def test_no_remote_fast_forwards_locally(self):
        git(self.main, 'config', '--unset', 'branch.main.remote')
        task = self.task('a', {'a.md': 'a\n'})
        before = self.remote_main()
        result = self.land_ok(task)
        self.assertFalse(result['pushed'])
        self.assertEqual(git(self.main, 'rev-parse', 'main'), git(task, 'rev-parse', 'HEAD'))
        self.assertEqual(self.remote_main(), before)


if __name__ == '__main__':
    unittest.main()
