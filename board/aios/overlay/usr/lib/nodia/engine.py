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
from common import CFG, CURRENT, DATA, RUN, memory, mounted, read_json, require, root, run, save, tr
from models import check, manage

SETTINGS = CFG / "engine.json"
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


def config():
    total = memory()
    maximum = max(128, total - max(768, total // 4))
    cores = os.cpu_count() or 1
    defaults = dict(context=512, threads=min(cores, 4), port=8080, memory=maximum,
                    backend="auto", autostart="on")
    bounds = dict(context=(128, 32768), threads=(1, cores), port=(1024, 65535),
                  memory=(128, maximum))
    settings = read_json(SETTINGS)
    for key, (low, high) in bounds.items():
        defaults[key] = max(low, min(high, int(settings.get(key, defaults[key]))))
    if settings.get("autostart") == "off":
        defaults["autostart"] = "off"
    if settings.get("backend") in ("cpu", "vulkan", "auto"):
        defaults["backend"] = settings["backend"]
    return defaults, bounds


def configure(action, args):
    values, bounds = config()
    if action == "set":
        root()
        mounted(CFG.parent)
        require(len(args) == 2, "Exemple : ai set context 512", "Example: ai set context 512")
        key, value = args
        if key in bounds:
            low, high = bounds[key]
            value = int(value)
            require(low <= value <= high, f"Plage : {low}..{high}", f"Range: {low}..{high}")
        else:
            require((key == "autostart" and value in ("on", "off")) or
                    (key == "backend" and value in ("cpu", "vulkan", "auto")),
                    "Clé ou valeur invalide : voir aide ai", "Invalid key or value: see help ai")
        values[key] = value
        save(SETTINGS, json.dumps(values), 0o644)
        print(tr("Enregistré. Pour appliquer : ai restart", "Saved. To apply: ai restart"))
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
    print(tr("Moteur arrêté.", "Engine stopped."))


def launch(action, args):
    root()
    values, _ = config()
    if action == "boot" and (values["autostart"] == "off" or not CURRENT.is_file()):
        return
    if action in ("stop", "restart"):
        stop()
        if action == "stop":
            (RUN / "lan.key").unlink(missing_ok=True)
            return
    require(not members(), "Moteur déjà actif : ai stop", "Engine already active: ai stop")
    if action == "run" and args:
        manage("use", args)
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

    gpu = vulkan_gpu()
    mode = values["backend"]
    if mode == "vulkan":
        require(gpu is not None, "Aucun GPU Vulkan matériel détecté.", "No hardware Vulkan GPU detected.")
        use_vk = True
    elif mode == "auto":
        use_vk = gpu is not None
    else:
        use_vk = False

    def build_opts(vk):
        opts = ["-m", str(CURRENT.resolve()), "-ngl", "99" if vk else "0", "-t", str(values["threads"])]
        env = dict(PATH="/usr/bin:/bin", HOME="/home/aios", TERM=os.getenv("TERM", "vt100"))
        if not vk:
            env["GGML_VK_VISIBLE_DEVICES"] = ""
        return opts, env

    options, env = build_opts(use_vk)
    if action == "bench":
        run("llama-bench", *options, "-p", "8", "-n", "4", "-r", "1", preexec_fn=isolate, env=env)
        return
    options += ["-c", str(values["context"]), "--no-warmup"]
    if not use_vk:
        options += ["--load-mode", "mmap"]
    if action in ("run", "chat", "ask"):
        require(action != "ask" or args, 'ai ask "Bonjour"', 'ai ask "Hello"')
        tool = "llama-cli"
        if action == "ask":
            tool = "llama-completion"
            options += ["-p", " ".join(args), "-n", "32", "--temp", "0"]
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
        opts += ["-c", str(values["context"]), "--no-warmup", *extra,
                 "--host", bind, "--port", port, "--parallel", "1"]
        with open(os.open(LOG, os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_WRONLY, 0o640), "ab") as log:
            p = subprocess.Popen([SERVER, *opts], env=e, preexec_fn=isolate,
                                 start_new_session=True, stdin=subprocess.DEVNULL,
                                 stdout=log, stderr=subprocess.STDOUT)
        save(RUN / "port", port, 0o644)
        save(RUN / "backend", "vulkan" if vk else "cpu", 0o644)
        return p

    proc = start_server(use_vk)
    if action != "boot":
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
                tag = "vulkan" if use_vk else "cpu"
                print(f"HTTP OK | {tag} | PID {proc.pid} | {bind}:{port}")
                return
            time.sleep(.5)
    print(tr("Lancement", "Starting"), f"PID {proc.pid} | 127.0.0.1:{port} | ai test")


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
