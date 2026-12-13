# IAOs V1.1 — Plan de finalisation et de déploiement

Statut : **phase 3.4 — moteur et paramètres**. [Tableau de suivi](TODO.md) ·
[Audit initial](docs/audit.md). Livraison sur Git selon les résultats des
tests de la version livrée, sans certification formelle. Section 3.8 reportée.

## 0. Définition de « terminé »

La V1.1 est livrable seulement si, **sur une même version figée** :

1. Live USB, mini-installateur réseau et disque QEMU sont générés sans
   erreur, vérifiés et signés ;
2. tous les tests applicables de la section 4 réussissent ; rapports avec empreintes
   des supports, versions et codes de sortie ;
3. le backend Vulkan de cette même version est testé sur l’Intel de ce PC,
   et le repli CPU est testé. Un test sous chroot ne valide pas le noyau IAOs ;
4. `controle-iaos` (GPT-6.1) ne signale plus de P0 ;
5. documentation FR/EN, `make legal-info` et droits de redistribution sont vérifiés ;
6. deux builds propres sont comparés, et toute différence est expliquée.

Un test requis échoué ou non exécuté bloque la livraison. Après correction,
rejouer les tests sur les images retenues. Documenter séparément le matériel
indisponible (AMD) et tes essais physiques après livraison, dont le Wi-Fi.

## 1. État historique au début de l’audit du 12 décembre 2026

Ce tableau et les défauts ci-dessous décrivent le dépôt avant les travaux.
Pour l’état actuel, voir [TODO.md](TODO.md) et les preuves dans [MEMOIRE.md](MEMOIRE.md).

| Élément | État |
|---|---|
| Boot BIOS/UEFI, SSH, persistance, inférence CPU sans AVX | Validé QEMU, anciennes images |
| Installation Live et réseau | Validée QEMU, anciennes images |
| API LAN avec clé (401/200, `/completion`) | Validée QEMU, ancienne image |
| Mesa ANV/RADV, loader, vulkaninfo | Compilés |
| Backend Vulkan llama.cpp | Non compilé |
| Swap 16 Gio, menu swap, DHCP, Vulkan auto, mmap | Codés, non testés |
| Mises à jour A/B | Codées, non testées |
| Paramètres d’inférence | Seulement contexte (512 par défaut), threads, mémoire, port, autostart, backend |
| Images | Supprimées |

### Défauts connus

- B1 Le swap actif bloque l’installation depuis un IAOs installé.
- B2 Les réglages ne sont pas écrits sur le disque installé (réseau, SSH, nom).
- B3 Aucun clavier AZERTY.
- B4 Même nom d’hôte sur toutes les machines.
- B5 Aucun superviseur du moteur.
- B6 Menu réseau en lecture seule ; Wi-Fi sans renouvellement DHCP.
- B7 Aucun pare-feu.
- B8 Firmwares Wi-Fi probablement incomplets (Intel AX2xx, MediaTek, rtw89).
- B9 Images fabriquées par loop + sudo et GRUB de l’hôte.
- B10 Microcode précoce non vérifié.
- B11 Vieux BIOS : drapeau boot du MBR protecteur absent.
- B12 Pas d’historique Git.
- B13 `output-cpu/` contient la configuration Vulkan.
- B14 `sources.lock`, tests console, docs non à jour.
- B15 Ni `legal-info` ni licences firmwares.
- B16 Un SDK natif existe sous `/opt/aios-sdk` (dont `stdio.h`, `crt1.o`,
  `libc.so`) ; compilation et exécution natives à démontrer. CMake,
  pkg-config comme commande, pip et les autres outils cibles restent à
  vérifier ou intégrer. Aucun installateur de sources.
- B17 Contexte plafonné à 32768 sans tenir compte du modèle ; aucun réglage
  du cache KV, du batch, de flash attention, du parallélisme ni de la
  génération ; aucune estimation mémoire ; aucun profil par modèle.

## 2. Décisions

| ID | Sujet | Décision ou recommandation |
|---|---|---|
| D1 | Variantes | Image unique CPU + Vulkan, Vulkan facultatif à l’exécution |
| D2 | Disque minimal | 24 Gio ou plus selon les artefacts ; réservation de 16 Gio par défaut, sans réduction automatique. Taille modifiable explicitement dans le menu. |
| D3 | zram | Désactivé par défaut, option du menu |
| D4 | Validation de mise à jour système | Reportée avec le point 3.8 |
| D5 | Console locale root sans mot de passe | Conservée, documentée |
| D6 | Clavier | AZERTY par défaut, choix au premier écran |
| D7 | Signature | Clé privée hors image chez toi, clé publique intégrée |
| D8 | Catalogue de modèles | Tiny + LFM, autres petits modèles en option |
| D9 | Machine dédiée | IAOs seul, sans dual boot ni OS hôte. Installation sur tout le disque choisi après confirmation explicite. Aucun autre disque effacé. |
| D10 | Secure Boot | **Décidé : non**, à désactiver |
| D11 | Format | `.img`, `.img.xz`, SHA256, signature |
| D12 | Déploiement en série | V1.1 |
| D13 | `iaos.local` (mDNS) | V1 si coût faible |
| D14 | PXE sans clé | Après la V1.1 |
| D15 | Outils de développement | Dans l’image (taille mesurée à l’audit) |
| D16 | Systèmes de compilation | Make, CMake, Meson, configure, Python, Node.js |
| D17 | Recettes vérifiées | Oui : whisper.cpp, piper, llama.cpp récent… |
| D18 | Moteur unique | llama.cpp et son serveur natif, API compatible OpenAI et interface web |
| D19 | API chiffrée (HTTPS) | Option V1, certificat généré sur la machine |
| D20 | Répartir un modèle sur plusieurs PC (RPC llama.cpp) | Après la V1.1 |
| D21 | Test mémoire memtest86+ au démarrage | V1 si disponible dans Buildroot |
| D22 | Wi-Fi | **Décidé : complet**, personnel, entreprise, portail captif |
| D23 | Administration | Console locale root ; SSH uniquement par clé pour `admin`, mot de passe personnel pour `sudo`. Aucune connexion distante de `root` ou du moteur `aios`. |

## 3. Tâches par domaine

### 3.0 Cadre

- [x] P0.1 Dépôt Git initialisé ; état de départ `903ac09` ; caches et images exclus.
- [x] P0.2 Aucun build en cours lors du jalon. Maintenir le gel pendant chaque build.
- [x] P0.3 Revue du plan par `controle-iaos` ; objections intégrées, revue de livraison restante.
- [x] P0.4 Jalon inscrit dans `MEMOIRE.md` ; règles de `AGENTS.md` conservées.

### 3.1 Audit (sans compilation ni téléchargement)

- [x] A1 Chaque commande et menu : réel, partiel ou factice.
- [x] A2 Noyau actuellement construit : SATA/PATA/NVMe/eMMC/USB/UAS, réseau, Wi-Fi, i915,
  amdgpu SI/CIK, thermique, cgroups, swap, zram, watchdog, chemin firmware.
- [x] A3 Firmwares : Intel AX200/AX201/AX210/AX211, Realtek rtw88/rtw89/USB,
  MediaTek MT7921/MT7922/MT76, Atheros, Broadcom ; GPU Intel et AMD.
- [x] A4 Vérification de l’initramfs actuel : microcode précoce absent.
- [x] A5 Mesa `hasvk` (Haswell/Ivy Bridge) présent dans les sources, absent de l’artefact.
- [x] A6 Options du code de llama-server v1.1.1 : cache KV, flash attention,
  ajustement automatique à la mémoire, multi-modèle, interface web, HTTPS,
  déchargement après inactivité.
- [x] A7 Paquets Buildroot disponibles : cmake, ninja, meson, pkgconf, pip,
  nftables, wireless-regdb, kbd, efibootmgr, smartmontools, memtest86+,
  navigateur texte, avahi.
- [x] A8 Dépendances de l’hôte inventoriées (voir l’audit).
- [x] A9 `make source` avec réseau isolé : 0 octet manquant pour la
  configuration actuelle. Refaire après ajout des paquets V1.
- [x] A10 Étude de génération sans loop ni sudo ; prototype et tests restent en I1.
- Livrable : `docs/audit.md`. **Point de contrôle avec toi.**

### 3.2 Démarrage et matériel

- [ ] H1 GRUB : démarrage normal et mode sans échec (`nomodeset`, IA désactivée). Récupération A/B reportée.
- [ ] H2 Drapeau boot du MBR protecteur ; UEFI 32 bits si retenu.
- [ ] H3 Microcode précoce Intel et AMD.
- [ ] H4 Réglages GPU par identifiant PCI ; NVIDIA → CPU.
- [ ] H5 Firmware manquant : périphérique, fichier, ajout depuis USB.
- [ ] H6 Clavier et police accentuée, persistants.
- [ ] H7 Bouton power = arrêt propre ; capot sans veille ; batterie.
- [ ] H8 Horloge : RTC, chrony, alerte TLS si date fausse, `os time`.
- [ ] H9 SSD : `noatime`, TRIM périodique.
- [ ] H10 Après installation et configuration, fonctionnement facultatif sans écran ni clavier, avec accès SSH vérifié. Console locale toujours disponible. Redémarrage après panique ; watchdog matériel.
- [ ] H11 État des disques (SMART) et alerte sur disque défaillant.
- [ ] H12 Températures, limitation thermique visible, threads réductibles.
- [ ] H13 Test mémoire au menu de démarrage selon D21.

### 3.3 Mémoire et swap

- [ ] M1 Swap DATA 16 Gio toujours actif sur système installé, jamais en Live.
- [ ] M2 Taille et swappiness modifiables (menu et `ram swap`).
- [ ] M3 Espace minimal de l’installateur selon D2.
- [ ] M4 Correction B1.
- [ ] M5 cgroup moteur : `memory.high`, `memory.max`, swap autorisé,
  réserve système et SSH, arrêt groupé.
- [ ] M6 `mmap` par défaut ; poids relus depuis le disque.
- [ ] M7 zram selon D3.
- [ ] M8 Second disque pour les modèles.

### 3.4 Moteur IA et paramètres d’inférence

Moteur :

- [ ] E1 Backend Vulkan ; assemblage bloqué s’il manque.
- [ ] E2 Mode auto : GPU matériel uniquement, test borné avec le modèle,
  comparaison CPU/Vulkan, cache du profil, `ai retest`.
- [ ] E3 Superviseur : relances bornées, repli CPU, arrêt explicite si le
  modèle échoue sur CPU, raison consultable.

Paramètres :

- [ ] E4 Lecture du GGUF : architecture, couches, têtes KV, dimensions,
  contexte d’entraînement, quantification, taille, modèle de conversation.
- [ ] E5 Estimation prudente : poids + cache KV de tous les slots + tampons
  de calcul, avec marge réservée au système et au GPU. Le swap ne compte
  pas comme RAM ou VRAM garantie ; rejeter les combinaisons incompatibles.
- [ ] E6 Contexte : valeur par défaut prudente ; distinguer contexte total,
  budget par requête et limite de génération. Plafonner à la limite du
  modèle et du serveur ; extension RoPE/YaRN seulement si la version
  figée le permet effectivement. Afficher la valeur chargée et la valeur demandée.
- [ ] E7 Cache KV : types K et V (f16, q8_0, q4_0), flash attention,
  cache sur GPU ou RAM, réutilisation entre requêtes, décalage du contexte
  quand il est plein, sauvegarde et restauration des conversations.
- [ ] E8 Performances : threads génération et traitement, batch et
  micro-batch, couches GPU partielles, mmap ou mlock.
- [ ] E9 Requêtes simultanées et file d’attente.
- [ ] E10 Génération par défaut : longueur maximale, température, top-p,
  top-k, min-p, pénalité de répétition, graine ; modèle de conversation,
  prompt système, appels d’outils.
- [ ] E11 Réglage automatique par benchmark : threads, batch, type KV,
  CPU/GPU, enregistré dans le profil.
- [ ] E12 Emplacement des réglages :
  - menu `os` → IA → Paramètres (simple) et Avancés ;
  - commandes `ai set context|kv|flash|batch|parallel|threads|gpu-layers|temp|max-tokens…` ;
  - `ai profile` : profil global et profil par modèle ;
  - `ai estimate` : mémoire prévue ; `ai reset` : valeurs par défaut ;
  - application par redémarrage contrôlé du serveur, avec retour arrière
    si le nouveau réglage échoue ; journaliser les paramètres effectifs et
    confirmer par une génération réelle.

Modèles et API :

- [ ] E13 Modèles : catalogue, reprise, lien vers les conditions de l’éditeur sans gestion de licence par IAOs, débit limité, import USB,
  multimodal (fichier mmproj), embeddings, modèle trop gros signalé.
- [ ] E14 API compatible OpenAI et interface web de llama-server (D18),
  plusieurs clés, HTTPS (D19), exemples curl, Python, Open WebUI.
- [ ] E15 Statistiques : tokens/s, mémoire KV, requêtes.
- [ ] E16 Déchargement après inactivité si pris en charge.

### 3.5 Réseau et accès

- [ ] N1 Ethernet : DHCP robuste (câble branché après démarrage), IP fixe, DNS.
- [ ] N2 Wi-Fi complet : ouvert, WPA/WPA2/WPA3 personnel, entreprise
  (PEAP, TTLS, TLS, eduroam), caché, plusieurs réseaux avec priorité,
  reconnexion, DHCP, pays, adaptateurs USB.
- [ ] N3 Portail captif : détection et navigateur texte.
- [ ] N4 Menu réseau complet.
- [ ] N5 Nom d’hôte unique choisi à l’installation.
- [ ] N6 SSH : import depuis USB, collage ou compte GitHub ; empreinte.
- [ ] N6a Compte admin séparé, mot de passe sudo persistant, clés SSH
  et activation/désactivation du service depuis le menu. Tester après reboot.
- [ ] N7 Pare-feu : SSH, API seulement après `api lan`.
- [ ] N8 `iaos.local` selon D13.
- [ ] N9 Fuseau horaire.
- [ ] N10 Menu utilisable par SSH.

Essais intermédiaires, voir [TODO](TODO.md) : câble tardif et fuseau en
VM de développement, filtrage TCP sur hôte isolé. Les cases de validation
de l’image restent ouvertes.

### 3.6 Installation et déploiement

- [ ] I1 Images sans loop ni sudo.
- [ ] I2 Installation interactive avec écran et clavier pour les deux supports USB : langue → clavier → matériel → réseau → disque →
  confirmation → installation → configuration écrite sur la cible.
- [ ] I3 Protection : support et disques utilisés exclus, OS existant
  signalé, partitions montées, swap et dépendances bloc actifs exclus.
  Refuser les identités ambiguës ; revérifier juste avant écriture ;
  confirmation explicite. Diagnostic Live sans rejeu de journal ni swap interne.
- [ ] I4 Fin : retrait de la clé ; entrée « démarrer le disque installé ».
- [ ] I5 Réseau : version client/serveur, coupure, serveur Linux et Windows.
- [ ] I6 Entrée UEFI NVRAM facultative.
- [ ] I7 Journal d’installation conservé.
- [ ] I8 Premier démarrage : modèle proposé, téléchargé après confirmation.

### 3.7 Développement et installateur automatique par les sources

Objectif : depuis le menu `os` → Applications, **sans aucune ligne de
commande**, l’utilisateur choisit une source ; IAOs la télécharge, détecte
la méthode, compile, installe, crée le lancement, propose d’activer le service, puis
affiche le résultat. Corrige B16.

- [ ] C1 Kit de développement fonctionnel : en-têtes et objets glibc,
  libstdc++, libgcc, en-têtes des bibliothèques présentes, clang configuré.
- [ ] C2 cmake, ninja, meson, pkg-config, autotools si disponibles, pip, venv, npm.
- [ ] C3 Menu Applications : source Git, archive HTTPS, clé USB, dossier ;
  taille annoncée.
- [ ] C4 Détection : CMake, Meson, configure, Makefile, Python, Node.
- [ ] C5 Dépendances manquantes nommées.
- [ ] C6 Compilation isolée : utilisateur non privilégié, limites, tâches
  adaptées à la RAM, progression, annulation, journal. Sources et
  dépendances vérifiées selon leur provenance. Construire sans réseau après
  récupération et sans accès à CFG, aux clés ni aux modèles. Aucun
  script source exécuté avec des droits d’administration.
- [ ] C7 Installation `/data/apps/NOM/VERSION`, bascule atomique, PATH.
- [ ] C8 Lancer, activer explicitement un service supervisé, mettre à jour,
  revenir, désinstaller. Un échec laisse la version installée intacte.
- [ ] C9 Recettes vérifiées (D17).
- [ ] C10 Persistance des applications au redémarrage ; migration après mise à jour système reportée avec 3.8.
- [ ] C11 Avertissement sur l’exécution de code inconnu.

### 3.8 Mises à jour et récupération — reporté après la V1.1

U1 à U8 sont conservés pour une version ultérieure. Ils ne conditionnent
pas la livraison. Le partitionnement existant peut conserver ses deux
slots ; le retour automatique du système n’est pas annoncé comme validé.
Les mises à jour d’applications de C8 restent dans la V1.1.

- [ ] U1 Clé publique de confiance intégrée ou provisionnée explicitement ;
  signature du manifeste et vérification des empreintes de chaque artefact.
- [ ] U2 Slot inactif, essai unique consommé avant démarrage, retour
  automatique si l’essai échoue. Confirmation après contrôle du slot et
  des montages persistants ; un modèle éventuel n’est pas obligatoire au boot.
- [ ] U3 Synchroniser et relire les données du slot avant de programmer
  l’essai. Tester des coupures pendant la copie et près de l’activation.
- [ ] U4 Configuration versionnée ; migrations réversibles ou lisibles
  par le slot stable. Aucune perte du slot stable en cas d’échec.
- [ ] U5 Mise à jour depuis USB ou HTTPS.
- [ ] U6 Réinitialisation, sauvegarde et restauration de la configuration.
- [ ] U7 `os report` : rapport de support sans secret.
- [ ] U8 Procédure de maintenance des composants (sécurité, versions).

### 3.9 Interface et documentation

- [ ] X1 Menu `os` complet : IA et paramètres, modèles, applications,
  réseau, Wi-Fi, SSH, API, mémoire et swap, matériel, disques, services,
  langue, clavier, fuseau, installation, diagnostic.
- [ ] X2 Aide hors ligne FR/EN identique aux commandes.
- [ ] X3 Guide : graver la clé (Rufus mode DD, Etcher, Disques, dd), BIOS
  (Secure Boot, AHCI, ordre de démarrage, rallumage après coupure),
  installation, modèles, paramètres, API, applications, dépannage, limites.
- [ ] X4 `os version` et notes de version.

### 3.10 Sécurité et confidentialité

- [ ] Z1 Aucune télémétrie ; aucune donnée envoyée sans action.
- [ ] Z2 Aucun secret dans l’image ; clés générées sur la machine.
- [ ] Z3 Clés API protégées, rotation `api key new`.
- [ ] Z4 Accès console physique documenté.

### 3.11 Sources et compilation

- [ ] S1 Gel du code et revue `controle-iaos`.
- [ ] S2 Sources manquantes et taille annoncées. **GO téléchargement.**
- [ ] S3 `sources.lock` à jour.
- [ ] S4 Itérations incrémentales, puis compilation propre des images à tester
  (dernière compilation complète mesurée : 7 h 27).
- [ ] S5 Code de sortie réel ; aucune image publiée en cas d’échec.
- [ ] S6 Contrôle automatique du contenu.

## 4. Validation QEMU sur la même version

| ID | Test |
|---|---|
| T1–T2 | Démarrage Live BIOS et UEFI |
| T3–T5 | Refus 1 cœur, < 4 Gio, disque trop petit ; acceptation 4 Gio |
| T6–T8 | Installation Live : virtio, SATA, NVMe, USB ; BIOS/UEFI. Vérifier l’absence d’écriture sur support cloné ambigu, disque utilisé, swap actif sur cible, identité changée ou annulation. |
| T9–T10 | Installation réseau : serveur absent, mauvaise version, coupure |
| T11–T12 | Démarrage automatique d’IAOs seul en BIOS et UEFI, clé retirée, disque cible seul, sans sélection d’OS ; configuration initiale appliquée |
| T13–T15 | Swap 16 Gio, modification, saturation sans perte SSH ni boucle |
| T16 | CPU sans SSE4.2, SSE4.2, AVX, AVX2 : capacités vérifiées et génération |
| T17 | Modèles : téléchargement, vérification, import corrompu refusé |
| T18 | API locale, LAN 401/200, `/v1/chat/completions`, interface web |
| T19–T22 | SSH, IP fixe, DHCP, pare-feu, Wi-Fi simulé |
| T23–T24 | Sans GPU → CPU ; plantage → relances bornées |
| T25 | Reporté avec 3.8 : mise à jour signée, essai, retour et coupures |
| T26 | Coupures pendant téléchargement et configuration |
| T27–T28 | Mode sans échec, menu et aide |
| T29–T30 | Reportés avec 3.8 : rapport de support et réinitialisation |
| T31–T34 | Compiler, lier et exécuter en natif ; installation par menu Git, archive et USB ; échec laissant l’ancienne version active ; accès aux secrets et élévation refusés ; activation du service et persistance |
| T35 | Contexte : estimation, maximum du modèle, refus d’un contexte trop grand |
| T36 | Cache KV f16, q8_0, q4_0 : génération et mémoire pour chaque combinaison prise en charge, et refus explicite des autres |
| T37 | Requêtes simultanées et file d’attente |
| T38 | Réglage refusé par le serveur → ancien réglage rétabli |
| T39 | HTTPS natif, plusieurs clés, révocation et rotation après redémarrage |
| T40 | Réglage automatique enregistré et réutilisé |

## 5. Matériel disponible ici

- [ ] V1 Vulkan réel sur l’Intel HD 630 via chroot du système IAOs :
  énumération, inférence, KV sur GPU, comparaison CPU.
- [ ] V2 AMD : restant à vérifier faute de matériel.

## 6. Livraison

- [ ] L1 Images, SHA256, signatures.
- [ ] L2 `legal-info`, licences firmwares, sources GPL.
- [ ] L3 `docs/validation.md` : implémenté, compilé, QEMU, physique, restant.
- [ ] L4 Revue finale `controle-iaos`.

## 7. Ton test physique

- [ ] PC, CPU, RAM, disque, GPU, Wi-Fi, BIOS ou UEFI notés.
- [ ] Graver, démarrer, installer, redémarrer sans clé.
- [ ] Réseau, Wi-Fi, SSH, modèle, paramètres, API depuis un autre PC, Vulkan.
- [ ] Retour sur les résultats et éventuels incidents, puis corrections.

## 8. Reproductibilité

- [ ] Deux compilations propres comparées, écarts expliqués.

## Hors V1.1

PXE, ISO, NVIDIA accéléré, Ollama et sa passerelle,
disques 4Kn, RPC multi-PC. Abandonnés : Secure Boot, double démarrage.

## Ordre d’exécution et points de contrôle

1. Cadre → Audit → **point de contrôle**.
2. Code : mémoire, moteur et paramètres, réseau, matériel, installation,
   développement, interface et sécurité. Tests sur l’hôte quand possible.
3. Gel → sources manquantes → **GO téléchargement**.
4. Compilation → contrôle du contenu → images.
5. QEMU de mise au point → **point de contrôle avant compilation finale**.
6. Comparer les deux compilations propres → tests QEMU applicables et test
   Intel sur la version finale identifiée → revue des résultats → livraison
   sur Git → **ton test**.

## Règles

- Une phase à la fois, critère de sortie et preuve.
- Chaque ajout utilisateur inclut son parcours dans le menu `os`, l’aide
  locale FR/EN et le contrôle du parcours interactif.
- Aucune modification pendant une compilation.
- Aucun ancien résultat attribué à une nouvelle image.
- Taille annoncée avant tout téléchargement sur la 4G.
- Compilations en arrière-plan avec notification réelle.
