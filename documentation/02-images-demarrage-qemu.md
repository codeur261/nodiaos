# 02 — Images, démarrage et QEMU

Sources : `Makefile`, `scripts/make-disk.sh`, `scripts/make-media.py`,
`scripts/serve-install.py`, `scripts/run-qemu.sh`,
`board/aios/netboot/`, `docs/installation.md`, `docs/validation.md`.

## 1. Rappel de sécurité

Toutes les commandes de cette page produisent ou manipulent des **fichiers**
(`images/*.img`). Aucune ne doit être pointée vers `/dev/sdX` sans
confirmation explicite de l'utilisateur, après vérification du modèle, du
numéro de série et de la capacité.

Pour écrire une clé USB depuis Linux Mint : **Disques → sélectionner la clé
→ Restaurer l'image disque**. Copier le fichier sur la clé ne rend pas
celle-ci amorçable. Vérifier d'abord l'empreinte :

```sh
sha256sum -c images/aios-live.img.sha256
# ou, si le fichier .sha256 contient un chemin absolu :
sha256sum -c images/aios.img.sha256
```

## 2. `make disk` — disque GPT de référence

```sh
make cpu            # doit produire output-cpu/images/aios/*
make disk           # sudo -n requis ; dépend de make check-rootfs
```

Résultat :

```text
images/aios.img
images/aios.img.sha256
```

Le script `scripts/make-disk.sh` :

- vérifie `vmlinuz`, `initramfs.cpio.gz`, `rootfs.squashfs` non vides ;
- calcule la taille des slots A/B à partir des artefacts + marge ;
- crée six partitions GPT :
  1. `BIOS_BOOT` (`ef02`)
  2. `ESP` FAT32 (`ef00`, 128 Mio)
  3. `SYS_A` ext4
  4. `SYS_B` ext4
  5. `CFG` ext4 (256 Mio)
  6. `DATA` ext4 (20 480 Mio)
- installe GRUB BIOS (`i386-pc`) et UEFI (`x86_64-efi`, `--removable`,
  `--no-nvram`) ;
- utilise des PARTUUID/UUID **fixes** (image de référence uniquement) ;
- vérifie la table avec `sgdisk --verify`.

Après assemblage :

```sh
sgdisk -p images/aios.img      # table GPT
sgdisk -v images/aios.img      # vérification
```

> Les slots A/B sont prévus pour les mises à jour, mais le rollback n'est
> pas certifié par la seule présence de ces partitions. Voir §8.

## 3. `make live` et `make netboot`

```sh
make live      # support Live / installation hors ligne
make netboot   # installateur réseau minimal
```

Sorties :

```text
images/aios-live.img        + .sha256
images/aios-netboot.img     + .sha256
images/netinstall/          (uniquement pour netboot)
  manifest.json
  vmlinuz
  initramfs.cpio.gz
  rootfs.squashfs
```

Particularités :

- `aios-live.img` : CFG et DATA temporaires en RAM (`aios.live=1`) ; aucun
  swap ; les réglages Live ne sont pas transférés à l'installation.
- `aios-netboot.img` : deux partitions (BIOS_BOOT + ESP), pas de rootfs sur
  la clé ; le client télécharge les artefacts depuis un serveur HTTP.
- La publication de `images/netinstall/` se fait par renommage d'un
  répertoire de staging, mais en **deux étapes** (ancien répertoire écarté,
  puis staging renommé) : il existe une brève fenêtre où `netinstall/`
  n'existe pas. Ne pas lancer `make serve` pendant une republication.
- Les médias sont des **fichiers disque bruts**, pas des ISO.

`make-media.py` n'accepte jamais de cible physique : il travaille dans
`work/` puis déplace l'image dans `images/`.

## 4. `make serve` — serveur d'installation réseau

```sh
make netboot                 # indispensable : crée images/netinstall
make serve                   # écoute 127.0.0.1:8090
make serve IP=192.168.1.10   # écoute sur l'IPv4 locale (réseau de confiance)
```

Équivalent direct :

```sh
python3 scripts/serve-install.py --bind 192.168.1.10 --port 8090
```

Contraintes :

- refuse de démarrer si `images/netinstall/` est incomplet ;
- ne sert **que** `manifest.json`, `vmlinuz`, `initramfs.cpio.gz`,
  `rootfs.squashfs` — jamais l'arbre du dépôt ;
- port **8090** codé en dur côté client netboot : changer le port serveur
  casserait l'installateur ;
- le manifeste gravé sur la clé netboot doit correspondre au manifeste
  servi ; republier puis vérifier les empreintes avant de démarrer un client.

Côté client netboot, l'installateur demande successivement : interface,
adresse IP/CIDR (ou DHCP), passerelle éventuelle, **IPv4 du serveur**, puis
le disque cible. Il vérifie les tailles et empreintes du manifeste.

## 5. QEMU — démarrage de test

```sh
make run-bios     # BIOS
make run-uefi     # UEFI (OVMF, variables en snapshot)
```

Options de `scripts/run-qemu.sh` :

```text
--bios | --uefi        firmware (défaut : bios)
--ram MiB              RAM invitée (défaut : 4096)
--smp N                vCPU (défaut : 2)
--cpu MODELE           modèle QEMU (défaut : qemu64)
--ssh-port PORT        redirection hôte 127.0.0.1:PORT -> invité:22 (défaut 2222)
--disk FICHIER         image à démarrer (défaut images/aios.img)
--test-disk FICHIER    second disque jetable
--usb                  attache l'image comme stockage USB (lecture seule)
--api-port PORT        redirection hôte 127.0.0.1:PORT -> invité:8080
```

Exemples :

```sh
scripts/run-qemu.sh --bios --disk work/test.img --ssh-port 2250
scripts/run-qemu.sh --uefi --disk work/test.img --test-disk work/blank.img
scripts/run-qemu.sh --bios --disk work/test.img --api-port 18081
```

Paramètres effectifs :

- accélération **TCG** (`-accel tcg`), pas de KVM sur l'hôte ;
- machine `q35`, affichage désactivé, console série multiplexée
  (`-serial mon:stdio`) ;
- réseau utilisateur avec redirections loopback uniquement ;
- UEFI : OVMF `OVMF_CODE_4M.fd` + `OVMF_VARS_4M.fd` en snapshot (aucune
  entrée NVRAM préexistante n'est utilisée).

Sortie QEMU : `poweroff` dans l'invité, ou `Ctrl-A` puis `x` pour quitter
le moniteur série.

> `qemu64` est le modèle par défaut, réputé sans AVX/SSE4.2, mais **le nom du
> modèle QEMU ne prouve pas** le jeu d'instructions réel. Relever les flags
> dans l'invité de l'exécution concernée : `os cpu` ou
> `grep -m1 '^flags' /proc/cpuinfo`.

## 6. Accès SSH à l'invité

Modèle cible (AGENTS.md, PLAN.md D23) : SSH est réservé au compte `admin`
par clé publique ; `root` et `aios` ne se connectent jamais à distance ;
`sudo` demande le mot de passe personnel de `admin`.

Depuis l'hôte, une fois une clé `admin` installée :

```sh
ssh -p 2222 admin@127.0.0.1
```

État du code à la rédaction (implémenté, non compilé/testé sur image
courante) :

- `sshd_config` : `AllowUsers admin`, `PermitRootLogin no`,
  `PasswordAuthentication no`, `AuthenticationMethods publickey`, clés lues
  dans `/cfg/ssh/admin_authorized_keys` ;
- `S50sshd` : ne démarre que si `admin_authorized_keys` est non vide et si
  `/cfg/ssh/disabled` est absent ; `sshctl stop` crée ce marqueur ;
- `S05sshkeys` : clé hôte dans `/cfg/ssh/ssh_host_ed25519_key` (persistante,
  générée sur la machine), puis `admin.py` réactive l'empreinte du mot de
  passe sudo depuis `/cfg/aios/admin.hash` ;
- `users.txt` : `admin` avec `/bin/sh` ; `aios` avec `/usr/sbin/nologin` ;
- `sudoers` : `admin ALL=(root) PASSWD: ALL`,
  `timestamp_timeout=0` (mot de passe redemandé à chaque commande) ;
- mot de passe sudo défini depuis la console locale avec
  `sshctl password` (12 caractères minimum, yescrypt, persisté sur CFG) ;
  indisponible en Live. **Dépendance à vérifier** : `admin.py` appelle
  `/usr/bin/mkpasswd` (paquet Buildroot `whois`). Aucune activation
  explicite `BR2_PACKAGE_WHOIS` n'apparaît dans les defconfig à la
  rédaction ; contrôler `output-*/.config` et la présence de
  `/usr/bin/mkpasswd` dans le SquashFS (sinon ajouter
  `BR2_PACKAGE_WHOIS=y` et recompiler) ;
- `sshctl import` et `sshctl paste` écrivent tous deux
  `/cfg/ssh/admin_authorized_keys` (l'ancien chemin
  `/cfg/ssh/authorized_keys` n'est plus lu).

La console physique (série ou tty1) ouvre un shell root via
`nodia-console` ; le mot de passe root est verrouillé, donc aucune connexion
root à distance ni `su root` par mot de passe.

Pour QEMU, importer une clé depuis la console locale (root) :

```text
sshctl import /run/ma-cle.pub
sshctl fingerprint
```

Vérifier l'empreinte affichée avant de se connecter. Les tests automatisés
utilisent leurs propres clés et ports (voir `05-tests-et-diagnostics.md`).

## 7. Vérifications sans boot

```sh
# Contenu du rootfs (sans montage)
unsquashfs -l output-cpu/images/aios/rootfs.squashfs | less
unsquashfs -l output-cpu/images/aios/rootfs.squashfs | grep -E 'llama|vulkan'

# Présence attendue des bibliothèques Vulkan si Full
make check-rootfs

# GPT et empreintes
sgdisk -p images/aios.img
sha256sum output-cpu/images/aios/{vmlinuz,initramfs.cpio.gz,rootfs.squashfs}

# Comparer deux builds
scripts/compare-builds.sh buildA buildB
```

## 8. Limites connues (à ne pas masquer)

- Les images CPU antérieures ont démarré en BIOS et UEFI sous QEMU TCG ;
  cela ne certifie pas les images courantes ni les médias Live/netboot.
- Aucun test sur PC physique.
- Aucune image Vulkan validée ; `libggml-vulkan` n'a pas été produite lors
  du dernier essai documenté.
- La reproductibilité bit-à-bit (timestamps, UUID, GRUB) n'est pas encore
  démontrée par deux builds propres.
- Les scripts de test écrivent dans `logs/` et `work/` ; ne pas les pointer
  vers un disque réel.
