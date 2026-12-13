# IAOs Documentation — Commands

Reference documentation for the project's commands and procedures, based on
the source tree (`Makefile`, `scripts/`, `board/aios/overlay/`, `package/`,
`tests/`).

## Where to read

| File | Contents |
|---|---|
| [01-hote-compilation.md](01-hote-compilation.md) | Host tools, Buildroot build, audit scripts |
| [02-images-demarrage-qemu.md](02-images-demarrage-qemu.md) | `make disk/live/netboot/serve`, QEMU, image verification |
| [03-console-iaos.md](03-console-iaos.md) | IAOs console commands (`os`, `ai`, `model`, `net`…) |
| [04-commandes-systeme.md](04-commandes-systeme.md) | Base system: mounts, network, storage, SSH, cgroups, logs |
| [05-tests-et-diagnostics.md](05-tests-et-diagnostics.md) | QEMU test scripts and consistency checks |
| [06-reference-rapide.md](06-reference-rapide.md) | One-page cheat sheet |

## Access model

- Physical console (screen/keyboard): direct root, root password locked.
- SSH: `admin` account only, public key (never `root` or `aios`).
- `sudo`: `admin` account, personal password re-requested for each command.
- Engine: `aios` account, no interactive shell, no privileges.

## Status legend

| Mark | Meaning |
|---|---|
| **implemented** | Present in the sources |
| **compiled** | A compiled artifact containing this code was produced |
| **QEMU tested** | Real execution documented in a `logs/` journal |
| **hardware tested** | Execution on a physical PC |
| **remaining** | Not verified or not shipped |

## Repository conventions

- Buildroot `BR2_EXTERNAL`: the repository itself (`external.desc`).
- Outputs: `output-cpu/` (base), `output-full/` (Vulkan), `dl/` (cache).
- Images: `images/` (produced by `make disk/live/netboot`).
- Logs: `logs/`, `work/` (temporary, ignored by Git).
- Embedded system config: `board/aios/overlay/`.
- Local packages: `package/aios-*/`, `package/llamacpp/`.

## Disk safety

Never write an image to a physical disk without explicit confirmation.
The commands shown here work on files (`.img`) or disposable copies.
