# 06 — Référence rapide

## Hôte (dépôt `nodiaOs`)

```sh
# Build
make cpu                         # socle sans Vulkan
make full                        # CPU + Vulkan
JOBS=2 make cpu                  # limiter la RAM
scripts/build.sh cpu|full

# Contrôles
make check-rootfs
scripts/verify-config.sh
scripts/audit-isa.sh output-cpu/target
scripts/compare-builds.sh buildA buildB

# Images (sudo -n)
make disk                        # images/aios.img
make live                        # images/aios-live.img
make netboot                     # images/aios-netboot.img + netinstall/
make serve IP=192.168.1.10       # HTTP 8090

# QEMU
make run-bios
make run-uefi
scripts/run-qemu.sh --bios --disk work/test.img --ssh-port 2250
scripts/run-qemu.sh --bios --disk work/test.img --api-port 18081 --test-disk work/blank.img

# Empreintes / inspection
sha256sum -c images/aios.img.sha256
sgdisk -p images/aios.img
unsquashfs -l output-cpu/images/aios/rootfs.squashfs | less

# Tests (copies jetables, ports distincts)
python3 tests/console-qemu.py bios
python3 tests/console-qemu.py uefi
python3 tests/inference-qemu.py
python3 tests/install-qemu.py
python3 tests/media-qemu.py live
python3 tests/media-qemu.py netboot
python3 tests/update-qemu.py
python3 tests/memory-qemu.py
python3 tests/memory-qemu.py --profiles
python3 tests/memory-qemu.py --access
```

## Accès

| Quoi | Comment |
|---|---|
| Console locale/série | root direct (`nodia-console`), mot de passe root verrouillé |
| SSH | `ssh admin@IP` (clé publique uniquement) |
| QEMU | `ssh -p 2222 admin@127.0.0.1` |
| `sudo` | compte `admin`, mot de passe personnel |
| Moteur | compte `aios`, `nologin`, sans privilèges |

État : modèle `admin`/`sudo` implémenté dans les sources (menu `os` →
Administration et SSH) mais **pas compilé/testé sur une image courante**.
Première configuration sur la console :

```text
sshctl password            # mot de passe sudo (12 car. min.)
sshctl import /run/cle.pub # ou sshctl paste
sshctl start
```

## Console IAOs — l'essentiel

```text
accueil                 tableau de bord
aide | aide --en …      aide FR/EN
lang fr | lang en       langue persistante
doctor                  diagnostic
menu | os               menu de configuration
status                  mémoire/stockage/moteur

os cpu | os gpu | os ram | os info
os disk | os usb | os net | os wifi | os ssh
os install | os update | os reboot | os off

ai start | ai stop | ai restart | ai status | ai logs | ai test
ai ask "Bonjour" | ai bench | ai run [modele] | ai chat
ai config | ai set context 2048 | ai set --global threads 2
ai set backend auto|cpu|vulkan
ai set kv q8_0 | ai set flash auto|on|off
ai set cache-prompt on|off | ai set idle 300
ai estimate | ai profile | ai reset [--global]
api lan | api local | api key | api models
chat                    discussion directe sans serveur

model list | model search | model recommend | model info tiny
model pull tiny | model verify tiny | model use tiny | model rm tiny
model import /chemin/mon.gguf
model disk /dev/sdb1 | model disk off | model use disk:mon.gguf

net | net ip | net route | net dns | net test
net dhcp eth0
net static eth0 192.168.1.25/24 192.168.1.1 192.168.1.1
wifi list | wifi scan | wifi status | wifi connect SSID
wifi disconnect | wifi forget

pkg installed | pkg list | pkg update
pkg install ./app.ipk | pkg remove NOM

monitor | monitor once
sshctl status | sshctl fingerprint | sshctl keys
sshctl import F.pub | sshctl paste | sshctl password
sshctl start | sshctl stop | sshctl restart
services list | services restart ai|ssh
logs boot | logs ai | logs kernel
disk list | disk usage
usb mount /dev/sdb1 | usb eject
dev status | dev new python|node|cpp NOM

ram swap [GIB SWAPPINESS [on|off]]
install-os list | install-os /dev/vdb
update status | update trust CLE.pub | update apply DIR
update confirm | update rollback

reboot | poweroff
```

## Parcours typiques

### Premier démarrage QEMU

```sh
make disk
scripts/run-qemu.sh --bios --disk work/test.img --ssh-port 2250
# console : accueil, doctor, os cpu, ai status
```

### Installer un petit modèle et servir l'API

```text
model pull tiny          # confirmer le téléchargement HTTPS
model verify tiny
model use tiny           # démarre le serveur si autostart=on
ai status
ai ask "Once"
```

### Exposer l'API sur le LAN (réseau de confiance)

```text
api lan                  # confirmation ; génère la clé
api key                  # noter la clé
net ip                   # relever l'adresse
```

Depuis un client :

```sh
curl -H "Authorization: Bearer CLE" http://IP:8080/v1/models
curl -H "Authorization: Bearer CLE" -H 'Content-Type: application/json' \
     -d '{"prompt":"Bonjour","n_predict":8}' http://IP:8080/completion
```

En local (127.0.0.1), pas d'en-tête d'authentification.

### Changer le contexte / la mémoire

```text
ai estimate
ai set context 2048
ai set memory 2048
ai config
ai restart
```

### Swap après installation

```text
ram swap                 # état
ram swap 2 35 on         # 2 Gio, swappiness 35, zram
# redémarrer pour appliquer
```

### Mise à jour signée

```sh
# hôte : produire une release signée
python3 scripts/sign-update.py CLE_PRIVEE /tmp/release
```

```text
# cible : clé de confiance une seule fois
update trust /run/cle-pub
update apply /run/release
# redémarrer, tester, puis :
update confirm
# en cas de problème :
update rollback
```

## Emplacements clés

| Chemin | Contenu |
|---|---|
| `/cfg/aios/` | langue, moteur, profils, swap, réseau, clé API |
| `/cfg/ssh/` | clé hôte, `admin_authorized_keys`, `disabled` |
| `/data/models/` | GGUF + `current.gguf` |
| `/data/logs/llama-server.log` | journal moteur |
| `/data/.aios-swap` | swap |
| `/run/boot.log` | journal des services |
| `/run/nodia/` | port, backend, clé API runtime, verrous |
| `/run/usb/` | USB monté en lecture seule |
| `/sys/fs/cgroup/nodia/` | limites mémoire du moteur |

## Dépannage express

| Symptôme | Vérifier |
|---|---|
| pas de réseau | `ip -br addr`, `net status`, `cat /run/boot.log` |
| SSH refuse | clé dans `admin_authorized_keys`, `/cfg/ssh/disabled`, `pidof sshd` |
| moteur absent | `ai logs`, `model list`, `ai status`, espace `/data` |
| API 401 | `api lan` actif : en-tête Bearer obligatoire |
| API inaccessible du LAN | `api lan`, pare-feu, bind 0.0.0.0, port |
| modèle refusé | `model verify`, architecture/tokenizer, RAM |
| swap inactif | `ram swap`, `/proc/swaps`, redémarrage nécessaire |
| update refusé | `update status`, clé de confiance, signature Ed25519 |
| TLS échoue | horloge : `chronyc tracking` ; ne pas désactiver les certificats |
| disque non listé | `lsblk`, swap actif, disque du système Live exclu |

## Limites actuelles

- Test physique signalé fonctionnel sur une Surface Tab (rapport utilisateur, non instrumenté) ; matrice matérielle complète restante.
- Vulkan validé sur Intel HD 630 ; AMD et matériel varié à vérifier.
- Netboot et rollback A/B à revalider sur images courantes.
- Reproductibilité bit-à-bit non démontrée.
- Accès `admin`/`sudo` validé sous QEMU.
