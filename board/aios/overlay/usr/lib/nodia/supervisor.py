"""Watch one server by pidfd. Restart only while its launch token is current."""
import fcntl
import os
from pathlib import Path
import secrets
import select
import subprocess
import sys
import time

sys.path.insert(0, '/usr/lib/nodia')
from common import RUN, save, tr

TOKEN = RUN / 'watch'
REASON = RUN / 'last-event'
EVENTS = Path('/sys/fs/cgroup/nodia/memory.events')
DELAYS = (3, 10)


def oom_count():
    return int(dict(line.split() for line in EVENTS.read_text().splitlines())['oom_kill'])


def cancel():
    TOKEN.unlink(missing_ok=True)


def watch(proc, count, baseline, boot):
    token = secrets.token_hex(16)
    save(TOKEN, token)
    if not count:
        REASON.unlink(missing_ok=True)
    with os.fdopen(os.pidfd_open(proc.pid), 'rb') as fd, (RUN / 'watch-error').open('w') as log:
        watcher = subprocess.Popen(['/usr/bin/python3', '-I', __file__, token, str(fd.fileno()),
                                    str(count), str(baseline), str(int(boot))],
                                   pass_fds=(fd.fileno(),), start_new_session=True,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=log)
        save(RUN / 'watch.pid', str(watcher.pid), 0o644)


def event(text):
    save(REASON, text + '\n', 0o644)


def current(token):
    return TOKEN.is_file() and TOKEN.read_text() == token


def supervise(token, fd, count, baseline, boot):
    import engine
    poll = select.poll()
    poll.register(fd, select.POLLIN)
    timeout = False
    if boot and current(token):
        port = (RUN / 'port').read_text().strip()
        base, tls = engine.sharing.endpoint(port)
        for _ in range(60):
            if poll.poll(500) or not current(token):
                break
            probe = subprocess.run(['curl', '--noproxy', '*', '-fs', '--max-time', '1',
                                    *tls, base + '/health'], capture_output=True)
            if probe.returncode == 0 and b'"ok"' in probe.stdout:
                break
        else:
            timeout = True
    if not timeout:
        poll.poll()
    with (RUN / 'control.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not current(token):
            return
        engine.sharing.firewall()
        backend = (RUN / 'backend').read_text().strip()
        if timeout:
            engine.stop()
            save(TOKEN, token)
        if oom_count() > baseline:
            event(tr("Mémoire épuisée : arrêt sans relance.", "Out of memory: stopped without retry."))
            cancel()
            return
        if count >= len(DELAYS):
            event(tr("Échecs répétés : arrêt après deux relances.", "Repeated failures: stopped after two retries."))
            cancel()
            return
        reason = tr('Délai dépassé', 'Timeout') if timeout else tr('Arrêt inattendu', 'Unexpected exit')
        for attempt in range(count + 1, len(DELAYS) + 1):
            delay = DELAYS[attempt - 1]
            event(f'{reason} ({backend}) | ' + tr('relance', 'retry') + f' {attempt}/2, {delay} s')
            fcntl.flock(lock, fcntl.LOCK_UN)
            time.sleep(delay)
            fcntl.flock(lock, fcntl.LOCK_EX)
            if not current(token) or engine.members():
                return
            values = engine.config()[0]
            if values['backend'] == 'auto':
                values['backend'] = 'cpu'
            try:
                engine.launch('start', [], values, attempt=attempt)
            except (OSError, KeyError, ValueError, subprocess.SubprocessError):
                if oom_count() > baseline or engine.members() or attempt == len(DELAYS):
                    cancel()
                    event(tr('Échec de la relance. Voir ai logs.', 'Retry failed. See ai logs.'))
                    return
                save(TOKEN, token)
                reason = tr('Échec au démarrage', 'Startup failed')
                continue
            event(f'{reason} ({backend}) | ' + tr('relancé', 'restarted') + f' {attempt}/2')
            return


if __name__ == '__main__':
    try:
        supervise(sys.argv[1], *map(int, sys.argv[2:]))
    except Exception as exc:
        with (RUN / 'control.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if current(sys.argv[1]):
                event(tr('Supervision interrompue : ', 'Supervision interrupted: ') + type(exc).__name__)
                cancel()
        raise
