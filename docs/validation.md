# Validation

Les étapes suivent la mission : A → G. Toute case « testé » doit correspondre
à une exécution réelle ; rien n'est présumé.

Légende : ✔ implémenté · ⬇ compilé · 🖥 testé QEMU · 💻 testé matériel · ○ restant

## Essais de développement hors certification

Par défaut, `tests/memory-qemu.py` démarre directement le noyau `0eb2c696…` et le
SquashFS `4c63f403…` avec un initramfs modifié et des disques jetables.
Les trois premières lignes de chaque `logs/*-qemu.log` identifient les
artefacts ; `MEMOIRE.md` conserve les empreintes des campagnes successives.

| Parcours | Résultat observé | Limite |
|---|---|---|
| `--profiles` | T24, T37, T40 CPU, récupération et arrêt borné, menu projecteur/conditions, menu Avancés embeddings/jinja, `api embed`, Jinja off/on, template fichier, schéma d’outils, KV f16/q8_0/q4_0, E16 (192 Kio libérés, réveil) | GGUF synthétique |
| `--api` avec `QA_OPENSSL` | HTTPS vérifié, deux clés révoquées (401), nouvelle clé (200) après reboot | CLI OpenSSL cible injecté |
| `--network` avec `QA_WPA` | Paris persistant, restauration IP, JSON invalide, câble tardif et SSH | WPA cible et deux TZif injectés ; pas de radio |
| `--network` avec `QA_WPA`, `QA_NET_TARGET`, `QA_NET_KERNEL` | DHCP avec DNS et route, S35nftables, refus de démarrage réseau sans règles, menu pare-feu, Links UID 65534 et redirection 301 → 200, heure de Paris après redémarrage sans TZ | Noyau de développement, SquashFS recomposé, portail simulé sans authentification, aucune radio |
| `python3 tests/firewall.py` | Menu FR, TCP 22, ouverture puis fermeture des ports API | nftables et noyau **hôte**, espaces réseau isolés |
| `--api` (T39) | Menu Discussion, HTTPS natif et chat OpenAI, redémarrage et révocation | Client curl, pas de client tiers |
| `tests/web-chat.py` | Firefox FR/EN, erreur de clé, deux messages, texte HTML littéral et remise à zéro | Serveur HTTP de test sur boucle locale |
| `--sdk` | Menu FR, pilotes `cc` et `c++`, deux résultats 42, aide EN | SDK et pilotes reconstruits sur DATA puis montés dans la VM |
| `--access` avec `QA_SUDO_TARGET` | Contrôle des permissions, élévation SSH dans le menu, absence de cache, retour à admin | SquashFS recomposé avec sudo cible |
| `tests/native-backend.py --intel --plugin …` | Intel HD 630 : deux couches sur deux et KV sur Vulkan0 | Noyau hôte, bibliothèques cibles et module injecté, GGUF synthétique |
| `tests/native-sdk.sh` | C/libm, C++17, threads, exception, OpenSSL et zlib | Noyau hôte, outils et bibliothèques cibles |
| `tests/model-rate.py` | Reprise à 32 768 octets puis débit limité et transfert complet sur HTTPS local ; modèle vision et projecteur téléchargés avec empreintes | Serveur HTTPS et curl de l’hôte, pas de catalogue distant |
| `tests/model-mmproj.py` | Champs du catalogue, avertissement de taille, import, projecteur associé puis retiré, suppression du couple | GGUF synthétique, aucun service |
| `tests/model-review-fixes.py` | R1–R7 inversées : pas de NameError, projecteur actif protégé, moitié corrompue refusée, modèle-as-projecteur refusé, lien ignoré, 0600 refusé, taille combinée avertie | GGUF synthétique, aucun service |
| `tests/chat-template-recovery.py` | Cinq cas : suppression d’un template puis `chat-template auto` répare le profil sans perdre les autres réglages | GGUF synthétique, redémarrage simulé |

Avec l’ancien noyau sans NF_TABLES, les appels nft sont neutralisés.
Pour les tester, fournir à `--network` le répertoire cible `QA_NET_TARGET`,
le noyau `QA_NET_KERNEL` et le binaire `QA_WPA`. Ce parcours recompose
un SquashFS avec les logiciels cibles, charge S35nftables et redirige la
sonde HTTP du portail vers un serveur local à la VM. Il utilise le réseau
utilisateur QEMU dans un espace réseau limité à la boucle locale. Le mode
`restrict=on` de QEMU omet la passerelle DHCP ; l’isolation est donc
effectuée en dehors de QEMU, après la préparation du disque.

## A — Sources et squelette

- [ ] Buildroot 2026.11 téléchargé, sha256 vérifié (55ca95e9…).
- [ ] BR2_EXTERNAL : defconfig CPU valide (Kconfig résolu, 289 symboles).
- [ ] Paquets `llamacpp`, `aios-*` ; initscripts ; initramfs.
- [ ] `verify-config.sh` (garde CPU/Full).
- [ ] `sources.lock` renseigné.

## B — Boot CPU (BIOS puis UEFI sous QEMU)

- [x] Noyau 6.18.66 compilé (bzImage).
- [x] rootfs.squashfs + initramfs produits.
- [x] `make disk` → image GPT (6 partitions) + GRUB BIOS + UEFI de l'hôte.
- [x] Boot BIOS QEMU : console série, réseau (DHCP), SSH.
- [x] Boot UEFI QEMU (OVMF) : idem.

**12 décembre 2026** — Copies distinctes de `images/aios.img` sous TCG
(qemu64, 2 vCPU, 4096 Mio). Dans les deux modes : slot A, SquashFS en
lecture seule, CFG et DATA en écriture, DHCP, connexion SSH par clé éphémère
avec `id` exécuté comme `aios` (UID 102), puis extinction de la VM.
La clé publique a été ajoutée par console uniquement dans les copies de test.
Journaux : `logs/boot-cpu-bios.log` et `logs/boot-cpu-uefi.log`.
L'affichage physique et la persistance après redémarrage restent à tester sur une matrice matérielle complète. Démarrage/fonctionnement signalé sur une Surface Tab (rapport utilisateur, non instrumenté).

**Contrôle intermédiaire (2026-12-11)** : `scripts/make-disk.sh` a produit une
image GPT à six partitions avec le GRUB 2.12 de l’hôte. Avec le noyau hôte
6.14.0-37-generic et un SquashFS de test, QEMU 8.2.2/TCG a démarré en BIOS puis
en UEFI avec un fichier de variables OVMF neuf. Dans les deux cas, l’initramfs
AIOS a résolu le PARTUUID du slot A, monté le slot ext4 et le SquashFS en
lecture seule, puis exécuté le PID 1 de test après `switch_root`. Journaux :
`work/boot-smoke.nW1aRQ/bios.log` et `work/boot-smoke.nW1aRQ/uefi.log`.
Les cases ci-dessus concernent l’image Buildroot complète.

**Console IAOs / Nodia Studio** : `python3 tests/console-qemu.py bios` et
`python3 tests/console-qemu.py uefi` réussis sur copies jetables de l'image
(hôte : Python avec pexpect). Vérification du démarrage texte, de l'invite
rouge `\(=)/`, de l'aide FR puis EN, de l'ouverture du menu, du refus de
démarrer sans modèle. Le test a été renforcé pour exiger le rejet d'un
fichier GGUF tronqué. Journaux : `logs/console-{bios,uefi}.log`.

## C — Inférence CPU

- [x] llama-server/llama-cli/llama-bench compilés, `GGML_NATIVE=OFF`.
- [x] Dispatch CPU : variantes présentes dans `/usr/bin`, dont x64.

`llama-server --version` et `llama-cli --list-devices` exécutés sous QEMU
sans AVX ni SSE4.2. Aucun modèle embarqué ; le service reste en attente.
Ces commandes seules ne valident pas la génération. Le test supplémentaire
`python3 tests/inference-qemu.py` télécharge stories260K depuis le système
invité jetable et a obtenu 8 tokens pour « Once » en BIOS puis en UEFI,
avec récupération des réglages et de la clé SSH (`logs/inference-qemu.log`).

- [x] Test sans AVX (CPU QEMU sans AVX) : chargement + génération.
- [ ] Test CPU AVX/AVX2 : variantes optimisées.
- [ ] Audit `audit-isa.sh`.

## D — Vulkan

Le module de développement est compilé séparément. Essai isolé sans GPU :

```sh
python3 tests/native-backend.py --plugin output-cpu/build/llamacpp-v1.1.1/bin/libggml-vulkan.so
```

Ajouter `--intel` depuis une session ayant accès au nœud de rendu pour
exiger une énumération Intel, des couches réellement déportées et deux
mesures. L’essai emploie le noyau hôte et le `target` Buildroot ; il ne
remplace pas un démarrage de l’image IAOs sur le PC.

- [ ] host-shaderc (glslc) fourni par l'arbre externe.
- [ ] Mesa ANV/RADV + Vulkan Loader compilés (coût LLVM mesuré).
- [ ] `vulkaninfo` énumère i915/amdgpu, PAS les périphériques logiciels.
- [ ] Backend Vulkan llama.cpp : test matériel Intel/AMD.
- [ ] Échec GPU → repli CPU.

## E — Installation et persistance

- [ ] Installateur CLI FR/EN : détection, choix disque, confirmation,
      partitionnement GPT, copie slots.
- [ ] UUIDs machine-uniques générés à l'installation.
- [ ] Reboot : clés SSH + réglages conservés.

## F — Mise à jour et rollback

- [ ] Slot inactif, démarrage d'essai, validation, retour arrière.
- [ ] Interruption d'écriture gérée.
- [ ] Signature des mises à jour.

## G — Allègement / mesures

- [ ] Tailles noyau/initramfs/rootfs.
- [ ] RAM au repos (méthode documentée), temps de démarrage.
- [ ] Performances CPU/Vulkan, comportement en manque de mémoire.

## Test de développement M1–M8 (hors certification)

`python3 tests/memory-qemu.py`, depuis la racine, utilise les artefacts
existants de `output-cpu/images/aios`, Python avec pexpect et NumPy, et le
module `gguf` des sources extraites de llama.cpp. Le port local 2287 doit
être libre. Le harnais utilise un initramfs temporaire pour superposer les
scripts en cours de développement ; il n’écrit ni dans les images de
référence ni dans les VM de travail. Il n’évalue pas GRUB ni le parcours
d’installation. Aucun modèle téléchargé : poids synthétiques temporaires.

Sur le jalon `786f8b6`, le test a provoqué dans QEMU une interruption
avant `mkswap`, puis vérifié l’ancien fichier et son activation. Le
dialogue a enregistré les nouveaux réglages (2 Gio, 35, zram), appliqués
au redémarrage. L’API a produit huit tokens depuis un disque secondaire
monté en lecture seule. Une limite à 1 Mio, swap du groupe coupé pour
l’essai, a forcé un arrêt OOM de `llama-server` : la même connexion SSH a
répondu après cet arrêt. Le dernier démarrage Live n’a activé aucun swap.
Traces locales : `logs/memory-result.log` et `logs/memory-qemu.log`.

## Résultats mesurés

Remplir au fur et à mesure (aucun résultat inventé).

| Mesure | Valeur | Méthode |
|---|---|---|
| bzImage | — | — |
| initramfs | — | — |
| rootfs.squashfs | — | — |
| RAM repos | — | — |
| Tps démarrage | — | — |
