# 04 — Commandes système de base

Sources : `board/aios/overlay/etc/`, `board/aios/overlay/usr/`,
`board/aios/initramfs-overlay/init`, `board/aios/linux-minimal.fragment`,
`configs/aios_cpu_x86_64_defconfig`.

IAOs n'utilise **ni systemd ni apt**. Init = BusyBox (`/etc/inittab`),
services = scripts `/etc/init.d/S*`, paquets = opkg via `aios-pkg`.

## 1. Système de fichiers et montages

| Point | Type | Mode | Contenu |
|---|---|---|---|
| `/` | SquashFS (loop sur SYS_A ou SYS_B) | **lecture seule** | système, outils, `/usr/lib/nodia` |
| `/run` | tmpfs 32 Mio (initramfs) | rw | état volatile, logs de boot |
| `/tmp` | tmpfs 64 Mio | rw | temporaires |
| `/dev/shm` | tmpfs 32 Mio | rw | mémoire partagée |
| `/cfg` | ext4 (partition CFG) | rw, `noatime` | clés SSH, réglages, langue |
| `/data` | ext4 (partition DATA) | rw, `noatime` | modèles, logs, projets, swap |
| `/run/usb` | ext4/FAT externe | **ro**, `nosuid,nodev,noexec` | bibliothèque USB |
| `/run/aios-slot` | ext4 du slot | ro, `noload` | noyau + initramfs + SquashFS |
| `/run/library` | ext4 externe | **ro**, `noload` | GGUF externes |
| `/home/aios` | rootfs (lecture seule) | — | HOME du compte moteur (`nologin`) |
| `/home/admin` | rootfs (lecture seule) | — | HOME du compte `admin` (SSH/sudo) |

En **Live** (`aios.live=1`), `/cfg` (8 Mio) et `/data` (64 Mio) sont des
tmpfs : rien n'est persisté.

Le rootfs étant en lecture seule, toute personnalisation durable passe par
`/cfg` ou `/data`, ou par une nouvelle image. Il n'existe pas d'overlay
global.

Commandes de contrôle :

```sh
cat /proc/cmdline              # root=PARTUUID, aios.cfg=, aios.data=, aios.slot=, aios.live=
mount | grep -E ' /(cfg|data|run|) '
mountpoint -q /cfg && echo "CFG monté"
mountpoint -q /data && echo "DATA monté"
df -h / /cfg /data /run
findmnt -o TARGET,SOURCE,FSTYPE,OPTIONS
```

Ne jamais monter en écriture une partition d'un autre système pour du
diagnostic : utiliser `ro,noload` (ext4) et vérifier l'identité (UUID,
PARTUUID, diskseq).

## 2. Démarrage et services

Séquence :

1. initramfs : `proc`, `sys`, `dev`, `/run` (32 Mio), recherche du slot par
   `root=PARTUUID=`, montage ext4 `ro,noload`, loop SquashFS, `switch_root`.
2. `inittab` : tmpfs, devpts, hostname, puis `/etc/aios/boot` →
   `/etc/init.d/rcS` (journal dans `/run/boot.log`).
3. Services AIOS :
   - `S01persist` : monte CFG/DATA (ou tmpfs Live), applique le swap/zram ;
   - `S05sshkeys` : clés hôte, `/cfg/ssh/admin_authorized_keys`, puis
     `admin.py` (réactivation de l'empreinte sudo) ;
   - `S40network` : réseau (profil ou DHCP filaire) ;
   - `S49chronyd` : synchronisation horaire ;
   - `S50sshd` : sshd (clés uniquement) ;
   - `S85library` : remonte la bibliothèque GGUF externe si configurée ;
   - `S90aios-runtime` : démarre le moteur si un modèle est actif et
     `autostart=on`.

Commandes :

```sh
cat /run/boot.log                 # journal des services
logs boot                         # tail -n 80
services list                     # état sshd/llama-server/chronyd/wpa_supplicant/crond
services restart ai               # relance le moteur
services restart ssh              # relance sshd
/etc/init.d/S50sshd restart       # équivalent bas niveau (root)
dmesg | tail -50                  # noyau
```

Pas de commande `systemctl`. Pour arrêter un service, préférer `services`
ou `ai stop` / `sshctl stop`.

## 3. Fichiers de configuration

| Chemin | Rôle |
|---|---|
| `/cfg/aios/lang` | `fr` ou `en` |
| `/cfg/aios/engine.json` | réglages globaux du moteur |
| `/cfg/aios/profile-<hash>.json` | surcharges par modèle GGUF |
| `/cfg/aios/swap.json` | taille swap, swappiness, zram |
| `/cfg/aios/network.json` | profil réseau (`net dhcp/static`) |
| `/cfg/aios/wifi.conf` | réseau WPA2 (fichier 0600) |
| `/cfg/aios/network.conf` | profil lu au boot par `S40network` |
| `/cfg/aios/opkg-feeds.conf` | dépôts opkg |
| `/cfg/aios/api.lan` | présence = écoute LAN |
| `/cfg/aios/api.key` | clé API 64 hex |
| `/cfg/aios/library.json` | identité de la partition GGUF externe |
| `/cfg/aios/release.signers` | clé publique de confiance des mises à jour |
| `/cfg/aios/trial` | slot en cours d'essai |
| `/cfg/ssh/admin_authorized_keys` | clés publiques SSH du compte `admin` (lu par sshd) |
| `/cfg/ssh/authorized_keys` | ancien fichier du compte moteur, **plus lu** |
| `/cfg/ssh/disabled` | présence = service SSH désactivé |
| `/cfg/ssh/ssh_host_ed25519_key*` | clé hôte unique |
| `/cfg/aios/admin.hash` | empreinte yescrypt du mot de passe sudo `admin` |
| `/etc/sudoers` | `admin ALL=(root) PASSWD: ALL`, `timestamp_timeout=0` |
| `/data/models/current.gguf` | lien vers le modèle actif |
| `/data/models/*.gguf` | modèles |
| `/data/downloads/` | téléchargements et `.part` |
| `/data/logs/llama-server.log` | journal du moteur (rotation à 1 Mio en `.log.1`) |
| `/data/apps/` | paquets opkg installés |
| `/data/projects/` | projets `dev new` |
| `/data/import/` | zone d'import |
| `/data/.aios-swap` | fichier swap (0600) |

## 4. Matériel

```sh
aios-hwdetect            # rapport complet (anglais)
aios-hwdetect --fr       # français
cpu                      # section CPU
gpu                      # section GPU / VULKAN
ram                      # section MEM
os info                  # rapport complet via la console
```

`aios-hwdetect` lit `/proc` et `/sys` (pas de parsing de texte humain),
puis `vulkaninfo --summary` pour les GPU. Sections : CPU, MEM, DISKS, NET,
GPU / VULKAN.

```sh
lscpu 2>/dev/null || grep -E 'model name|flags' /proc/cpuinfo
grep -m1 '^flags' /proc/cpuinfo          # avx, avx2, sse4_2…
free -m
lsblk -o NAME,TYPE,SIZE,MODEL,SERIAL,FSTYPE,MOUNTPOINTS
lsusb 2>/dev/null || true
lspci 2>/dev/null || true
```

Les paquets `usbutils`/`pciutils` ne sont pas garantis dans l'image :
utiliser `/sys/bus/usb/devices` ou `lsblk` si `lsusb`/`lspci` manquent.

## 5. Stockage et systèmes de fichiers

```sh
lsblk -o NAME,TYPE,SIZE,MODEL,SERIAL,FSTYPE,MOUNTPOINTS
blkid
blkid -c /dev/null -t PARTUUID=XXXX -o device
sfdisk --json /dev/vdb          # sortie structurée (utilisée par l'installeur)
sgdisk -p /dev/vdb              # table GPT
sgdisk -v /dev/vdb              # vérification
df -h
du -sh /data/models /data/logs
```

Contrôles **hors ligne** (partition non montée, ou copie) :

```sh
e2fsck -fn /dev/sdb3            # lecture seule, ne répare pas
fsck.fat -n /dev/sdb2           # FAT ESP
```

Ne pas lancer `e2fsck -y` ni `fsck -a` sur un disque de données sans
sauvegarde : une réparation destructive silencieuse est interdite par la
mission. Au boot, `S01persist` utilise `e2fsck -p` (préenregistré) et
refuse de monter si le code retour n'est pas 0/1.

Création (réservée à l'installation ou à un disque jetable) :

```sh
mkfs.ext4 -L AIOS_TEST /dev/vdb1
mkfs.vfat -F 32 /dev/vdb2
mkswap -L IAOS_SWAP /chemin/fichier-swap
```

> `mkfs` détruit le contenu. Vérifier deux fois la cible.

## 6. Swap, zram et mémoire

```sh
cat /proc/swaps
swapon --show
cat /proc/sys/vm/swappiness
free -m
cat /sys/block/zram0/disksize 2>/dev/null
cat /sys/block/zram0/mem_limit 2>/dev/null
```

Configuration officielle : `ram swap GIB SWAPPINESS [on|off]` (voir
`03-console-iaos.md`). Ne pas manipuler `/data/.aios-swap` à la main :
`disk_swap.py` vérifie propriétaire, permissions, label `IAOS_SWAP` et
taille avant remplacement.

Cgroup du moteur (créé au lancement) :

```sh
cat /sys/fs/cgroup/cgroup.controllers
cat /sys/fs/cgroup/nodia/memory.current
cat /sys/fs/cgroup/nodia/memory.max
cat /sys/fs/cgroup/nodia/memory.high
cat /sys/fs/cgroup/nodia/memory.events
cat /sys/fs/cgroup/nodia/cgroup.procs
```

Le processus llama.cpp est placé dans ce cgroup avant `setuid` vers
`aios` ; `memory.oom.group=1`. Une surcharge doit tuer le moteur, pas SSH.
Ce comportement a été exercé par la fixture hors ligne
`tests/memory-qemu.py` (voir `logs/memory-qemu.log`) ; il n'a pas été
revalidé sur l'image courante ni en charge réelle.

## 7. Réseau

```sh
ip -br addr
ip route
ip link
cat /etc/resolv.conf           # lien vers /run/resolv.conf
cat /proc/net/dev
iw dev                         # interfaces Wi-Fi
iw dev wlan0 link
iw dev wlan0 scan | grep -E 'SSID|signal'
```

Configuration officielle : `net` / `wifi` (voir `03-console-iaos.md`).
Sous le capot : `udhcpc -b -i IFACE -s /usr/share/udhcpc/default.script`,
`wpa_supplicant`, `wpa_cli`.

```sh
# Test HTTPS (TLS, CA, horloge)
curl -fsSI --max-time 10 https://huggingface.co/

# Synchro horaire
chronyc tracking
chronyc sources
```

Si TLS échoue à cause de l'horloge, corriger le temps (`chronyd`) ; ne
**jamais** désactiver la vérification des certificats.

## 8. SSH et administration

Modèle : `admin` par clé publique ; `root` et `aios` ne se connectent pas à
distance ; `sudo` demande le mot de passe personnel de `admin`.

```sh
ssh-keygen -lf /cfg/ssh/ssh_host_ed25519_key.pub   # empreinte
cat /cfg/ssh/admin_authorized_keys                 # clés autorisées
sshctl keys                                        # vue applicative
sshctl status                                      # sshd, root/aios OFF, état sudo
sshd -t                                            # tester la configuration
pidof sshd
```

Depuis une autre machine :

```sh
ssh admin@192.168.1.50
ssh -p 2222 admin@127.0.0.1                        # QEMU
```

Le transfert direct `scp` d'un GGUF vers `/data/...` n'est **pas** prévu :
`/data/import` et `/data/models` appartiennent à root, et `admin` n'a pas
de HOME inscriptible (rootfs en lecture seule). Pour importer un modèle :

```text
usb mount /dev/sdb1        # clé préparée depuis l'hôte, montée en lecture seule
model import /run/usb/mon.gguf
model pull CLE             # ou téléchargement HTTPS sur la machine
```

Un dépôt d'import inscriptible par `admin` (ou un transfert SSH contrôlé)
reste à concevoir et à tester : « restant à vérifier ».

Administration depuis SSH (mot de passe sudo demandé à chaque commande) :

```sh
sudo ai set context 2048
sudo model pull tiny
sudo update status
```

Première configuration, depuis la console physique (root) ou le menu `os` →
**Administration et SSH** :

```text
sshctl password              # mot de passe sudo (12 caractères minimum)
sshctl import /run/cle.pub   # ou sshctl paste
sshctl start                 # ou stop pour désactiver
```

Configuration (`/etc/ssh/sshd_config`) : `Port 22`,
`AuthorizedKeysFile /cfg/ssh/admin_authorized_keys`, `AllowUsers admin`,
`PubkeyAuthentication yes`, `PasswordAuthentication no`,
`PermitRootLogin no`, `AuthenticationMethods publickey`,
`AllowTcpForwarding local`, `X11Forwarding no`. Le service ne démarre que
si `admin_authorized_keys` est non vide et si `/cfg/ssh/disabled` est
absent. Les clés hôte sont générées au premier démarrage sur CFG.

`admin.py` reconstruit `/etc/shadow` en liant `/run/aios-shadow` (le rootfs
reste en lecture seule) à partir de l'empreinte `/cfg/aios/admin.hash`. Le mot
de passe sudo est donc persistant entre les slots A/B, sans être dans
l'image. Dépendance à vérifier : `/usr/bin/mkpasswd` (paquet Buildroot
`whois`), sans activation explicite dans les defconfig à la rédaction —
contrôler la configuration résolue et le contenu du SquashFS.

## 9. Signature et mise à jour (outils bas niveau)

```sh
ssh-keygen -Y sign -f CLE_PRIVEE -n aios-release manifest.json
ssh-keygen -Y verify -f /cfg/aios/release.signers -I aios \
           -n aios-release -s manifest.json.sig < manifest.json
grub-editenv /boot/grub/grubenv list
```

`grub-editenv` n'est utilisable que sur l'ESP montée (opération réservée à
`update`). Utiliser `update status` plutôt qu'une manipulation manuelle.

## 10. Firmware et modules

```sh
lsmod
modprobe i915
dmesg | grep -i firmware
dmesg | grep -iE 'amdgpu|i915|iwlwifi|rtw|ath'
```

Les firmwares sont intégrés à l'image (`linux-firmware` sélectionné) :
i915, amdgpu/radeon, Intel Wi-Fi, Atheros, Realtek, Broadcom. En cas de
firmware manquant, `dmesg` indique le nom exact demandé : le noter et
l'ajouter à la sélection lors d'un prochain build.

> Un mécanisme d'ajout de firmware à chaud sur la machine installée n'est
> pas fourni à ce jour : « restant à vérifier ».

## 11. Journaux et diagnostic rapide

```sh
cat /run/boot.log
dmesg | tail -50
tail -n 50 /data/logs/llama-server.log
logs ai
logs kernel
cat /proc/loadavg
top                               # q pour quitter
ps                                # BusyBox
pidof llama-server
```

Kit de diagnostic en cas d'incident :

```sh
uname -a
cat /proc/cmdline
cat /proc/swaps
df -h
free -m
ip -br addr
cat /run/boot.log
dmesg | tail -80
tail -n 80 /data/logs/llama-server.log
```

## 12. Règles de prudence

- Rootfs en lecture seule : ne pas essayer d'écrire dans `/usr` ou `/etc`.
- Privilèges : console physique = root ; mot de passe root verrouillé ;
  `sudo` réservé à `admin` avec son mot de passe personnel ; ne pas donner
  de shell ni de privilèges au compte moteur `aios`.
- `install-os`, `mkfs`, `sgdisk --clear`, `dd`, `swapoff` sont destructifs :
  confirmation explicite obligatoire.
- Ne pas modifier les UUID/PARTUUID à la main : les profils et GRUB les
  référencent.
- Ne pas parser la sortie humaine de `lsblk`/`df` dans un script : utiliser
  `sfdisk --json`, `blkid -o export`, `/sys` (c'est ce que fait le code).
- Ne pas lancer `pgrep -f` pour vérifier un service : utiliser `pidof` ou
  l'identité cgroup.
