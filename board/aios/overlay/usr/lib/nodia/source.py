"""Install applications from source: fetch, detect, build isolated, install.

PLAN C2-C11. Fetch happens as root (network); the build runs as an
unprivileged account inside a private mount+network namespace where /cfg and
/data/models are masked by empty tmpfs. The installed tree is copied to
/data/apps/<name>/<version> only after a successful build, then ``current`` is
switched atomically. A failure leaves the installed version intact.
"""
import json
import os
import pwd
import re
import shutil
import stat
import subprocess
import tarfile
import tempfile
import time
from pathlib import Path

from common import DATA, mounted, require, root, run, save, tr

APPS = DATA / 'apps'
BUILD = APPS / '.build'
LOGS = DATA / 'logs' / 'apps'
JOBS_MAX = 4
VERSION_META = '.aios-meta.json'


def _name(name):
    require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.+-]{0,63}', name),
            'Nom d’application invalide', 'Invalid application name')
    return APPS / name


def _jobs():
    cores = os.cpu_count() or 1
    try:
        mem = int(Path('/proc/meminfo').read_text().split()[1]) // 1024
    except (OSError, ValueError, IndexError):
        mem = 0
    if not mem:
        return min(cores, JOBS_MAX)
    return max(1, min(cores, JOBS_MAX, max(1, mem // 1024 - 1)))


def detect(src):
    p = Path(src)
    if (p / 'CMakeLists.txt').is_file():
        return 'cmake'
    if (p / 'meson.build').is_file():
        return 'meson'
    if (p / 'configure').is_file() or (p / 'configure.ac').is_file():
        return 'autotools'
    if (p / 'Makefile').is_file() or (p / 'makefile').is_file():
        return 'make'
    if (p / 'pyproject.toml').is_file() or (p / 'setup.py').is_file():
        return 'python'
    if (p / 'package.json').is_file():
        return 'node'
    return None


# Tools expected on the target for each supported method. Meson and autotools
# have no target package in Buildroot 2026.11 and are rejected explicitly.
REQUIRED = {
    'cmake': ['cmake'],
    'make': ['make', 'cc'],
    'python': ['python3', 'pip3'],
    'node': ['npm'],
}
UNSUPPORTED = {'meson': 'Meson', 'autotools': 'autotools'}


def _require_tools(method):
    if method in UNSUPPORTED:
        require(False,
                f"{UNSUPPORTED[method]} non pris en charge par cette image "
                f"(outils cibles absents). Utilisez CMake, Makefile, Python ou Node.",
                f"{UNSUPPORTED[method]} not supported in this image "
                f"(missing target tools). Use CMake, Makefile, Python or Node.")
    missing = [tool for tool in REQUIRED.get(method, []) if not shutil.which(tool)]
    require(not missing,
            f"Outils absents pour {method} : {', '.join(missing)} (non fournis par l'image)",
            f"Missing tools for {method}: {', '.join(missing)} (not in this image)")


def _extract(archive, dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    try:
        with tarfile.open(archive, 'r:*') as tar:
            available = shutil.disk_usage(dest).free // 2
            for index, member in enumerate(tar):
                available -= member.size
                require(index < 50000 and available >= 0 and
                        (member.isfile() or member.isdir()) and
                        not member.name.startswith('/') and '..' not in Path(member.name).parts,
                        'Archive non admise ou trop grande', 'Unsupported or oversized archive')
                tar.extract(member, dest, filter='data')
    except tarfile.TarError as exc:
        raise ValueError(tr('Archive invalide', 'Invalid archive')) from exc
    children = list(dest.iterdir())
    return children[0] if len(children) == 1 and children[0].is_dir() else dest


def _check_tree(folder):
    require(folder.is_dir() and not folder.is_symlink(), 'Dossier invalide', 'Invalid folder')
    files = 0
    for entry in folder.rglob('*'):
        mode = entry.lstat().st_mode
        require(stat.S_ISDIR(mode) or stat.S_ISREG(mode),
                'Lien ou fichier spécial refusé', 'Link or special file rejected')
        files += stat.S_ISREG(mode)
    require(files, 'Arbre vide', 'Empty tree')


def fetch(spec, work):
    """Fetch into work/src. Only this step uses the network."""
    src = Path(work) / 'src'
    if spec.startswith('git:'):
        url, _, ref = spec[4:].partition('#')
        require(url.startswith('https://') and '@' not in url.split('/')[2],
                'Dépôt HTTPS requis', 'HTTPS repository required')
        args = ['git', 'clone', '--depth', '1']
        if ref:
            args += ['--branch', ref]
        run(*args, '--', url, str(src), env=dict(PATH='/usr/bin:/bin', HOME=str(work),
                                                 GIT_ALLOW_PROTOCOL='https', GIT_TERMINAL_PROMPT='0'))
        return src
    if spec.startswith('https://'):
        archive = Path(work) / 'source.tar'
        run('curl', '-q', '--proto', '=https', '--proto-redir', '=https', '-fL',
            '--connect-timeout', '15', '--output', str(archive), spec)
        return _extract(archive, src)
    require(not spec.startswith('http://'), 'Téléchargement HTTPS requis',
            'HTTPS download required')
    path = Path(spec[5:] if spec.startswith('file:') else spec)
    require(path.is_dir() and not path.is_symlink(), 'Source absente', 'Source not found')
    require(not src.resolve().is_relative_to(path.resolve()), 'Source récursive', 'Recursive source')
    _check_tree(path)
    shutil.copytree(path, src, symlinks=True)
    return src


def _commands(method, jobs, prefix):
    j, p = str(jobs), str(prefix)
    table = {
        'cmake': [['cmake', '-S', '.', '-B', 'build', '-DCMAKE_INSTALL_PREFIX=' + p,
                   '-DCMAKE_BUILD_TYPE=Release'],
                  ['cmake', '--build', 'build', '-j', j], ['cmake', '--install', 'build']],
        'make': [['make', '-j', j], ['make', 'install', 'DESTDIR=' + p]],
        'python': [['python3', '-m', 'pip', 'install', '--no-index', '--no-build-isolation',
                    '--prefix', p, '.']],
        # Node has no install-prefix: build node_modules in place, then the whole
        # project tree (sources + node_modules) is the installed application.
        'node': [['npm', 'install', '--offline', '--no-bin-links', '--omit=dev', '--no-audit', '--no-fund'],
                 ['cp', '-a', '.', p + '/']],
    }
    return table[method]


def _builder_ids():
    account = pwd.getpwnam('builder')
    require(account.pw_uid > 0 and account.pw_gid > 0, 'Compte invalide', 'Invalid account')
    return account.pw_uid, account.pw_gid


def _shell_join(args):
    return ' '.join("'" + a.replace("'", "'\\''") + "'" for a in args)


def _activate(app, version, record):
    """Publish code and metadata with one rename of current."""
    current = app / 'current'
    meta = app / 'meta.json'
    target = app / version
    require(target.parent == app and target.name == version and version != '..'
            and target.is_dir() and not target.is_symlink(),
            'Version invalide', 'Invalid version')
    private = target / VERSION_META
    require(not private.exists() or stat.S_IMODE(private.stat().st_mode) == 0o600,
            'Nom réservé', 'Reserved filename')
    record['active'] = version
    save(private, json.dumps(record, indent=2))

    # Migrate the old layout without changing the visible version or record.
    with tempfile.TemporaryDirectory(dir=app, ignore_cleanup_errors=True) as tmp:
        link = Path(tmp) / 'current'
        link.symlink_to(version)
        if not meta.is_symlink():
            if current.is_symlink():
                old = current.resolve()
                previous = old / VERSION_META
                require(old.parent == app and old != target,
                        'Métadonnées en conflit', 'Conflicting metadata')
                if not previous.exists():
                    previous.hardlink_to(meta)
                else:
                    require(previous.samefile(meta), 'Nom réservé', 'Reserved filename')
            alias = Path(tmp) / 'meta.json'
            alias.symlink_to(Path('current') / VERSION_META)
            alias.replace(meta)
        link.replace(current)


def build(name, spec):
    import app_service
    root()
    mounted(DATA)
    app = _name(name)
    app_service.idle(app)
    require(not app.is_symlink(), 'Lien interdit', 'Symlink not allowed')
    require(not app.exists() or (app / 'meta.json').is_file(),
            'Dossier déjà utilisé', 'Directory already in use')
    if (app / 'current').is_symlink():
        print(tr('Mise à jour de', 'Updating'), name)
    BUILD.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    uid, gid = _builder_ids()
    job = Path(tempfile.mkdtemp(dir=BUILD))
    try:
        src = fetch(spec, job)
        _check_tree(src)
        method = detect(src)
        require(method, 'Système de build non détecté (CMake/Meson/configure/Makefile/pip/npm)',
                'Build system not detected')
        _require_tools(method)
        stage = job / 'stage'
        stage.mkdir()
        run('chown', '-R', f'{uid}:{gid}', job)
        cmds = ' && '.join(_shell_join(c) for c in _commands(method, _jobs(), stage))
        _run(job, src, method, cmds, uid, gid)
        os.chown(job, 0, 0)
        job.chmod(0o700)
        _check_tree(stage)
        require(not (stage / VERSION_META).exists(), 'Nom réservé', 'Reserved filename')
        version = time.strftime('%Y%m%d-%H%M%S') + '-' + str(time.time_ns())
        dest = app / version
        meta = app / 'meta.json'
        record = json.loads(meta.read_text()) if meta.exists() else {}
        record.setdefault('installed', []).append(version)
        record.update({'source': spec, 'method': method})
        first = not app.exists()
        # Publish a first install as a whole directory, so a failed attempt
        # cannot leave an empty application blocking the next install.
        folder = job / 'install' if first else app
        folder.mkdir(exist_ok=True)
        candidate = folder / version
        candidate.mkdir()
        try:
            shutil.copytree(stage, candidate, symlinks=True, copy_function=shutil.copyfile,
                            dirs_exist_ok=True)
            candidate.chmod(0o755)
            for file in candidate.rglob('*'):
                original = stage / file.relative_to(candidate)
                file.chmod(0o755 if file.is_dir() or original.stat().st_mode & 0o111 else 0o644)
            _activate(folder, version, record)
            if first:
                folder.rename(app)
        except BaseException:
            if (folder / 'current').resolve() != candidate:
                shutil.rmtree(candidate, ignore_errors=True)
            raise
        print(tr('Installé :', 'Installed:'), dest)
        return dest
    finally:
        shutil.rmtree(job, ignore_errors=True)


def _run(job, src, method, cmds, uid, gid):
    """Build inside a private mount+network namespace; mask secrets and models."""
    log = LOGS / (Path(job).name + '.log')
    inner = (f'cd {_shell_join([str(src)])} && '
             f'CC=cc CXX=c++ MAKEFLAGS=-j{_jobs()} '
             f'/usr/bin/setpriv --no-new-privs --reuid={uid} --regid={gid} --clear-groups env '
             f'HOME={_shell_join([str(job)])} TMPDIR={_shell_join([str(job)])} '
             f'PATH=/usr/bin:/bin:/usr/sbin:/sbin sh -eu -c {_shell_join([cmds])}')
    wrapper = ('set -eu\n'
               'mount -t tmpfs -o size=1m tmpfs /cfg\n'
               'mount -t tmpfs -o size=1m tmpfs /data/models\n'
               + inner + '\n')
    with log.open('ab') as stream:
        os.fchmod(stream.fileno(), 0o600)
        stream.write(f'=== build {job.name} ({method}) ===\n'.encode())
        stream.flush()
        proc = subprocess.run(['/usr/bin/unshare', '-m', '-n', '--pid', '--mount-proc',
                               '--fork', '--kill-child', 'sh', '-c', wrapper],
                              stdin=subprocess.DEVNULL, timeout=1800,
                              stdout=stream, stderr=subprocess.STDOUT,
                              env=dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin', HOME=str(job)))
    if proc.returncode != 0:
        raise ValueError(tr(f'Compilation échouée, journal : {log}',
                            f'Build failed, log: {log}'))


def manage(action, args):
    # main.py holds control.lock for install, update, remove and rollback.
    mounted(DATA)
    if action in ('', 'list', 'installed'):
        for app in sorted(APPS.iterdir()) if APPS.is_dir() else []:
            if app.name.startswith('.') or app.is_symlink() or not (app / 'meta.json').is_file():
                continue
            current = app / 'current'
            print(f'{app.name:24}', current.resolve().name if current.is_symlink() else '-')
        return
    root()
    import app_service
    if action == 'run' and len(args) == 1:
        return app_service.manage(_name(args[0]), 'run')
    if action == 'service' and len(args) == 2 and args[1] in ('start', 'status', 'stop'):
        return app_service.manage(_name(args[0]), args[1])
    if action == 'install' and len(args) >= 1:
        name = args[1] if len(args) > 1 else Path(args[0]).name.replace('.tar', '')
        print(tr('Avertissement : code inconnu exécuté à la compilation.',
                 'Warning: unknown code is executed at build time.'))
        return build(name, args[0])
    require(len(args) == 1 and action in ('remove', 'rollback', 'update'),
            'source install|list|remove|rollback|update',
            'source install|list|remove|rollback|update')
    app = _name(args[0])
    app_service.idle(app)
    meta = app / 'meta.json'
    require(meta.is_file(), 'Application inconnue', 'Unknown application')
    if action == 'remove':
        shutil.rmtree(app)
        print(tr('Supprimé :', 'Removed:'), app.name)
        return
    if action in ('rollback', 'update'):
        record = json.loads(meta.read_text())
        if action == 'update':
            return build(app.name, record['source'])
        versions = [v for v in record.get('installed', [])
                    if (app / v).is_dir() and v != record.get('active')]
        require(versions, 'Aucune version de secours', 'No fallback version')
        target = sorted(versions)[-1]
        _activate(app, target, record)
        print(tr('Retour à', 'Rolled back to'), target)
