# Architecture

## Principes

AIOS est une distribution Linux minimale **construite depuis les sources**
avec Buildroot (arbre `BR2_EXTERNAL`). Elle n'est pas dérivée d'une base
existante (pas de Debian/apt/systemd). Tout ce qui est embarqué est compilé
et versionné : aucune dépendance cachée, images reproductibles.

## Choix de versions

| Composant | Version | Source |
|---|---|---|
| Buildroot | 2026.11 | buildroot.org (sha256 vérifié) |
| Noyau Linux | 6.18.66 (LTS 6.18) | kernel.org |
| llama.cpp | v1.1.1 | github ggml-org (sha256 vérifié) |
| GRUB | 2.16 | via Buildroot |
| OpenSSH | 10.6p2 | via Buildroot |
| Python | 3.14 | via Buildroot |
| Node.js | 22.x (Buildroot 2026.11) | via Buildroot |
| Mesa | 26.2.8 (étape D) | via Buildroot |

Voir `sources.lock` pour le récapitulatif des hash.

## Compilation CPU (compatibilité)

- Architecture : `BR2_x86_x86_64` → `-march=x86-64` (baseline, SSE2).
- **Aucun** AVX/AVX2/FMA/F16C/SSE4.2 requis pour le socle.
- **Aucun** `-march=native`.
- llama.cpp : `GGML_NATIVE=OFF`, `GGML_CPU_ALL_VARIANTS=ON` +
  `GGML_BACKEND_DL=ON` → variantes CPU chargées au runtime selon la
  capacité réelle du CPU (dispatch), pas au moment de la compilation.

## Démarrage

1. Firmware (BIOS ou UEFI x86-64) charge GRUB.
2. GRUB (BIOS : core.img dans la partition BIOS_BOOT ; UEFI : `BOOTX64.EFI`
   sur l'ESP) localise l'ESP par `search --label AIOS_ESP`, charge
   `grub.cfg`.
3. `grub.cfg` cible le slot (SYS_A/SYS_B) par UUID, charge
   `vmlinuz` + `initramfs.cpio.gz`.
4. L'initramfs monte la partition du slot en lecture seule, loop-monte le
   `rootfs.squashfs` (SquashFS/Zstd) en lecture seule, `switch_root`.
5. Le système monte CFG (réglages/clés) et DATA (modèles/journaux) par
   `PARTUUID`, en `rw`.

## Partitionnement (image installée)

GPT, aucune MBR hybride. Six partitions :

| # | Nom | Type | FS | Contenu |
|---|---|---|---|---|
| 1 | BIOS_BOOT | ef02 | — | core.img GRUB BIOS |
| 2 | ESP | ef00 | FAT32 | BOOTX64.EFI + grub.cfg |
| 3 | SYS_A | 8300 | ext4 | vmlinuz, initramfs, rootfs.squashfs, manifest |
| 4 | SYS_B | 8300 | ext4 | idem (rollback) |
| 5 | CFG | 8300 | ext4 | réseau, clés SSH, réglages |
| 6 | DATA | 8300 | ext4 | modèles, journaux bornés |

Le rootfs reste en lecture seule. Le seul état persistant est CFG + DATA
(montés explicitement), pas d'overlay global non borné.

## Services / init

BusyBox init (`/etc/inittab`), scripts dans `board/aios/overlay/etc/init.d` :

- `S01persist` : monte CFG/DATA (PARTUUID).
- `S05sshkeys` : génère les clés hôte uniques sur CFG. Le hash yescrypt
  de `admin`, s’il a été défini, est réinjecté dans une copie en RAM du
  `/etc/shadow` du slot courant. Aucun mot de passe dans l’image.
- `S40network` : DHCP ou statique, Wi-Fi (wpa_supplicant), NTP (chronyd).
- `S50sshd` : uniquement `admin` par clé publique ; aucun démarrage sans
  clé autorisée ou lorsque le service a été désactivé depuis `os`.
- `S90aios-runtime` : lance llama-server pour l'utilisateur dédié `aios`.

La console série/tty ouvre directement un shell `root` ; son mot de passe
est verrouillé. À distance, `sudo` est configuré pour demander le mot de
passe personnel d’`admin` à chaque invocation. Le compte moteur `aios`
a un shell `nologin` et aucun droit `sudo`.

## Vulkan (étape D)

DRM (i915/amdgpu) + libdrm + Mesa (ANV Intel / RADV AMD) + Vulkan Loader +
fichiers ICD + backend Vulkan de llama.cpp. **Aucun** X11/Wayland/GLX.
Vulkan logiciel (lavapipe/llvmpipe) exclu : pas d'inférence CPU via Vulkan.
NVIDIA : utilisable en CPU, accélération hors périmètre V1.
