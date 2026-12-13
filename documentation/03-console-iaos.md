# 03 — Console IAOs : toutes les commandes

Sources : `board/aios/overlay/usr/bin/nodia`,
`board/aios/overlay/usr/lib/nodia/*.py`,
`package/aios-installer/files/aios-setup`,
`board/aios/post-build.sh`.

La console est en **français par défaut**. Pour l'anglais : `nodia --en`,
`aide --en`, ou `lang en` (persistant sur CFG). La variable `AIOS_LANG=en`
seule n'est pas fiable avec le lanceur `nodia`, qui réexporte la langue
enregistrée. Les messages d'erreur sont bilingues.

## 1. Accès

Modèle cible (AGENTS.md, PLAN.md D23) :

| Accès | Commande / condition |
|---|---|
| Console physique (écran/clavier) | root direct via `nodia-console` ; mot de passe root **verrouillé** |
| Console série (QEMU) | `-serial mon:stdio`, shell root via `nodia-console` |
| SSH | `ssh admin@IP` — **clé publique uniquement** ; jamais `root` ni `aios` |
| `sudo` | `admin` uniquement, mot de passe personnel redemandé à chaque commande |
| Moteur | compte `aios`, `/usr/sbin/nologin`, aucun privilège |
| QEMU depuis l'hôte | `ssh -p 2222 admin@127.0.0.1` |

État du code à la rédaction : le modèle est implémenté dans les sources mais
pas encore compilé/testé sur une image courante. `sshd_config` lit
`/cfg/ssh/admin_authorized_keys` et n'autorise que `admin` ; `users.txt`
passe `aios` en `nologin` et ajoute `admin` ; `sudoers` autorise
`admin ALL=(root) PASSWD: ALL` ; `admin.py` applique l'empreinte du mot de
passe sudo persistée dans `/cfg/aios/admin.hash` ; le menu `os` →
**Administration et SSH** expose clé, mot de passe, activation/désactivation.

Les commandes d'administration (`ai set`, `model`, `net`, `wifi`, `pkg`,
`install-os`, `update`, `sshctl`, `ram swap`, `services`, `lang`) exigent
**root**. Depuis SSH, les préfixer par `sudo` (mot de passe `admin`
redemandé). Sans `sudo` fonctionnel, revenir à la console physique ; les
commandes refusent alors l'exécution (`Utilisez la console locale.`).

Le shell de connexion affiche le tableau de bord (`accueil`). Alias
disponibles : `help` → `aide`, `ll`, `..`.

Commandes créées comme liens vers `nodia` (donc valides telles quelles) :

```text
accueil  aide  help  menu  config  ai  chat  model  lang  status  doctor
os  pkg  wifi  net  monitor  api  engine  update  cpu  gpu  ram  disk  usb
sshctl  services  logs  dev  hardware  install-os
```

## 2. Aide et langue

```text
aide                      # guide général
aide ai | model | net | wifi | os | api
aide --en model           # guide en anglais, sans changer la langue
lang                      # afficher la langue courante
lang fr | lang en         # enregistrer sur /cfg (root)
nodia --fr | nodia --en   # forcer la langue d'une session
```

`lang` écrit `/cfg/aios/lang`. En Live, CFG est en RAM : le choix est perdu
au redémarrage.

## 3. Tableau de bord et diagnostic

| Commande | Effet |
|---|---|
| `accueil` | logo, noyau, CPU, RAM, interfaces, modèle actif |
| `status` | espace `/cfg` `/data` + `ai status` |
| `doctor` | vérifie `/cfg`, `/data`, `llama-server`, `sshd`, `dialog`, modèle actif |
| `menu` / `config` | menu `dialog` (aios-setup) |
| `os` | ouvre le menu |
| `os help` | aide de l'administration locale |
| `os status` | identique à `status` |
| `os doctor` | identique à `doctor` |
| `os config` / `os menu` | menu |
| `os lang fr|en` | langue |
| `os info` | rapport matériel complet |
| `os cpu` / `os gpu` / `os ram` | section CPU / GPU-Vulkan / mémoire |
| `os hardware` | rapport matériel |
| `os monitor` | moniteur temps réel |
| `os logs` | journal de démarrage |
| `os disk` / `os usb` / `os net` / `os ip` / `os wifi` / `os ssh` | raccourcis |
| `os ai` / `os models` / `os api` / `os services` / `os pkg` | raccourcis |
| `os install` | liste des disques installables |
| `os update` | état des slots |
| `os reboot` / `os off` | redémarrage / extinction (root) |

`os <action>` réécrit l'action : `info→hardware`, `ip→net`,
`ssh→sshctl`, `install→install-os`, `off→poweroff`, `models→model`.

## 4. Moteur d'inférence — `ai`, `api`, `engine`

`ai`, `api` et `engine` partagent le même routeur. Sans action, `ai`/`api`
affichent l'état ; `engine` sans action affiche la version de llama-server.

### 4.1 Cycle de vie

```text
ai start              # démarre llama-server (modèle actif requis)
ai stop               # arrête et libère le cgroup
ai restart            # arrêt puis démarrage
ai status             # URL locale, backend, PID ; teste si actif
ai info               # synonyme de status
ai test               # test HTTP /health
ai models             # GET /v1/models
ai ask "Bonjour"      # génération locale (llama-completion), n-predict = max-tokens
ai bench              # llama-bench (p,8 / n,4 / r,1)
ai logs               # 40 dernières lignes de /data/logs/llama-server.log
ai version | ai list  # llama-server --version
ai monitor | ai stats # moniteur (boucle) ; `monitor once` pour un passage
ai run [MODELE]       # sélectionne puis lance llama-cli interactif
ai chat               # discussion directe (llama-cli -cnv), sans serveur
```

`ai status` affiche `http://127.0.0.1:PORT backend=cpu|vulkan PID: …`, puis
`LAN IPv4` si l'accès réseau est activé.

### 4.2 API réseau

```text
api status            # état du serveur
api test              # /health
api test "Once"       # /completion avec le prompt
api models            # /v1/models
api lan               # HTTP sur 0.0.0.0 + clé (confirmation, root)
api key               # affiche la clé API (64 hex)
api local             # revient à 127.0.0.1 uniquement (root)
```

- Par défaut : écoute **127.0.0.1**, sans authentification.
- `api lan` : écoute `0.0.0.0`, exige `Authorization: Bearer <clé>`,
  redémarre le serveur si nécessaire.
- La clé est stockée dans `/cfg/aios/api.key` (persistante) et copiée pour le
  processus dans `/run/nodia/lan.key`.
- Ne jamais exposer ce port sur un réseau non maîtrisé.

### 4.3 Réglages — `ai config|set|reset|estimate|profile`

```text
ai config                    # valeurs effectives
ai set context 2048          # par modèle
ai set --global threads 2    # socle (ou sans modèle actif)
ai set backend auto|cpu|vulkan
ai set kv q8_0               # règle K et V
ai set kv-k f16              # seulement K (kv-v pour V)
ai set flash auto|on|off
ai estimate                  # poids + cache KV + tampons (pas un benchmark)
ai profile                   # global + surcharge du modèle
ai reset                     # réinitialise le modèle actif
ai reset --global            # réinitialise le socle
```

Paramètres (bornes vérifiées par le code) :

| Clé | Type / valeurs | Défaut | Remarque |
|---|---|---|---|
| `context` | 128..1 048 576 | 512 | tokens par requête |
| `threads` | 1..nproc | min(nproc,4) | |
| `threads-batch` | 1..nproc | min(nproc,4) | |
| `port` | 1024..65535 | 8080 | global |
| `memory` | 128..RAM−max(768,RAM/4) MiB | calculé | limite cgroup, global |
| `backend` | `auto`,`cpu`,`vulkan` | `auto` | |
| `autostart` | `on`,`off` | `on` | global |
| `parallel` | 1..16 | 1 | slots serveur |
| `batch` / `ubatch` | 1..8192 | 256 / 128 | `ubatch ≤ batch` |
| `flash` | `auto`,`on`,`off` | `auto` | |
| `shift` | `on`,`off` | `off` | context shift |
| `cache-prompt` | `on`,`off` | `on` | réutilise les préfixes de prompt (serveur) |
| `idle` | 0..86 400 | 0 | décharge le modèle après N s sans activité ; 0 = jamais |
| `kv-k` / `kv-v` | `f16`,`q8_0`,`q4_0` | `f16` | |
| `kv-device` | `auto`,`cpu` | `auto` | |
| `gpu-layers` | 1..2048 | 99 | Vulkan |
| `temp` | 0..5 | 0.8 | |
| `seed` | −1..4 294 967 295 | −1 | |
| `top-k` | 0..10 000 | 40 | |
| `top-p` / `min-p` | 0..1 | 0.95 / 0.05 | |
| `repeat-penalty` | 0..5 | 1.0 | |
| `max-tokens` | 1..1 048 576 | 128 | `≤ context` |

Contraintes :

- `ubatch ≤ batch` ;
- cache V quantifié (`q8_0`, `q4_0`) **exige** Flash Attention non désactivé ;
- `max-tokens ≤ context` ;
- le cache KV estimé doit tenir dans `memory` (sauf backend Vulkan avec
  `kv-device auto`).

Comportement de `ai set` : une modification pendant que le serveur tourne
provoque un redémarrage avec la configuration candidate ; si le serveur la
refuse, le fichier précédent est réécrit et un redémarrage avec les anciennes
valeurs est **tenté**. Ce second démarrage peut lui aussi échouer : vérifier
`ai status` et `ai logs` (pas de garantie de retour automatique du service).

`backend auto` choisit Vulkan si un GPU **matériel** Vulkan est détecté
(`vulkaninfo --summary`, exclusion llvmpipe/lavapipe/swiftshader), sinon
CPU. `backend vulkan` échoue si aucun GPU matériel n'est trouvé.

## 5. Modèles — `model`

```text
model list                       # /data/models + modèle actif
model search [terme]             # catalogue hors ligne
model recommend                  # estimation RAM/CPU, sans benchmark
model info KEY|FICHIER.gguf
model pull KEY                   # HTTPS, reprise, SHA256 (confirmation)
model verify KEY|FICHIER.gguf    # en-tête GGUF + taille + SHA256
model use KEY|FICHIER.gguf       # sélection (démarre le serveur si autostart)
model import /chemin/mon.gguf    # copie vers /data/models
model rm KEY|FICHIER.gguf        # refuse le modèle actif
model disk                       # état de la bibliothèque externe
model disk /dev/sdX1             # mémorise une partition ext4 en lecture seule
model disk off                   # démonte (aucun fichier effacé)
model use disk:mon.gguf          # utilise un GGUF du disque externe
```

Catalogue actuel (`/etc/aios/models.json`) :

| Clé | Fichier | Taille |
|---|---|---|
| `tiny` | `stories260K.gguf` | 1 185 376 o (test technique) |
| `lfm2.5:350m` | `LFM2.5-350M-Q4_0.gguf` | 219 309 792 o |
| `lfm2:350m` | `LFM2-350M-Q4_0.gguf` | 219 306 944 o |

Points importants :

- `model pull` télécharge dans `/data/downloads` via `curl` HTTPS, reprend
  un `.part`, vérifie taille et SHA256, puis renomme ;
- le fichier `current.gguf` est un lien vers le modèle actif ;
- `model disk` refuse un disque occupé, ambigu ou contenant du swap ; montage
  `ro,noload` après double vérification PARTUUID/diskseq ;
- un GGUF valide n'est pas une garantie de compatibilité (architecture,
  tokenizer, opérations) ;
- les modèles ne sont **pas** inclus dans l'image.

## 6. Réseau et Wi-Fi — `net`, `wifi`

```text
net                          # ip -br addr
net status | net ip          # idem
net route                    # ip route
net dns                      # /etc/resolv.conf
net usage                    # /proc/net/dev
net test                     # curl HEAD https://huggingface.co (TLS)
net dhcp eth0                # DHCP sur une interface (root)
net static eth0 192.168.1.25/24 192.168.1.1 192.168.1.1
```

`net static` prend 4 arguments après l'action : interface, adresse CIDR,
passerelle, DNS. La configuration est écrite dans `/cfg/aios/network.json`
et appliquée immédiatement ; `net boot` (interne, au démarrage) la rejoue.
Au boot, si ce profil échoue, `S40network` journalise l'échec puis tente le
**DHCP filaire** : l'adresse effective peut donc différer du profil voulu.
Un échec TLS lié à l'horloge doit être corrigé côté temps, jamais en
désactivant la vérification des certificats.

```text
wifi list                    # iw dev
wifi scan                    # SSID + signal
wifi status                  # iw dev <iface> link
wifi connect SSID            # demande le mot de passe WPA2 (8–63 car.)
wifi disconnect              # arrête wpa_supplicant/DHCP, interface down
wifi forget                  # supprime /cfg/aios/wifi.conf et le profil sans fil
```

`wifi connect` écrit `/cfg/aios/wifi.conf`, enregistre un profil DHCP sans fil
et l'applique. Une seule interface sans fil est gérée.

## 7. Paquets — `pkg`

Relais vers `aios-pkg` (opkg) ; root et `/data` monté requis.

```text
pkg                    # paquets installés (list-installed)
pkg installed          # idem
pkg list               # paquets disponibles
pkg update             # met à jour les index de dépôts
pkg install ./app.ipk  # fichier local
pkg install NOM        # depuis un dépôt configuré
pkg remove NOM
```

Les dépôts sont lus dans `/cfg/aios/opkg-feeds.conf`. Les URL et options
`-…` sont refusées en argument. Le verrou est `/data/apps/.aios-pkg.lock`.

## 8. Surveillance et services

```text
monitor           # boucle 2 s, Ctrl+C pour quitter
monitor once      # un seul passage
```

Affiche : heure, charge CPU, mémoire, espace DATA, PID llama.cpp,
consommation cgroup IA, `/proc/net/dev`.

```text
sshctl status | fingerprint   # empreinte clé hôte, état sshd, root/aios OFF
sshctl keys                   # clés admin autorisées
sshctl import /run/cle.pub    # ajoute une clé publique (root/sudo)
sshctl paste                  # colle une clé publique sur stdin
sshctl password               # définit/change le mot de passe sudo (console)
sshctl start | stop | restart # active/désactive/relance SSH (root/sudo)
```

- Les clés vont dans `/cfg/ssh/admin_authorized_keys`.
- `sshctl stop` crée `/cfg/ssh/disabled` ; `sshctl start` l'efface et exige
  au moins une clé admin.
- `sshctl import`/`paste` vérifient le type de clé (`ssh-ed25519`,
  `ssh-rsa`, `ecdsa-sha2-…`), refusent les fichiers multilignes et les
  doublons, puis démarrent SSH si nécessaire.
- `sshctl password` exige un terminal local sur système installé, un mot de
  passe de 12–128 caractères imprimables, et enregistre une empreinte
  yescrypt dans `/cfg/aios/admin.hash`. `sudo` redemande ce mot de passe à chaque
  commande (`timestamp_timeout=0`).
  **Dépendance** : `admin.py` appelle `/usr/bin/mkpasswd` (paquet Buildroot
  `whois`). Aucune activation explicite `BR2_PACKAGE_WHOIS` dans les
  defconfig à la rédaction : vérifier la configuration résolue et le
  SquashFS ; si absent, ajouter `BR2_PACKAGE_WHOIS=y` et recompiler.
- L'ancien fichier `/cfg/ssh/authorized_keys` (compte moteur) n'est plus lu.

```text
services list | status
services start|stop|restart ai
services start|stop|restart ssh
```

`services list` surveille `sshd`, `llama-server`, `chronyd`,
`wpa_supplicant`, `crond`.

## 9. Journaux, disques, USB, développement

```text
logs boot      # tail -n 80 /run/boot.log
logs ai        # tail -n 40 /data/logs/llama-server.log
logs kernel    # dmesg
```

```text
disk list | info   # lsblk NAME,TYPE,SIZE,MODEL,FSTYPE,MOUNTPOINTS
disk usage         # df -h
```

```text
usb list                 # même liste
usb mount /dev/sdb1      # ext4 ou FAT, montage lecture seule dans /run/usb
usb eject                # umount /run/usb
```

`usb mount` vérifie que le périphérique est bien USB, de type bloc, non
monté, et monte avec `ro,nosuid,nodev,noexec` (+ `noload` pour ext4).

```text
dev status               # python3, node, npm, git, clang, clang++, make
dev new python MONPROJET # /data/projects/MONPROJET/main.py
dev new node MONPROJET   # index.js
dev new cpp MONPROJET    # main.cpp
```

> `dev new` est implémenté, mais la compilation native dans l'image n'a
> jamais été validée (en-têtes/libc/cmake manquants dans l'ancien SDK).
> Voir `docs/audit.md` et `PLAN.md` (C1–C12).

## 10. Mémoire et swap — `ram swap`

```text
ram                   # section MEM du rapport matériel
ram swap              # état : taille prévue, swappiness, /proc/swaps
ram swap 2 35 on      # 2 Gio, swappiness 35, zram activé (root)
ram swap 16 60 off    # réglages par défaut
```

- plage : **1–256 Gio**, swappiness **1–200**, zram `on|off` ;
- disponible uniquement sur un système **installé** (refusé en Live) ;
- écrit `/cfg/aios/swap.json`, appliqué au démarrage suivant ;
- le fichier swap est `/data/.aios-swap` (créé en staging, `mkswap -L
  IAOS_SWAP`, vérifié avant remplacement) ;
- zram : maximum 2 Gio, priorité 100, complément du swap disque ;
- l'installateur réserve 16 Gio de swap par défaut dans DATA.

Menu équivalent : `menu` → **Mémoire et swap** (taille, swappiness, zram).

## 11. Installation — `install-os`

```text
install-os list            # disques éligibles (24 Gio min. annoncés)
install-os /dev/vdb        # installation sur le disque entier
os install                 # raccourci vers list
```

Prérequis vérifiés : x86-64, ≥ 2 cœurs, ≥ 4 Gio de RAM, disque indépendant
(sans le support Live, sans swap actif, non occupé), espace suffisant pour
deux slots + 16 Gio de swap.

Déroulé :

1. affiche le disque (modèle, série, taille en octets) ;
2. demande de recopier exactement `ERASE /dev/vdb <diskseq>` ;
3. re-vérifie diskseq et identité du descripteur ouvert ;
4. crée 6 partitions GPT (`BIOS_BOOT`, `ESP`, `SYS_A`, `SYS_B`, `CFG`,
   `DATA`), formate, écrit les slots, provisionne le swap ;
5. installe GRUB BIOS et UEFI (`BOOTX64.EFI`) et vérifie la table ;
6. message final : retirer le support et démarrer sur le disque.

Toute autre réponse que le jeton exact annule. Ne jamais lancer cette
commande sur un disque physique sans confirmation explicite de l'utilisateur.

## 12. Mise à jour et rollback — `update`

```text
update status          # slot=A|B stable=… trial=…
update trust CLE.pub   # installe LA clé de confiance (une seule fois)
update apply DOSSIER   # vérifie la signature puis écrit le slot inactif
update confirm         # valide l'essai en cours (après redémarrage)
update rollback        # annule l'essai / revient au slot stable
```

- manifeste signé Ed25519, espace de noms `aios-release` ;
- la clé privée ne doit **jamais** entrer dans l'image ; signature hors
  ligne avec `scripts/sign-update.py` (voir §13) ;
- `update apply` monte le slot inactif, vérifie les empreintes, écrit
  noyau/initramfs/rootfs/manifeste, puis programme un démarrage d'essai
  unique via `grubenv` (`aios_once`) ;
- `update confirm` fige le slot ; sans confirmation, le prochain démarrage
  revient au slot stable ;
- une coupure pendant l'écriture est prévue par le staging, mais n'est pas
  certifiée sur les images courantes.

> La présence de SYS_A/SYS_B ne suffit pas à garantir un rollback : seuls
> des tests réels (voir `tests/update-qemu.py`) le démontrent.

## 13. Signature d'une release (hôte)

```sh
python3 scripts/sign-update.py CLE_PRIVEE DOSSIER_VIDE
# --source chemin/vers/output-cpu/images/aios (défaut)
```

Le dossier produit contient `vmlinuz`, `initramfs.cpio.gz`,
`rootfs.squashfs`, `manifest.json`, `manifest.json.sig`. Copier la clé
publique à côté (ex. `key.pub`) puis, sur la machine cible :
`update trust key.pub`.

## 14. Extinction et redémarrage

```text
reboot
poweroff
os reboot
os off
```

`reboot`/`poweroff` exigent root. `poweroff -f` est utilisé par certains
tests pour couper QEMU rapidement.

## 15. Codes et messages fréquents

| Message | Cause probable |
|---|---|
| `Utilisez la console locale.` | commande d'administration lancée sans root (ni `sudo`) |
| `/cfg non monté` / `/data non monté` | disque installé incomplet, ou Live sans tmpfs |
| `Aucun modèle actif. Tapez : aide model` | `current.gguf` absent |
| `Moteur déjà actif : ai stop` | serveur llama.cpp déjà lancé |
| `Serveur arrêté : ai start` | requête API sans serveur |
| `Aucun GPU Vulkan matériel détecté.` | backend `vulkan` sans GPU matériel |
| `SHA256 OK` | modèle vérifié (pas une preuve de compatibilité) |
| `SHA256 incorrect` | téléchargement partiel ou corrompu : relancer `model pull` |
| `Annulé.` | confirmation refusée (installation, clé, etc.) |

## 16. Ajouter une commande utilisateur (règle projet)

Depuis la mise à jour d'`AGENTS.md`, une nouvelle fonction destinée à
l'utilisateur n'est pas close par une simple commande. Checklist :

1. **Parcours dans `os`** : la fonction doit être accessible depuis le menu
   `os`/`aios-setup` sans saisir de commande.
2. **Aide FR/EN** : ajouter l'entrée dans `USAGE` (`system.py`) ou le guide
   `nodia`, avec les deux langues.
3. **Test du parcours** : couvrir le menu et la commande dans
   `tests/console-qemu.py` (ou un test dédié) ; exécuter réellement.
4. **Documentation** : mettre à jour ce dossier et signaler l'état
   (`implémenté / compilé / testé QEMU / testé matériel / restant`).
5. **Droits** : respecter le modèle console root / SSH `admin` / `sudo` /
   moteur `aios` sans privilèges.

