"""Run installed apps without privileges. One volatile lock per supervisor."""
import fcntl
import os
from pathlib import Path
import select
import subprocess
import sys
import time

sys.path.insert(0, '/usr/lib/nodia')
from common import RUN, require, root, save, tr


def _lock(app):
    return RUN / ('app-' + app.name + '.lock')


def active(app):
    # A dead supervisor releases its lock, even after a crash or reboot.
    with _lock(app).open('a') as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
    return False


def idle(app):
    require(not active(app), 'Arrêtez le service avant de modifier cette application.',
            'Stop the service before changing this application.')


def _command(app, service):
    from source import _builder_ids
    uid, gid = _builder_ids()
    current = app / 'current'
    require(current.is_symlink() and current.resolve().parent == app,
            'Application non installée', 'Application not installed')
    script = current / ('service' if service else 'run')
    if not service and not script.exists():
        if (current / 'index.js').is_file():
            return current, uid, gid, ['/usr/bin/node', './index.js']
        programs = [p for p in (current / 'bin').glob('*') if p.is_file() and os.access(p, os.X_OK)]
        require(len(programs) == 1, 'Fournir un script exécutable « run ».',
                'Provide an executable “run” script.')
        script = programs[0]
    require(script.is_file() and os.access(script, os.X_OK),
            f'Script exécutable absent : {script.name}', f'Missing executable script: {script.name}')
    return current, uid, gid, [str(script)]


def launch(app, service):
    current, uid, gid, command = _command(app, service)
    # Pass the executable as an argument, never as shell source. A private PID
    # namespace also takes down descendants when its leader exits.
    wrapper = ('mount -t tmpfs -o size=1m tmpfs /cfg\n'
               'mount -t tmpfs -o size=1m tmpfs /data/models\n'
               'exec /usr/bin/setpriv --no-new-privs --clear-groups "$@"')
    env = dict(PATH=f'{current}/bin:/usr/bin:/bin:/usr/sbin:/sbin',
               HOME=str(current), TERM='dumb')
    modules = current / 'lib' / f'python{sys.version_info.major}.{sys.version_info.minor}' / 'site-packages'
    if modules.is_dir():
        env['PYTHONPATH'] = str(modules)
    # Only expose app-provided paths after dropping privileges.
    return subprocess.Popen(['/usr/bin/unshare', '-m', '--pid', '--mount-proc', '--fork',
                             '--kill-child', '/bin/sh', '-ec', wrapper, 'iaos',
                             f'--reuid={uid}', f'--regid={gid}', '--', '/usr/bin/env', '-i',
                             *(f'{key}={value}' for key, value in env.items()), *command],
                            cwd=current, env=dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin'))


def supervise(app, fd, notify):
    # Keep the inherited flock for the lifetime of the supervisor only.
    os.set_inheritable(fd, False)
    os.set_inheritable(notify, False)
    stop = _lock(app).with_suffix('.stop')
    event = _lock(app).with_suffix('.event')
    for attempt, delay in enumerate((0, 3, 10)):
        until = time.monotonic() + delay
        while time.monotonic() < until and not stop.exists():
            time.sleep(.2)
        if stop.exists():
            return
        try:
            proc = launch(app, True)
        except (OSError, ValueError, KeyError) as exc:
            save(event, f'{type(exc).__name__}: {exc}')
            return
        try:
            try:
                proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                save(event, f'PID {proc.pid}, {tr("relances", "retries")}: {attempt}')
                if notify is not None:
                    os.write(notify, b'1')
                    os.close(notify)
                    notify = None
            while proc.poll() is None and not stop.exists():
                time.sleep(.2)
            if stop.exists():
                save(event, tr('Arrêt demandé', 'Stop requested'))
                return
            save(event, f'{tr("Sortie", "Exit")} {proc.returncode}, {tr("relances", "retries")}: {attempt}')
            if proc.returncode == 0:
                return
        finally:
            if proc.poll() is None:
                proc.kill()  # unshare --kill-child tears down this namespace only
                proc.wait()


def manage(app, action):
    root()
    if action == 'run':
        with _lock(app).open('a') as handle:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            proc = launch(app, False)
            try:
                require(proc.wait() == 0, 'Échec de l’application', 'Application failed')
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
        return
    event = _lock(app).with_suffix('.event')
    if action == 'status':
        print(app.name, 'ON' if active(app) else 'OFF')
        if event.exists():
            print(event.read_text())
        return
    stop = _lock(app).with_suffix('.stop')
    if action == 'stop':
        stop.touch(mode=0o600)
        deadline = time.monotonic() + 5
        while active(app) and time.monotonic() < deadline:
            time.sleep(.1)
        idle(app)
        print(tr('Service arrêté :', 'Service stopped:'), app.name)
        return
    require(action == 'start', 'Action inconnue', 'Unknown action')
    _command(app, True)
    with _lock(app).open('a') as handle:
        idle(app)
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        stop.unlink(missing_ok=True)
        event.unlink(missing_ok=True)
        fd = handle.fileno()
        readfd, writefd = os.pipe()
        with os.fdopen(readfd, 'rb') as reader:
            try:
                proc = subprocess.Popen(['/usr/bin/python3', '-I', __file__, str(app), str(fd), str(writefd)],
                                        start_new_session=True, pass_fds=(fd, writefd), stdin=subprocess.DEVNULL,
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            finally:
                os.close(writefd)
            if not select.select([reader], [], [], 25)[0] or reader.read(1) != b'1':
                stop.touch(mode=0o600)
                reason = event.read_text() if event.exists() else tr('Délai dépassé', 'Timeout')
                raise ValueError(tr('Échec du démarrage : ', 'Start failed: ') + reason)
    print(tr('Supervision lancée :', 'Supervisor started:'), app.name, 'PID', proc.pid)


if __name__ == '__main__':
    supervise(Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]))
