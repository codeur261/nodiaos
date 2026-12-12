"""Machine-local sudo password. Only the admin hash persists across slots."""
import getpass
import os
from pathlib import Path
import pwd
import re
import subprocess
import sys
import warnings

sys.path.insert(0, '/usr/lib/nodia')
from common import CFG, mounted, require, root, run, save, tr

HASH = CFG / 'admin.hash'
SHADOW = Path('/etc/shadow')
RUNTIME = Path('/run/aios-shadow')


def activate(value, *, persist=False):
    # Rebuild from the current slot's account database, never a previous
    # version of /etc/shadow. Mount only this file, keeping /etc read-only.
    require(re.fullmatch(r'\$y\$[./a-zA-Z0-9]+\$[./a-zA-Z0-9]+\$[./a-zA-Z0-9]+', value),
            'Empreinte admin invalide', 'Invalid admin password hash')
    lines = SHADOW.read_text().splitlines()
    index, = [i for i, line in enumerate(lines) if line.startswith('admin:')]
    fields = lines[index].split(':')
    fields[1] = value
    lines[index] = ':'.join(fields)
    previous = HASH.read_text() if HASH.exists() else None
    bound = RUNTIME.exists() and RUNTIME.samefile(SHADOW)
    staged = RUNTIME.with_suffix('.next')
    save(staged, '\n'.join(lines) + '\n')
    try:
        if bound:
            run('umount', SHADOW)
        run('mount', '-o', 'bind', staged, SHADOW)
        require(staged.samefile(SHADOW), 'Activation admin impossible', 'Admin activation failed')
        if persist:
            save(HASH, value + '\n')
        staged.replace(RUNTIME)
    except BaseException:
        # Keep the previous inode available until *both* changes succeed.
        # A directory fsync can fail even after save() has renamed the file.
        if staged.samefile(SHADOW):
            run('umount', SHADOW)
        if bound and not RUNTIME.samefile(SHADOW):
            run('mount', '-o', 'bind', RUNTIME, SHADOW)
        if persist and HASH.exists() and HASH.read_text() != previous:
            if previous is None:
                HASH.unlink()
            else:
                save(HASH, previous)
        raise
    finally:
        staged.unlink(missing_ok=True)


def change_password():
    root()
    mounted(CFG.parent)
    require(sys.stdin.isatty() and re.fullmatch(r'/dev/ttyS?[0-9]+', os.ttyname(0))
            and not Path('/run/aios-live').exists(),
            'Console du système installé requise', 'Use the installed system console')
    with warnings.catch_warnings():
        warnings.simplefilter('error', getpass.GetPassWarning)
        try:
            first = getpass.getpass(tr('Mot de passe sudo (12 caractères minimum) : ', 'Sudo password (12 characters minimum): '))
            require(12 <= len(first) and len(first.encode()) <= 128 and first.isprintable(),
                    'Mot de passe invalide', 'Invalid password')
            require(first == getpass.getpass(tr('Confirmer : ', 'Confirm: ')),
                    'Mots de passe différents', 'Passwords do not match')
        except getpass.GetPassWarning:
            raise ValueError(tr('Saisie masquée indisponible', 'Hidden input unavailable')) from None
    value = subprocess.check_output(['/usr/bin/mkpasswd', '-m', 'yescrypt', '-s'],
                                    input=(first + '\n').encode()).decode().strip()
    activate(value, persist=True)
    print(tr('Mot de passe admin enregistré. SSH reste réservé aux clés.',
             'Admin password saved. SSH remains key-only.'))


if __name__ == '__main__':
    try:
        root()
        mounted(CFG.parent)
        require(pwd.getpwnam('admin').pw_uid != 0, 'Compte admin invalide', 'Invalid admin account')
        if HASH.exists():
            activate(HASH.read_text().strip())
    except (OSError, KeyError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f'IAOs admin: {error}')
