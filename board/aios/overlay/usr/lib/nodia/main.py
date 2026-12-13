"""Command router for IAOs. Executed with isolated Python (-I)."""
import fcntl
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "/usr/lib/nodia")
from common import RUN, require, root, run, tr


def dispatch(cmd, argv):
    action, *args = argv or [""]
    if action in ("help", "--help", "-h", "aide"):
        from system import help_for
        return help_for(cmd)
    if cmd == "os" and not action:
        return run("menu")
    if cmd == "os":
        cmd = {"info": "hardware", "ip": "net", "ssh": "sshctl", "install": "install-os",
               "off": "poweroff", "models": "model"}.get(action, action)
        if cmd in ("reboot", "poweroff"):
            root()
            return run(cmd)
        if cmd in ("config", "menu", "status", "lang", "doctor", "accueil"):
            return run(cmd, *args)
        action, *args = args or [""]
    if cmd == "chat":
        cmd, action, args = "ai", "chat", argv
    if cmd == "model" or (cmd == "ai" and action in (
            "search", "recommend", "pull", "use", "rm", "list", "import", "verify")):
        from models import manage
        if action == "use":
            from engine import select_model
            return select_model(args)
        return manage(action or "list", args)
    if cmd in ("ai", "engine", "api"):
        from engine import LOG, api, configure, launch
        if action in ("config", "set", "estimate", "profile", "reset"):
            return configure(action, args)
        if action == "logs":
            require(LOG.exists(), "Aucun journal IA.", "No AI logs.")
            return run("tail", "-n", "40", LOG)
        if action in ("version", "list") or (cmd == "engine" and not action):
            return run("llama-server", "--version")
        if action == "monitor":
            return dispatch("monitor", args)
        if cmd == "api" or action in ("status", "stats", "test", "info", "models", ""):
            return api(action or "status", args)
        require(action in ("start", "stop", "restart", "boot", "chat", "run", "ask", "bench", "tune", "retest"),
                "Voir aide ai", "See help ai")
        return launch(action, args)
    if cmd in ("net", "wifi"):
        from network import network
        return network(cmd, action, args)
    if cmd == "app":
        from source import manage
        return manage(action or 'list', args)
    if cmd in ("install-os", "update"):
        from storage import storage
        return storage(cmd, action, args)
    from system import system
    return system(cmd, action, args)


if __name__ == "__main__":
    try:
        # Serialise only mutations; diagnostics remain usable during large transfers.
        if os.geteuid() == 0:
            RUN.mkdir(mode=0o755, exist_ok=True)
            app_update = sys.argv[1:3] == ['app', 'update'] or sys.argv[1:4] == ['os', 'app', 'update']
            if app_update or 'rate' in sys.argv[1:-1] or any(
                   a in ("start", "stop", "restart", "boot", "set", "reset", "pull", "import",
                         "use", "rm", "remove", "mmproj", "apply", "install", "run", "chat", "ask",
                         "bench", "tune", "retest", "confirm", "rollback", "install-os", "lan", "local", "disk", "swap",
                         "password", "paste", "https", "key", "dhcp", "static", "hostname", "adapter", "country", "timezone",
                         "open", "personal", "enterprise", "connect", "disconnect", "forget", "priority")
                   for a in sys.argv[1:]):
                lock = (RUN / "control.lock").open("a")
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        dispatch(sys.argv[1], sys.argv[2:])
    except (ValueError, OSError, subprocess.SubprocessError, EOFError, KeyError) as exc:
        sys.exit(f"IAOs: {exc}")
    except KeyboardInterrupt:
        sys.exit(130)
