# 01 — Hôte et compilation

Sources : `Makefile`, `scripts/build.sh`, `scripts/verify-config.sh`,
`scripts/audit-isa.sh`, `scripts/compare-builds.sh`,
`scripts/mk-initramfs.sh`, `docs/maintenance.md`.

## 1. Prérequis de l'hôte

Environnement de référence (machine de travail actuelle) :

- Linux x86-64 (Linux Mint 22.3 / base Ubuntu noble), noyau 6.14.
- `qemu-system-x86_64` 8.2.2, `qemu-img`, OVMF (`/usr/share/OVMF/`).
- **KVM absent** : `scripts/run-qemu.sh` force `-accel tcg`.
- Outils disque : `sgdisk` (gptfdisk), `mkfs.vfat`, `mkfs.ext4`,
  `e2fsck`, `losetup`, `mount`, `udevadm`.
- GRUB hôte : `grub-install` cibles `i386-pc` et `x86_64-efi`.
- `unsquashfs` (squashfs-tools), `sha256sum`, `readelf`.
- Python 3 + `pexpect` (tests), `curl`.
- `sudo -n` opérationnel pour les cibles `disk/live/netboot`.

Contrôles rapides :

```sh
qemu-system-x86_64 --version
qemu-img --version
sgdisk --version
unsquashfs -version
grub-install --version
python3 -c 'import pexpect; print(pexpect.__version__)'
sudo -n true && echo "sudo sans mot de passe OK"
```

Le noyau, Buildroot et llama.cpp sont figés dans `sources.lock`. Ne pas
lancer de mise à jour de branche : le build livré doit rester reproductible.

## 2. Arborescence utile

| Chemin | Rôle |
|---|---|
| `buildroot/` | sources Buildroot (2026.11) |
| `dl/` | cache de téléchargement partagé — **à préserver** |
| `output-cpu/` | arbre de build du socle CPU |
| `output-full/` | arbre de build CPU + Vulkan |
| `images/` | images disque produites |
| `board/aios/` | kernel fragment, GRUB, overlay, initramfs |
| `package/` | paquets locaux (`llamacpp`, `aios-*`) |
| `logs/`, `work/` | journaux et temporaires (ignorés par Git) |

Ne pas faire `clean` pour changer un fichier de l'overlay : les paquets
modifiés doivent d'abord être reconstruits (voir §6).

## 3. Cibles Make

```sh
make cpu           # defconfig CPU + build complet (Buildroot)
make full          # defconfig CPU + Vulkan + build complet
make defconfig-cpu # appliquer seulement le defconfig CPU
make defconfig-full
make menuconfig-cpu  # menuconfig puis savedefconfig
make menuconfig-full
make clean-cpu
make clean-full
make check-rootfs  # contrôle du SquashFS de output-cpu
make disk          # image disque GPT de référence (sudo)
make live          # support Live USB (sudo)
make netboot       # support d'installation réseau (sudo)
make serve IP=...  # serveur HTTP des artefacts netboot (port 8090)
make run-bios      # QEMU BIOS
make run-uefi      # QEMU UEFI
make help
```

Variables :

```sh
JOBS=2 make cpu                     # limiter les jobs (RAM/CPU)
make serve IP=192.168.1.10          # écoute LAN explicite
```

Équivalents directs sans Make :

```sh
# Build CPU
make -C buildroot O="$PWD/output-cpu" BR2_EXTERNAL="$PWD" \
     BR2_DL_DIR="$PWD/dl" aios_cpu_x86_64_defconfig
make -C buildroot O="$PWD/output-cpu" BR2_EXTERNAL="$PWD" \
     BR2_DL_DIR="$PWD/dl" -j"$(nproc)"

# Build Full (Vulkan)
make -C buildroot O="$PWD/output-full" BR2_EXTERNAL="$PWD" \
     BR2_DL_DIR="$PWD/dl" aios_full_x86_64_defconfig
make -C buildroot O="$PWD/output-full" BR2_EXTERNAL="$PWD" \
     BR2_DL_DIR="$PWD/dl" -j"$(nproc)"
```

`scripts/build.sh` fait la même chose :

```sh
scripts/build.sh cpu
scripts/build.sh full
JOBS=4 scripts/build.sh cpu
```

> Le `Makefile` actuel ne fournit **pas** de cible `make source`. Les
> mentions de `make source` dans d'anciennes notes ne s'appliquent pas à
> cet arbre (vérifier `make help`).

## 4. Guard CPU / Full

```sh
scripts/verify-config.sh
```

Compare `configs/aios_cpu_x86_64_defconfig` et
`configs/aios_full_x86_64_defconfig`. Toute différence hors de la liste
autorisée (Vulkan/Mesa/LLVM/DRM) est signalée comme divergence non voulue.

## 5. Vérifications après build

```sh
# Le SquashFS de output-cpu contient-il les bibliothèques attendues ?
make check-rootfs
# ou directement :
sh scripts/check-rootfs.sh output-cpu

# Niveau ISA des binaires (lecture ELF, pas une preuve d'exécution)
scripts/audit-isa.sh output-cpu/target

# Deux builds propres : comparaison des bzImage / rootfs.squashfs
scripts/compare-builds.sh /chemin/buildA /chemin/buildB
```

`audit-isa.sh` liste les propriétés GNU `x86 ISA needed` des exécutables
et les binaires llama.cpp. Il ne prouve pas la compatibilité CPU : seuls
les tests d'exécution (QEMU sans AVX/SSE4.2) le font.

## 6. Reconstruction d'un paquet local

Après modification de `package/<nom>/` ou de `board/aios/overlay/`, ne pas
relancer un build complet à l'aveugle :

```sh
# Exemple de forme générale (adapter <pkg> au nom Buildroot)
make -C buildroot O="$PWD/output-cpu" BR2_EXTERNAL="$PWD" \
     BR2_DL_DIR="$PWD/dl" <pkg>-rebuild
# Puis réassembler l'image : make disk / live / netboot
```

Pour un changement d'overlay pur, la reconstruction de l'image disque peut
suffire si le SquashFS est régénéré par le build ; en cas de doute,
reconstruire le paquet concerné avant `make disk`.

## 7. Initramfs (outil interne)

`scripts/mk-initramfs.sh` est appelé par le build (post-image) ; usage
manuel :

```sh
scripts/mk-initramfs.sh TARGET_DIR SORTIE.cpio.gz [PROJECT_DIR]
```

Il assemble BusyBox + `blkid` + `/init`. Les pilotes critiques de démarrage
sont compilés dans le noyau AIOS (pas de modules dans l'initramfs).

## 8. Sorties attendues

`output-cpu/images/aios/` :

| Fichier | Usage |
|---|---|
| `vmlinuz` | noyau |
| `initramfs.cpio.gz` | initramfs |
| `rootfs.squashfs` | rootfs lecture seule |
| `manifest.json` | empreintes des trois artefacts |

`images/` (après `make disk/live/netboot`) :

| Fichier | Rôle |
|---|---|
| `aios.img` + `.sha256` | disque GPT de référence (BIOS+UEFI) |
| `aios-live.img` + `.sha256` | support Live / installation hors ligne |
| `aios-netboot.img` + `.sha256` | installateur réseau minimal |
| `netinstall/` | fichiers servis par `make serve` |

## 9. Pièges connus

- **4 Gio** : limiter `JOBS` et surveiller la RAM hôte ; les builds Mesa
  sont lourds.
- Un `clean` ne doit jamais supprimer `dl/`.
- Les sessions tmux `aios-cpu` / `nodia` peuvent être actives : ne pas les
  interrompre.
- Ne pas utiliser `-march=native` dans les artefacts distribués.
- Les messages « DONE » d'un script ne valident pas un build : vérifier le
  code de sortie et la présence réelle des bibliothèques (voir
  `logs/vulkan-build.log` et `MEMOIRE.md`).
