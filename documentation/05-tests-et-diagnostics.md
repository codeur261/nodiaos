# 05 — Tests et diagnostics

Sources : `tests/*.py`, `tests/guest.py`, `scripts/check-rootfs.sh`,
`scripts/audit-isa.sh`, `scripts/compare-builds.sh`,
`scripts/verify-config.sh`, `docs/validation.md`.

> Les tests ci-dessous ont produit des résultats dans `logs/` à différentes
> dates. **Aucun résultat ancien ne certifie une image actuelle.** Ne pas
> lancer plusieurs tests QEMU lourds en parallèle sur un hôte sans KVM.
> Ne pas interrompre les sessions tmux `aios-cpu` / `nodia`.

## 1. Prérequis

```sh
python3 -c 'import pexpect'          # pilote de console
ls images/aios.img                    # disque de référence
mkdir -p logs work                    # journaux et disques jetables
```

Les tests copient l'image avec `cp --reflink=auto --sparse=always` et
n'écrivent jamais sur `images/aios.img`. Les ports SSH utilisés sont
distincts par test.

## 2. Tests QEMU

| Commande | Ce qu'elle exerce | Prérequis |
|---|---|---|
| `python3 tests/console-qemu.py bios` | console ASCII/menu, aide FR/EN, langue, import GGUF invalide, `os help`, recherche modèle, `net ip`, validation de borne | `images/aios.img` |
| `python3 tests/console-qemu.py uefi` | idem en UEFI | idem |
| `python3 tests/inference-qemu.py` | téléchargement de `stories260K` **dans l'invité**, SHA256, génération HTTP/CLI, benchmark, redémarrage UEFI, persistance clé/threads, autostart | réseau, `images/aios.img` |
| `python3 tests/install-qemu.py` | exclusion du disque Live, confirmation exacte, installation BIOS puis UEFI, redémarrage sur le disque installé | `images/aios.img`, ~24 Gio libres (fichier sparse) |
| `python3 tests/media-qemu.py live` | boot d'un vrai périphérique USB en lecture seule + disque cible jetable | `images/aios-live.img` |
| `python3 tests/media-qemu.py netboot` | boot du support réseau + installation depuis le serveur local | `images/aios-netboot.img`, `images/netinstall/` |
| `python3 tests/media-qemu.py live uefi` | variante UEFI | image Live |
| `python3 tests/update-qemu.py` | rejet de signature, essai unique, retour au slot A, confirmation explicite de B | `images/aios.img`, `ssh-keygen`, `mkfs.ext4` |
| `python3 tests/memory-qemu.py` | fixture hors ligne M1–M8 : swap, zram, cibles, OOM cgroup, bibliothèque ext4, GGUF synthétique | noyau + SquashFS dans `output-cpu/images/aios`, pas de sudo |
| `python3 tests/memory-qemu.py --profiles` | variante profils du moteur (surcharges, redémarrage) | idem |
| `python3 tests/memory-qemu.py --access` | accès `admin` : clé, refus de l'ancienne clé moteur, mot de passe sudo, désactivation SSH, persistance après redémarrage | idem |

`tests/memory-qemu.py` accepte `--profiles` (variante profils) et
`--access` (variante comptes/SSH/sudo), voir le script.
`tests/media-qemu.py` attend le type (`live` ou `netboot`) puis
éventuellement le mode (`bios` par défaut).

### Détails utiles

- `tests/guest.py` : pilote `pexpect` commun ; il journalise dans `logs/`
  l'empreinte SHA256 du disque **avant** démarrage (journalisée, pas
  recomparée après coup par le pilote).
- `tests/inference-qemu.py` est **opt-in en ligne** : un seul fichier de
  1 185 376 octets est téléchargé, dans la VM.
- `tests/install-qemu.py` démarre avec `--ram 4608` et un disque cible
  vierge de 24 Gio.
- `tests/update-qemu.py` génère une paire Ed25519, signe une release avec
  `scripts/sign-update.py`, crée un disque média ext4 et teste la chaîne
  de confiance.
- `tests/memory-qemu.py` reconstruit un initramfs de test avec les scripts
  actuels, sans compiler ni télécharger.

## 3. Contrôles statiques

```sh
# Divergence CPU/Full
scripts/verify-config.sh

# Bibliothèques Vulkan attendues dans le SquashFS (si Full)
make check-rootfs
# ou
sh scripts/check-rootfs.sh output-cpu

# ISA des binaires (lecture ELF ; ne prouve pas l'exécution)
scripts/audit-isa.sh output-cpu/target

# Deux builds : comparaison des artefacts
scripts/compare-builds.sh /chemin/buildA /chemin/buildB

# Syntaxe et cohérence de l'arbre
git diff --check
git fsck --full           # si dépôt Git
```

`check-rootfs.sh` exige `libggml-vulkan`, `libvulkan_intel`,
`libvulkan_radeon` et `libvulkan` lorsque
`BR2_PACKAGE_LLAMACPP_VULKAN=y`. En cas d'absence, l'assemblage disque est
bloqué (sortie non nulle) : c'est volontaire.

Depuis l'ajout du modèle d'accès `admin`/`sudo`, le même script vérifie
aussi dans le SquashFS : `sudo` setuid root, `sudoers` en `0440`,
`shadow` en `0600`, comptes `admin`/`aios`/`root` sans mot de passe
(`*`), `admin` avec `/bin/sh`, `aios` avec `/usr/sbin/nologin` et UID
distincts, puis compare `sudoers` et `sshd_config` à l'overlay. Toute
divergence bloque `make disk`.

`make check-rootfs` contrôle **`output-cpu`** (voir `Makefile`). Pour
l'arbre Full, appeler explicitement `sh scripts/check-rootfs.sh output-full`.

## 4. Tests manuels après démarrage QEMU

Depuis la console :

```text
accueil
doctor
os cpu
os net
ai status
model list
```

Depuis l'hôte (SSH `admin`, une fois la clé installée) :

```sh
ssh -p 2222 admin@127.0.0.1 'uname -a; ip -br addr; df -h'
```

Vérifier dans l'invité (et non sur l'hôte) :

```sh
grep -m1 '^flags' /proc/cpuinfo     # absence d'AVX/SSE4.2 sur qemu64
cat /proc/swaps
cat /sys/fs/cgroup/nodia/memory.max
pidof llama-server
```

## 5. Critères de prudence

- Un code retour 0 d'un script ne suffit pas : vérifier les artefacts
  produits (taille, présence des bibliothèques, empreintes).
- Un message `DONE` écrit par un trap ne prouve pas un build réussi
  (incident Vulkan documenté dans `MEMOIRE.md`, à recouper avec les journaux).
- Ne pas mélanger des journaux de versions différentes dans un même
  rapport.
- QEMU/TCG ≠ matériel physique : classer explicitement les résultats.
- Les tests d'installation et de mise à jour manipulent des disques
  virtuels : ne jamais remplacer un chemin par `/dev/sdX`.

## 6. Où lire les résultats

| Fichier | Contenu |
|---|---|
| `logs/boot-cpu-*.log` | démarrages BIOS/UEFI |
| `logs/console-*.log` | console et menus |
| `logs/inference-qemu.log` | génération et API |
| `logs/lan-acceptance.log` | accès réseau/API |
| `logs/memory-{result,qemu}.log` | swap, zram, OOM |
| `logs/media-*.log` | supports Live/netboot |
| `logs/install-*.log` | installation |
| `logs/update-*.log` | mise à jour/rollback |
| `logs/vulkan-build.*` | build Vulkan (échec connu) |

`MEMOIRE.md` et `docs/validation.md` restent les références de ce qui a
réellement été observé.
