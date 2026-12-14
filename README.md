# AIOS — Run local AI on old PCs, no Linux expertise required

> **FR —** AIOS est un Linux construit avec Buildroot pour l'inférence IA locale (llama.cpp). Démarrez-le, importez un modèle GGUF, discutez. Terminal guidé avec aide hors ligne et menu de configuration plein écran façon `raspi-config`. Console et installateur bilingues FR/EN.

AIOS is a Linux built with Buildroot for **local AI inference** (llama.cpp). Boot it, import a GGUF model, chat. No cloud, no desktop, no manual configuration.

It is designed so you are **never lost**: a custom terminal with offline help for every command, and a full-screen setup menu in the spirit of `raspi-config`. The console and installer are bilingual FR/EN (French is the default; `lang en` switches).

**Status: functional and validated.** BIOS/UEFI boot, CPU inference without AVX, the SSH server, the Live installer and applications (C/C++, Python, Node, CMake) are validated under QEMU. Vulkan is validated on an Intel HD 630. Physical boot/use was reported as functional on a Surface tablet (user report, not fully instrumented); broader hardware validation remains — see the [status table](#project-status).

---

## Built for beginners

| You want to… | Type |
| --- | --- |
| See the dashboard | `accueil` |
| Open offline help | `aide` (or `help`) |
| Help on a topic | `aide model` · `aide ai` · `aide network` · `aide system` |
| Open the setup menu | `os` · `menu` · `config` · `aios-setup --fr` |
| List menu shortcuts | `os help` |
| Switch language | `lang fr` · `lang en` (saved in `/cfg/aios/lang`) |
| See resource usage | `status` |
| Check tools and mounts | `doctor` |
| Show your IP addresses | `net ip` |

French is the default language. `help --en` switches language for a single call.

## Quick start: your first chat

```text
model search              # search for a model
model pull tiny           # download a small test model
model use tiny            # select it
chat                      # chat in the terminal
```

Already have a GGUF file? Import it:

```text
model import /path/to/model.gguf
model use model.gguf
```

> If the server is on autostart, selecting a model starts it. Stop the server before running `chat`.

## Use AIOS as an AI server

AIOS can also serve your model on the network.

```text
ai start        # drive the server separately
ai config       # see limits and the port (8080 by default)
api test Once   # first technical API test
api key         # show the private token
api lan         # enable HTTP sharing, with a key, on all IPv4 interfaces
api local       # return to local-only listening
```

> ⚠️ Reserve `api lan` for a trusted network.

## For whom, on what hardware?

Give an old PC a second life as a local AI machine.

| Component | Minimum | Recommended |
| --- | --- | --- |
| CPU | x86-64, 2 cores (Core i5 class), SSE2 | Core i5/i7 4 cores and up |
| RAM | 4 GiB (installation refuses below) | 8 GiB and up |
| Storage | 8 GiB | 32 GiB and up (for models) |
| GPU | none (CPU only) | Intel or AMD Vulkan iGPU/dGPU |
| Firmware | BIOS or UEFI x86-64 | UEFI x86-64 |

AVX, AVX2, FMA, F16C and SSE4.2 are **not required** for the base system. Optimized llama.cpp variants are selected automatically at boot (`GGML_CPU_ALL_VARIANTS`), so the same image runs on an old CPU or a recent one.

## Three ways to use it

- **Live USB**: a self-contained stick, nothing to install (`make live`)
- **Installed on disk**: with the bilingual FR/EN CLI installer (`make disk`)
- **Netboot**: network boot (`make netboot`)

Detailed guide: [USB media and install server](docs/installation.md).

## Applications

AIOS runs its own packages without touching the system, under `/data/apps`.

Install from source, with an isolated build (no network, no access to `/cfg` or models):

```text
app install /path/to/source myapp   # CMake, Makefile, Python (pip) or Node (npm)
app list
app update myapp
app rollback myapp
app remove myapp
app service myapp start|status|stop
app run myapp
```

Pre-built local packages (`.ipk`):

```text
aios-pkg install ./my-app.ipk
aios-pkg list-installed
aios-pkg remove my-app
```

No repository is preconfigured. Debian/Ubuntu APT repositories are not compatible with this base.

## What's included

- **Hardware**: GRUB safe mode, BIOS + UEFI, early Intel/AMD microcode, NVIDIA → CPU fallback, external firmware (`/data/firmware`), AZERTY keyboard, ACPI power/battery, NTP clock and timezone, TRIM, watchdog, SMART monitoring, temperatures, memtest86+.
- **Memory & supervision**: 16 GiB disk swap + optional zram, a dedicated memory cgroup for the engine, SSH survives an engine OOM.
- **Models**: curated catalog (tiny, LFM2.5-350M, LFM2-350M, SmolVLM-256M), vision (`mmproj`), embeddings, chat templates, download rate limit, OpenAI-compatible API with LAN keys and optional HTTPS.
- **Network**: nftables firewall (network refused without valid rules), Ethernet DHCP/static, Wi-Fi personal/enterprise/open, captive-portal test, hostname and timezone.

## Build it yourself

```text
make cpu          # CPU-only build (no Vulkan)
make full         # CPU + Vulkan build
make disk         # assemble images/aios.img (after make cpu)
make live         # images/aios-live.img
make netboot      # images/aios-netboot.img
make run-bios     # test under QEMU in BIOS
make run-uefi     # test under QEMU in UEFI
```

Everything is compiled from source, which makes the image reproducible.

## Technical choices

- **Buildroot 2026.11** as `BR2_EXTERNAL`, not a Debian base
- **Linux 6.18 LTS** (6.18.66), trimmed configuration, BIOS + UEFI boot via GRUB
- **llama.cpp** at a pinned version, `GGML_NATIVE=OFF`, optional Vulkan backend
- **Python 3.14** and **Node.js + npm** included for RAG and tooling
- **Git**, `iproute2` and `iputils` in both profiles; local C/C++ toolchain (Clang, binutils, GNU Make)
- **CLI installer** bilingual FR/EN, no graphical interface

### Security: an explicit trade-off

AIOS is designed as a **dedicated AI machine**. The physical console logs in as root automatically, with the root password **locked**, so the AI is never blocked: physical access means root access. Remotely, SSH accepts **keys only** — passwords and remote root are disabled, and `sudo` requires the `admin` account's personal password.

## Project status

| Requirement | Implemented | Compiled | QEMU tested | Hardware tested |
| --- | --- | --- | --- | --- |
| BR2_EXTERNAL skeleton | yes | CPU | yes | no |
| Kernel 6.18 | yes | 6.18.66 | yes | no |
| BIOS/UEFI boot | yes | yes | yes | Surface Tab (user report) |
| FR/EN text console | yes | integrated | BIOS/UEFI serial | no |
| SSH client + server | yes | yes | server with key | no |
| llama.cpp CPU | yes | yes | generation without AVX | no |
| Vulkan | yes | full | CPU fallback, module without GPU | Intel HD 630, 2/2 layers |
| Model management | yes | integrated | menus, settings | no |
| Embeddings / templates | yes | integrated | `api embed`, Jinja | no |
| Stats and idle | yes | integrated | real KV, cgroup, wake | no |
| Live and network installer | yes | yes | disposable disks | Surface Tab (user report) |
| A/B update | deferred after V1.1 | no | no | no |

Validations are documented in [`docs/validation.md`](docs/validation.md).

## Repository organization

```text
configs/    CPU and Full defconfigs
board/      kernel, overlay, init scripts, post-build/image
package/    llamacpp, aios-hwdetect, aios-runtime, aios-installer, aios-update
scripts/    build, run-qemu, mk-initramfs, audits
docs/       architecture, hardware, installation, validation, maintenance
```

## License

<!-- TODO: add a LICENSE file and reference it here -->
