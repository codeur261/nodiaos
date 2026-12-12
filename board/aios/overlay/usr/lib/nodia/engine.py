"""CPU engine control, using the kernel's cgroup membership as process identity."""
import json
import os
import pwd
import resource
import select
import signal
import subprocess
import time
import secrets
from disk_swap import NAME, active as swap_active
from pathlib import Path
from common import CFG, CURRENT, DATA, RUN, mounted, read_json, require, root, run, save, tr
from models import check, manage
from gguf import report
from profiles import GLOBAL, SETTINGS, check_settings, config, options as runtime_options, parse, profile_path

CG = Path("/sys/fs/cgroup")
GROUP = CG / "nodia"
LOG = DATA / "logs/llama-server.log"
SERVER = "/usr/bin/llama-server"
LAN_KEY = CFG / "api.key"
MIB = 1024**2


def vulkan_gpu():
    """Return the first hardware Vulkan GPU name, excluding software devices."""
    if not Path("/usr/bin/vulkaninfo").is_file():
        return None
    res = subprocess.run(["vulkaninfo", "--summary"], capture_output=True, text=True, timeout=10)
    if res.returncode != 0:
        return None
    name, kind = None, None
    for line in res.stdout.splitlines():
        s = line.strip()
        if s.startswith("deviceType"):
            kind = s.split("=", 1)[1].strip()
        elif s.startswith("deviceName"):
            name = s.split("=", 1)[1].strip()
            low = name.lower()
            if kind in ("PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU", "PHYSICAL_DEVICE_TYPE_DISCRETE_GPU") and not any(
                sw in low for sw in ("llvmpipe", "lavapipe", "swiftshader", "software")
            ):
                return name
            name, kind = None, None
    return None


def configure(action, args):
    values, bounds = config()
    if action == 'estimate':
        info = check_settings(values)
        require(info, 'Sélectionnez un modèle', 'Select a model')
        return report(info, values)
    if action in ('set', 'reset'):
        root()
        mounted(CFG.parent)
        global_scope = bool(args and args[0] == '--global')
        if global_scope:
            args = args[1:]
        require(len(args) == (2 if action == 'set' else 0), 'Voir aide ai', 'See help ai')
        if not CURRENT.is_file() or global_scope or (args and args[0] in GLOBAL):
            path = SETTINGS
        else:
            path = profile_path()
        before = path.read_text() if path.exists() else None
        updated = read_json(path) if action == 'set' else {}
        if action == 'set':
            key, value = args
            for name in (('kv-k', 'kv-v') if key == 'kv' else (key,)):
                updated[name] = parse(name, value, bounds)
        # Validate before touching the live service. Do not publish the file
        # until a running server has accepted the candidate configuration.
        candidate, _ = config(replace=(path, updated))
        info = check_settings(candidate)
        if info:
            report(info, candidate)
        restart = bool(members()) and candidate != values
        try:
            if restart:
                launch('restart', [], candidate)
            save(path, json.dumps(updated), 0o644)
        except (OSError, ValueError, KeyError, subprocess.SubprocessError, KeyboardInterrupt):
            if before is None:
                path.unlink(missing_ok=True)
            else:
                save(path, before, 0o644)
            if restart:
                print(tr('Retour aux réglages précédents', 'Restoring previous settings'), flush=True)
                launch('restart', [], values)
            raise
        values = candidate
        print(tr('Enregistré :', 'Saved:'), 'global' if path == SETTINGS else CURRENT.resolve().name)
    if action == 'profile':
        print('global:', json.dumps(read_json(SETTINGS), sort_keys=True))
        if CURRENT.is_file():
            print(CURRENT.resolve().name, json.dumps(read_json(profile_path()), sort_keys=True))
    for key, value in values.items():
        print(f"{key:12} {value}")
    print(f"{'swap':12} {(DATA / NAME).stat().st_size // MIB if swap_active() else 0} MiB")
    gpu = vulkan_gpu()
    print(f"{'vulkan_gpu':12} {gpu or '-'}")


def members():
    procs = GROUP / "cgroup.procs"
    return [int(p) for p in procs.read_text().split()] if procs.exists() else []


def prepare(limit):
    if not (CG / "cgroup.controllers").exists():
        run("mount", "-t", "cgroup2", "none", CG)
    (CG / "cgroup.subtree_control").write_text("+memory")
    GROUP.mkdir(exist_ok=True)
    (GROUP / "memory.max").write_text(str(limit * MIB))
    (GROUP / "memory.high").write_text(str(limit * MIB * 9 // 10))
    swap_limit = GROUP / "memory.swap.max"
    swap = (DATA / NAME).stat().st_size // MIB if swap_active() else 0
    if swap_limit.exists():
        swap_limit.write_text(str(swap * MIB))
    (GROUP / "memory.oom.group").write_text("1")


def stop():
    for pid in members():
        try:
            with os.fdopen(os.pidfd_open(pid), "rb") as fd:
                if pid not in members():
                    continue
                signal.pidfd_send_signal(fd.fileno(), signal.SIGTERM)
                poll = select.poll()
                poll.register(fd, select.POLLIN)
                if not poll.poll(5000):
                    signal.pidfd_send_signal(fd.fileno(), signal.SIGKILL)
                    poll.poll(2000)
        except ProcessLookupError:
            pass
    require(not members(), "Arrêt incomplet.", "Incomplete shutdown.")
    (RUN / "port").unlink(missing_ok=True)
    (RUN / "backend").unlink(missing_ok=True)
    print(tr("Moteur arrêté.", "Engine stopped."))


def launch(action, args, candidate=None):
    root()
    if action == 'stop':
        stop()
        (RUN / 'lan.key').unlink(missing_ok=True)
        return
    if action == 'run' and args:
        require(not members(), 'Moteur déjà actif : ai stop', 'Engine already active: ai stop')
        manage('use', args)
    values = candidate or config()[0]
    if action == "boot" and (values["autostart"] == "off" or not CURRENT.is_file()):
        return
    check_settings(values)
    if action == "restart":
        stop()
    require(not members(), "Moteur déjà actif : ai stop", "Engine already active: ai stop")
    mounted(DATA)
    require(CURRENT.is_file(), "Aucun modèle actif. Tapez : aide model",
            "No active model. Type: help model")
    check(CURRENT)
    prepare(values["memory"])
    account = pwd.getpwnam("aios")

    def isolate():
        (GROUP / "cgroup.procs").write_text(str(os.getpid()))
        os.initgroups(account.pw_name, account.pw_gid)
        os.setgid(account.pw_gid)
        os.setuid(account.pw_uid)
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        resource.setrlimit(resource.RLIMIT_FSIZE, (8*1024**2, 8*1024**2))

    mode = values["backend"]
    gpu = None if mode == 'cpu' else vulkan_gpu()
    if mode == "vulkan":
        require(gpu is not None, "Aucun GPU Vulkan matériel détecté.", "No hardware Vulkan GPU detected.")
        use_vk = True
    elif mode == "auto":
        use_vk = gpu is not None
    else:
        use_vk = False

    def build_opts(vk):
        opts = ["-m", str(CURRENT.resolve()), "-ngl", str(values['gpu-layers']) if vk else "0", "-t", str(values["threads"])]
        env = dict(PATH="/usr/bin:/bin", HOME="/home/aios", TERM=os.getenv("TERM", "vt100"))
        if not vk:
            env["GGML_VK_VISIBLE_DEVICES"] = ""
        return opts, env

    options, env = build_opts(use_vk)
    if action == "bench":
        run("llama-bench", *options, "-p", "8", "-n", "4", "-r", "1", preexec_fn=isolate, env=env)
        return
    options += runtime_options(values, server=False)
    if not use_vk:
        options += ["--load-mode", "mmap"]
    if action in ("run", "chat", "ask"):
        require(action != "ask" or args, 'ai ask "Bonjour"', 'ai ask "Hello"')
        tool = "llama-cli"
        if action == "ask":
            tool = "llama-completion"
            options += ["-p", " ".join(args)]
        else:
            options.append("-cnv")
        run(tool, *options, preexec_fn=isolate, env=env)
        return
    port = str(values["port"])
    bind = "127.0.0.1"
    extra = []
    if (CFG / "api.lan").is_file():
        require(LAN_KEY.is_file() and len(LAN_KEY.read_text().strip()) == 64,
                "Clé API absente : api local", "Missing API key: api local")
        bind = "0.0.0.0"
        key = RUN / "lan.key"
        save(key, LAN_KEY.read_text())
        os.chown(key, account.pw_uid, account.pw_gid)
        extra += ["--api-key-file", str(key)]
    else:
        (RUN / "lan.key").unlink(missing_ok=True)
    if LOG.exists() and LOG.stat().st_size > 1024**2:
        LOG.replace(LOG.with_suffix(".log.1"))

    def start_server(vk):
        opts, e = build_opts(vk)
        if not vk:
            opts += ["--load-mode", "mmap"]
        opts += runtime_options(values, server=True)
        opts += [*extra, "--host", bind, "--port", port]
        with open(os.open(LOG, os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_WRONLY, 0o640), "ab") as log:
            p = subprocess.Popen([SERVER, *opts], env=e, preexec_fn=isolate,
                                 start_new_session=True, stdin=subprocess.DEVNULL,
                                 stdout=log, stderr=subprocess.STDOUT)
        save(RUN / "port", port, 0o644)
        save(RUN / "backend", "vulkan" if vk else "cpu", 0o644)
        return p

    proc = start_server(use_vk)
    if action != "boot":
        try:
            return wait_ready(proc, use_vk, mode, start_server, port, bind, values, extra)
        except (OSError, ValueError, KeyError, subprocess.SubprocessError, KeyboardInterrupt):
            stop()
            raise
    print(tr("Lancement", "Starting"), f"PID {proc.pid} | {bind}:{port} | ai test")


def wait_ready(proc, use_vk, mode, start_server, port, bind, values, extra):
    if proc is not None:
        for _ in range(60):
            if proc.poll() is not None:
                if use_vk and mode == "auto":
                    with open(LOG, "ab") as log:
                        log.write(b"AIOS: Vulkan startup failed, falling back to CPU\n")
                    use_vk = False
                    proc = start_server(False)
                    continue
                require(False, "Échec : ai logs", "Failed: ai logs")
            probe = subprocess.run(["curl", "--noproxy", "*", "-fs", "--max-time", "1",
                                    f"http://127.0.0.1:{port}/health"], capture_output=True)
            if probe.returncode == 0 and b'"ok"' in probe.stdout and proc.poll() is None:
                request = ['curl', '--noproxy', '*', '-fsS', '--max-time', '5']
                header = None
                if extra:
                    request += ['-H', '@-']
                    header = ('Authorization: Bearer ' + LAN_KEY.read_text().strip() + '\n').encode()
                props = json.loads(subprocess.check_output(
                    [*request, f'http://127.0.0.1:{port}/props'], input=header))
                loaded = props['default_generation_settings']['n_ctx']
                require(loaded == values['context'] and props['total_slots'] == values['parallel'],
                        'Contexte ou parallélisme non appliqué', 'Requested context or slots not applied')
                tag = "vulkan" if use_vk else "cpu"
                print(f"HTTP OK | {tag} | PID {proc.pid} | {bind}:{port} | context={loaded} x {props['total_slots']}")
                return
            time.sleep(.5)
        raise ValueError(tr('Délai HTTP dépassé : ai logs', 'HTTP timeout: ai logs'))


def api(action, args):
    if action in ("lan", "local", "key"):
        root()
        mounted(CFG.parent)
        if action == "key":
            require(LAN_KEY.exists(), "Activez api lan", "Enable api lan")
            print(LAN_KEY.read_text().strip())
            return
        if action == "lan":
            from common import confirm
            confirm(tr("Activer HTTP sur toutes les interfaces IPv4 (réseau de confiance uniquement) ?",
                       "Enable HTTP on all IPv4 interfaces (trusted network only)?"))
            if not LAN_KEY.exists():
                save(LAN_KEY, secrets.token_hex(32) + "\n")
            save(CFG / "api.lan", "1\n")
            print(tr("Accès LAN activé. Voir : api key", "LAN enabled. See: api key"))
        else:
            (CFG / "api.lan").unlink(missing_ok=True)
            print("localhost")
        if CURRENT.exists() or members():
            launch("restart", [])
        return
    if action in ("start", "stop", "restart"):
        return launch(action, [])
    port = (RUN / "port").read_text() if (RUN / "port").exists() else str(config()[0]["port"])
    base = f"http://127.0.0.1:{port}"
    if action in ("info", "status"):
        active_backend = (RUN / "backend").read_text().strip() if (RUN / "backend").exists() else "-"
        print(base, f"backend={active_backend}", "PID:", members() or "-", flush=True)
        if (CFG / "api.lan").exists():
            print(f"LAN IPv4 :{port}/v1 | net ip | api key", flush=True)
        if not members():
            print(tr("Serveur au repos.", "Server idle."))
            return
        action = "test"
    require(members(), "Serveur arrêté : ai start", "Server stopped: ai start")
    opts = ["curl", "--noproxy", "*", "--fail-with-body", "-sS", "--max-time", "120"]
    auth = None
    if (RUN / "lan.key").is_file():
        opts.extend(["-H", "@-"])
        auth = ("Authorization: Bearer " + (RUN / "lan.key").read_text().strip() + "\n").encode()
    if action == "models":
        run(*opts, base + "/v1/models", input=auth)
    elif action == "test" and not args:
        run(*opts, base + "/health", input=auth)
    else:
        require(action in ("ask", "test") and args, "Voir aide api", "See help api")
        result = run(*opts, "--json", json.dumps({"prompt": " ".join(args), "n_predict": 8,
                                                  "temperature": 0}), base + "/completion",
                     stdout=subprocess.PIPE, input=auth)
        reply = json.loads(result.stdout)
        print(reply["content"])
        print("tokens:", reply["tokens_predicted"])
    print()
