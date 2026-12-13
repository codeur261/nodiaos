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

## Catalogue hors ligne et fichiers de modèles

Le catalogue `/etc/aios/models.json` est fourni par le rootfs, sans poids
embarqués. Les quatre identifiants actuels sont `tiny`, `lfm2.5:350m`,
`lfm2:350m` et `smolvlm:256m`. Chaque fiche contient le nom du fichier,
la taille attendue, le SHA256, une URL HTTPS figée sur une révision,
le nombre de paramètres, le contexte annoncé, le type et un lien vers les
conditions de l’éditeur. `tiny` reste un test technique, pas un modèle de
conversation représentatif. Le contexte du catalogue est informatif : il
ne remplace pas le réglage du profil ni la validation du modèle chargé.

`scripts/check-models.py`, appelé par `scripts/check-rootfs.sh`, contrôle
la structure du catalogue et les références figées avant assemblage.
`model search`, `model info` et `model terms` consultent ces données hors
ligne ; les liens de conditions demandent une connexion pour être ouverts.
IAOs affiche ces liens, sans gérer les licences des modèles.

Les fichiers locaux résident dans `/data/models`, les transferts partiels
dans `/data/downloads/<sha256>.part` et la sélection dans le lien
`/data/models/current.gguf`. Le téléchargement utilise curl en HTTPS avec
reprise, contrôle de place, taille et SHA256 avant publication par lien
physique. `/cfg/aios/download-kib` conserve la limite par transfert en Kio/s
(`0` : illimitée). L’import local contrôle l’en-tête GGUF ; ce contrôle ne
prouve ni la compatibilité avec llama.cpp ni celle du tokenizer.

L’avertissement mémoire compare actuellement la taille du fichier principal
plus 768 Mio de réserve à `MemAvailable`. Il ne bloque pas l’installation,
n’utilise pas le swap comme capacité garantie et ne remplace pas un test
de chargement sous la limite cgroup. La somme modèle + projecteur n’est
pas encore prise en compte dans cet avertissement.

## Projecteur multimodal (`mmproj`)

Une fiche de type `vision` peut décrire un second GGUF avec ses propres
taille, empreinte et URL. `model pull smolvlm:256m` traite les deux fichiers
successivement. Le nom local du projecteur est dérivé du modèle :
`mon.gguf` → `mon.mmproj.gguf`, même si son nom distant diffère.
`model mmproj /chemin` importe un projecteur pour le modèle local actif ;
`model mmproj off` retire cette association. Le serveur reçoit `--mmproj`
au prochain lancement quand le compagnon existe. Cette association n’est
pas proposée pour un modèle de la bibliothèque externe en lecture seule.

Les deux fichiers ne constituent pas une transaction unique : si le second
transfert échoue, le premier peut rester installé. La sélection précédente
est conservée. Un en-tête GGUF valide ne prouve pas l’adéquation du projecteur
au modèle. Les collisions de noms, les liens symboliques de compagnons et
la vérification des fichiers déjà présents lors d’une reprise partielle
font l’objet des objections de la [revue statique](review-models-2026-12-13.md).
Le chargement vision réel reste à vérifier ; la présence de l’option dans
la commande ne constitue pas une validation multimodale.

## Profils, embeddings et modèles de conversation

`/cfg/aios/engine.json` conserve les réglages globaux. Une surcharge par
modèle est identifiée à partir du chemin résolu, de la taille et des
64 premiers Kio du GGUF. `autostart`, `port` et `memory` restent globaux.
Les autres paramètres peuvent être surchargés par modèle ; `ai set
--global …` modifie les valeurs globales sans retirer ces surcharges.
La configuration candidate est validée avant modification du service et
publiée après acceptation du redémarrage lorsqu’un serveur tourne.

| Réglage | Valeurs | Effet au lancement |
|---|---|---|
| `embeddings` | `on`, `off` | `--embeddings` en mode serveur ; discussion web désactivée |
| `pooling` | `auto`, `none`, `mean`, `cls`, `last`, `rank` | `--pooling` en mode embeddings ; `auto` laisse choisir le moteur |
| `jinja` | `on`, `off` | `--jinja` ou `--no-jinja` |
| `chat-template` | `auto`, nom intégré, chemin absolu | Métadonnées du GGUF, `--chat-template` ou `--chat-template-file` |

`api embed TEXTE` appelle `/v1/embeddings` et vérifie la présence de valeurs
numériques finies avant d’afficher dimensions et nombre de vecteurs.
`api ask`, `api test TEXTE` et `api web` sont refusés en mode embeddings ;
`api test` sans texte reste un contrôle de santé. La capacité du modèle à
produire les vecteurs et le choix du pooling restent à vérifier au
chargement. Le catalogue actuel ne contient aucune fiche de type `embedding`.

Un fichier de conversation doit se résoudre sous `/cfg/aios` ou `/data`,
être un fichier ordinaire dont le chemin final n’est pas un lien symbolique,
et ne pas dépasser 64 Kio. Les répertoires parents peuvent contenir des
liens si le chemin résolu reste dans ces emplacements. L’usage d’un fichier
externe exige `jinja on`. Le pré-vol exige le bit de lecture « autres »
(`0o004`) sur le fichier et le bit d’exécution « autres » (`0o001`) sur
chaque répertoire jusqu’à la racine CFG/DATA incluse ; un fichier `0600` ou
un parent fermé est refusé. Cette règle est conservatrice : un fichier
`0640` lisible par groupe (mais pas par « les autres ») est refusé — utiliser
`chmod 0644`. Les ACL et règles propriétaire/groupe fines ne sont pas
émulées ; un accès effectif dépend aussi du chemin réellement transmis au
serveur. `/cfg` seul n’est pas la racine acceptée par le code : les fichiers
CFG doivent être placés sous `/cfg/aios`.

Le parseur vérifie la syntaxe sans ouvrir le fichier ; `check_settings`
contrôle ensuite son existence et les contraintes d’exécution. Cette
séparation permet à `ai set chat-template auto` de réparer un profil après
suppression du fichier, tout en refusant un démarrage avec le fichier absent.
Le prompt système se transmet dans les messages de la requête de discussion.

Ces parcours sont regroupés dans `os` → **IA, modèles et API** : catalogue,
limite de débit et projecteur ; **Paramètres avancés** : embeddings, pooling,
Jinja et modèle de conversation. L’aide `aide ai` / `help --en ai` et
`aide model` / `help --en model` expose les commandes correspondantes.
La [procédure d’installation](installation.md) décrit leur usage.

## Mesures du moteur : `ai stats`

`ai stats` interroge `/props` et `/metrics` du serveur pour le contexte,
les slots, le débit moyen, les requêtes en cours/en attente et les tokens
réutilisés. L’estimation du cache KV provient des métadonnées GGUF et du
profil ; la ligne « KV réel » lit la dernière valeur `llama_kv_cache: size =`
du journal `/data/logs/llama-server.log`, ou affiche `-` si elle manque.
Cette valeur représente une allocation annoncée par le moteur, pas une
mesure de l’occupation actuelle du cache. Le journal étant partagé entre
les lancements, un marqueur `=== launch ===` est écrit avant chaque
démarrage ; `ai stats` ne retient la dernière ligne KV que si elle suit le
dernier marqueur, et affiche `-` sinon.

La mémoire courante, le pic et le swap sont lus respectivement dans
`/sys/fs/cgroup/nodia/memory.current`, `memory.peak` et
`memory.swap.current`, puis affichés en Mio entiers. Ils concernent le groupe
du moteur ; ils n’incluent pas toute la mémoire du système ni toute la VRAM.
Le pic est celui du cgroup depuis sa création, sans remise à zéro par
lancement (la réinitialisation de `memory.peak` est liée au descripteur de
fichier dans le noyau, pas partageable entre deux commandes `ai`).
Si `/props` indique que le modèle dort après inactivité, la commande le
signale et retourne avant ces mesures.

### État de validation de ces ajouts

Implémenté dans les sources ; compilation et banc `--profiles` annoncés
par OpenCode, non certifiés par cette revue du dépôt. Le test hôte isolé
`tests/chat-template-recovery.py` couvre la réparation persistante globale
et par modèle, serveur arrêté et redémarrage simulé. Il ne lance pas
llama-server. Aucune nouvelle compilation ni VM n’est lancée par cette
intervention. Les tests QEMU doivent être rattachés aux artefacts exacts ;
vision réelle, modèle d’embeddings représentatif et validation physique
de ces parcours restent à vérifier.

## Vulkan (étape D)

DRM (i915/amdgpu) + libdrm + Mesa (ANV Intel / RADV AMD) + Vulkan Loader +
fichiers ICD + backend Vulkan de llama.cpp. **Aucun** X11/Wayland/GLX.
Vulkan logiciel (lavapipe/llvmpipe) exclu : pas d'inférence CPU via Vulkan.
NVIDIA : utilisable en CPU, accélération hors périmètre V1.
