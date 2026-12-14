"""CPU engine control, using the kernel's cgroup membership as process identity."""
import json
import math
import os
import pwd
import resource
import select
import signal
import subprocess
import time
import sharing
import supervisor
import performance
from disk_swap import NAME, active as swap_active
from pathlib import Path
from common import CFG, CURRENT, DATA, RUN, mounted, read_json, require, root, run, save, tr
from models import check, manage, projector, set_current
from gguf import estimate, report
from profiles import GLOBAL, SETTINGS, check_settings, config, options as runtime_options, parse, profile_path

CG = Path("/sys/fs/cgroup")
GROUP = CG / "nodia"
LOG = DATA / "logs/llama-server.log"
SERVER = "/usr/bin/llama-server"
MIB = 1024**2


def vulkan_gpu():
    """Return the first hardware Vulkan GPU name, excluding software devices."""
    if not Path("/usr/bin/vulkaninfo").is_file():
        return None
    try:
        res = subprocess.run(["vulkaninfo", "--summary"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if res.returncode != 0:
        return None
    devices = []
    for line in res.stdout.splitlines():
        s = line.strip()
        if s.startswith("GPU") and s.endswith(':') and s[3:-1].isdigit():
            devices.append(dict(index=int(s[3:-1])))
        elif devices and '=' in s:
            key, value = s.split('=', 1)
            devices[-1][key.strip()] = value.strip()
    for device in devices:
        kind = device.get('deviceType', '')
        name = device.get('deviceName', '').lower()
        vendor = device.get('vendorID', '').lower()
        # NVIDIA is not supported for acceleration in V1.1 (nouveau/proprietary
        # ICD absent): never select it, fall back to CPU.
        if (kind in ("PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU", "PHYSICAL_DEVICE_TYPE_DISCRETE_GPU")
                and name and vendor != '0x10de' and 'nvidia' not in name
                and not any(sw in name for sw in ("llvmpipe", "lavapipe", "swiftshader", "software"))):
            return device
    return None


def configure(action, args):
    values, bounds = config()
    if action == 'estimate':
        info = check_settings(values, enforce_memory=False)
        require(info, 'Sélectionnez un modèle', 'Select a model')
        report(info, values)
        proj = projector(CURRENT.resolve())
        if proj is not None:
            print(tr('Projecteur multimodal :', 'Multimodal projector:'),
                  f"{proj.stat().st_size/MIB:.2f} MiB")
        return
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
    print(f"{'vulkan_gpu':12} {gpu['deviceName'] if gpu else '-'}")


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
    supervisor.cancel()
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
    sharing.firewall()
    (RUN / "port").unlink(missing_ok=True)
    (RUN / "backend").unlink(missing_ok=True)
    print(tr("Moteur arrêté.", "Engine stopped."))


def select_model(args, *, serve=True):
    root()
    previous = CURRENT.readlink() if CURRENT.is_symlink() else None
    running = bool(members())
    manage('use', args)
    try:
        values, _ = config()
        check_settings(values)
        if serve and (running or values['autostart'] == 'on'):
            launch('restart', [], values)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError, KeyboardInterrupt):
        set_current(previous)
        print(tr('Sélection précédente restaurée', 'Previous selection restored'), flush=True)
        if running and not members():
            launch('start', [])
        raise


def launch(action, args, candidate=None, *, attempt=0):
    root()
    if action in ('tune', 'retest'):
        mounted(CFG.parent)
        require(CURRENT.is_file(), 'Sélectionnez un modèle', 'Select a model')
        values = config()[0]
        running = bool(members())
        path = profile_path()
        before = read_json(path)
        stop()
        try:
            if action == 'tune':
                changes = launch('measure', [], values)
                print(tr('Profil mesuré :', 'Measured profile:'), changes, flush=True)
                save(path, json.dumps({**before, **changes}), 0o644)
            launch('compare', [], config()[0])
            if running:
                launch('start', [])
        except (OSError, ValueError, KeyError, subprocess.SubprocessError, KeyboardInterrupt):
            if action == 'tune':
                save(path, json.dumps(before), 0o644)
            if running and not members():
                launch('start', [], values)
            raise
        return
    if action == 'stop':
        stop()
        sharing.clear()
        return
    if action == 'run' and args:
        require(not members(), 'Moteur déjà actif : ai stop', 'Engine already active: ai stop')
        select_model(args, serve=False)
    values = candidate or config()[0]
    if action == "boot" and (values["autostart"] == "off" or not CURRENT.is_file()):
        return
    check_settings(values)
    if action == "restart":
        stop()
    require(not members(), "Moteur déjà actif : ai stop", "Engine already active: ai stop")
    supervisor.cancel()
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
    gpu = None if mode == 'cpu' and action != 'compare' else vulkan_gpu()
    if mode == "vulkan":
        require(gpu is not None, "Aucun GPU Vulkan matériel détecté.", "No hardware Vulkan GPU detected.")
        use_vk = True
    elif mode == "auto":
        use_vk = gpu is not None
    else:
        use_vk = False

    def build_opts(vk, settings=values):
        opts = ["-m", str(CURRENT.resolve()), "-ngl", str(settings['gpu-layers']) if vk else "0", "-t", str(settings["threads"])]
        proj = projector(CURRENT.resolve())
        if proj is not None:
            opts += ["--mmproj", str(proj)]
        env = dict(PATH="/usr/bin:/bin", HOME="/home/aios", TERM=os.getenv("TERM", "vt100"))
        env["GGML_VK_VISIBLE_DEVICES"] = str(gpu['index']) if vk else ""
        return opts, env

    if action == 'measure':
        return performance.tune(values, build_opts, isolate)
    if action == 'compare':
        performance.select(values, gpu, build_opts, isolate, force=True)
        return
    if mode == 'auto' and (gpu or profile_path().with_suffix('.bench.json').exists()):
        use_vk = performance.select(values, gpu, build_opts, isolate)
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
    bind, extra = sharing.options(account)
    if LOG.exists() and LOG.stat().st_size > 1024**2:
        LOG.replace(LOG.with_suffix(".log.1"))

    def start_server(vk):
        opts, e = build_opts(vk)
        if not vk:
            opts += ["--load-mode", "mmap"]
        opts += runtime_options(values, server=True)
        opts += [*extra, "--host", bind, "--port", port]
        if values['embeddings'] != 'on':
            opts += ["--ui", "--path", "/usr/lib/nodia/web"]
        with open(os.open(LOG, os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_WRONLY, 0o640), "ab") as log:
            log.write(b"=== launch ===\n")
            log.flush()  # the marker must reach the fd before the child writes
            p = subprocess.Popen([SERVER, *opts], env=e, preexec_fn=isolate,
                                 start_new_session=True, stdin=subprocess.DEVNULL,
                                 stdout=log, stderr=subprocess.STDOUT)
        save(RUN / "port", port, 0o644)
        save(RUN / "backend", "vulkan" if vk else "cpu", 0o644)
        return p

    baseline = supervisor.oom_count()
    try:
        sharing.firewall(port if extra else None)
        proc = start_server(use_vk)
        if action != "boot":
            proc = wait_ready(proc, use_vk, mode, start_server, port, bind, values, extra)
        else:
            print(tr("Lancement", "Starting"), f"PID {proc.pid} | {bind}:{port} | ai test")
        supervisor.watch(proc, attempt, baseline, action == 'boot')
    except (OSError, ValueError, KeyError, subprocess.SubprocessError, KeyboardInterrupt):
        stop()
        raise


def wait_ready(proc, use_vk, mode, start_server, port, bind, values, extra):
    base, tls = sharing.endpoint(port)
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
                                    *tls, base + '/health'], capture_output=True)
            if probe.returncode == 0 and b'"ok"' in probe.stdout and proc.poll() is None:
                request = ['curl', '--noproxy', '*', '-fsS', '--max-time', '5']
                header = None
                if extra:
                    request += ['-H', '@-']
                    header = sharing.header()
                props = json.loads(subprocess.check_output(
                    [*request, *tls, base + '/props'], input=header))
                loaded = props['default_generation_settings']['n_ctx']
                require(loaded == values['context'] and props['total_slots'] == values['parallel'],
                        'Contexte ou parallélisme non appliqué', 'Requested context or slots not applied')
                tag = "vulkan" if use_vk else "cpu"
                print(f"HTTP OK | {tag} | PID {proc.pid} | {bind}:{port} | context={loaded} x {props['total_slots']}")
                return proc
            time.sleep(.5)
        raise ValueError(tr('Délai HTTP dépassé : ai logs', 'HTTP timeout: ai logs'))


def api(action, args):
    if action in ("lan", "local", "key", "keys", "https", "certificate"):
        return sharing.configure(action, args)
    if action in ("start", "stop", "restart"):
        return launch(action, [])
    port = (RUN / "port").read_text() if (RUN / "port").exists() else str(config()[0]["port"])
    base, tls = sharing.endpoint(port)
    if action in ("info", "status"):
        active_backend = (RUN / "backend").read_text().strip() if (RUN / "backend").exists() else "-"
        print(base, f"backend={active_backend}", "PID:", members() or "-", flush=True)
        if supervisor.REASON.is_file():
            print(supervisor.REASON.read_text().strip(), flush=True)
        if members():
            pidfile = RUN / 'watch.pid'
            watched = False
            if pidfile.exists():
                try:
                    cmdline = (Path('/proc') / pidfile.read_text().strip() / 'cmdline').read_bytes().split(b'\0')
                    watched = os.fsencode(supervisor.__file__) in cmdline
                except OSError:
                    pass
            print(tr('Supervision :', 'Supervision:'), 'ON' if watched else 'OFF', flush=True)
        if (CFG / "api.lan").exists():
            print(f"LAN IPv4 :{port}/v1 | net ip | api key", flush=True)
        if not members():
            print(tr("Serveur au repos.", "Server idle."))
            return
        action = "test"
    require(members(), "Serveur arrêté : ai start", "Server stopped: ai start")
    opts = ["curl", "--noproxy", "*", "--fail-with-body", "-sS", "--max-time", "120", *tls]
    auth = None
    if (RUN / "lan.key").is_file():
        opts.extend(["-H", "@-"])
        auth = sharing.header()
    if action == 'web':
        require(config()[0]['embeddings'] != 'on',
                'Mode embeddings : interface de discussion indisponible',
                'Embeddings mode: chat interface unavailable')
        page = run(*opts, base + '/', stdout=subprocess.PIPE, input=auth)
        require(b'Nodia Studio' in page.stdout, 'Interface indisponible', 'Interface unavailable')
        print(tr('Interface web :', 'Web interface:'), base + '/')
        if sharing.ACTIVE.exists():
            print(tr('Depuis le LAN : remplacer 127.0.0.1 par l’IPv4 du serveur. Clé API requise.',
                     'From the LAN: replace 127.0.0.1 with the server IPv4. API key required.'))
            run('ip', '-br', '-4', 'addr')
    elif action == 'stats':
        props = json.loads(subprocess.check_output([*opts, base + '/props'], input=auth))
        loaded = props['default_generation_settings']['n_ctx']
        print(f"context={loaded} x {props['total_slots']}")
        if props.get('is_sleeping'):
            print(tr('Modèle déchargé pour inactivité', 'Model unloaded after idle timeout'))
            return
        data = subprocess.check_output([*opts, base + '/metrics'], input=auth).decode()
        metrics = {key: float(val) for key, val in
                   (line.split() for line in data.splitlines() if line.startswith('llamacpp:'))}
        elapsed = metrics['llamacpp:tokens_predicted_seconds_total']
        total = int(metrics['llamacpp:tokens_predicted_total'])
        print(tr('Débit moyen :', 'Average throughput:'), round(total / elapsed, 2) if elapsed > 0 else '-',
              'tokens/s |', total, 'tokens')
        print(tr('En cours :', 'Processing:'), int(metrics['llamacpp:requests_processing']),
              '|', tr('En attente :', 'Queued:'), int(metrics['llamacpp:requests_deferred']))
        print(tr('Tokens réutilisés :', 'Reused tokens:'), int(metrics['llamacpp:prompt_tokens_cached_total']))
        values, _ = config()
        info = check_settings(values, enforce_memory=False)
        plan = estimate(info, values) if info else None
        if plan:
            print(tr('KV estimé :', 'KV estimate:'), f"{plan['kv']/MIB:.2f} MiB")
        actual = '-'
        if LOG.exists():
            lines = LOG.read_text(errors='replace').splitlines()
            marker = None
            for idx, line in enumerate(lines):
                if line.strip() == '=== launch ===':
                    marker = idx
            if marker is not None:  # no marker: no trustworthy current KV
                for line in reversed(lines[marker + 1:]):
                    if 'llama_kv_cache: size =' in line:
                        actual = line.split('size =', 1)[1].split('MiB')[0].strip() + ' MiB'
                        break
        print(tr('KV réel :', 'Actual KV:'), actual)
        current = int((GROUP / 'memory.current').read_text()) // MIB
        peak = GROUP / 'memory.peak'
        swap = GROUP / 'memory.swap.current'
        print('cgroup:', current, 'MiB |', tr('pic', 'peak'),
              int(peak.read_text()) // MIB if peak.exists() else '-', 'MiB | swap',
              int(swap.read_text()) // MIB if swap.exists() else '-', 'MiB')
    elif action == "models":
        run(*opts, base + "/v1/models", input=auth)
    elif action == "embed":
        require(config()[0]['embeddings'] == 'on', 'Activez : ai set embeddings on',
                'Enable: ai set embeddings on')
        require(args, 'api embed TEXTE', 'api embed TEXT')
        result = run(*opts, "--json", json.dumps({"input": " ".join(args)}),
                     base + "/v1/embeddings", stdout=subprocess.PIPE, input=auth)
        reply = json.loads(result.stdout)
        vectors = [item.get('embedding') for item in reply.get('data', [])]
        require(vectors and all(vector and all(isinstance(x, (int, float)) and math.isfinite(x)
                                               for x in vector) for vector in vectors),
                'Réponse embeddings invalide', 'Invalid embeddings response')
        print(tr('Dimensions :', 'Dimensions:'), len(vectors[0]),
              '|', tr('vecteurs :', 'vectors:'), len(vectors))
    elif action == "test" and not args:
        run(*opts, base + "/health", input=auth)
    else:
        require(action in ("ask", "test") and args, "Voir aide api", "See help api")
        require(config()[0]['embeddings'] != 'on', 'Mode embeddings : api embed',
                'Embeddings mode: api embed')
        body = {"prompt": " ".join(args)}
        if action == "test":
            body.update(n_predict=8, temperature=0)
        result = run(*opts, "--json", json.dumps(body), base + "/completion",
                     stdout=subprocess.PIPE, input=auth)
        reply = json.loads(result.stdout)
        print(reply["content"])
        print("tokens:", reply["tokens_predicted"])
    print()
