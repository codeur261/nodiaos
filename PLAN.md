# IAOs V1 — Plan complet de finalisation et de déploiement

Statut : **en attente du GO utilisateur**. Aucune compilation en cours.
Images supprimées. Le code modifié depuis le dernier test n’est pas validé.

## 0. Définition de « terminé »

La V1 est livrable seulement si, **sur une même version figée** :

1. Live USB, mini-installateur réseau et disque QEMU sont générés sans
   erreur, vérifiés et signés ;
2. toute la matrice QEMU (section 4) est réussie, avec journaux ;
3. Vulkan est testé sur le GPU Intel de ce PC et le repli CPU est testé ;
4. `controle-iaos` (GPT-6.1) ne signale plus de P0 ;
5. documentation FR/EN et `make legal-info` sont produits.

La validation matérielle finale vient ensuite de ton test réel.

## 1. Point de départ réel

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
- B16 Compilation native impossible : ni en-têtes C, ni `crt1.o`, ni
  `libc.so`, ni cmake, pkg-config, pip. Aucun installateur de sources.
- B17 Contexte plafonné à 32768 sans tenir compte du modèle ; aucun réglage
  du cache KV, du batch, de flash attention, du parallélisme ni de la
  génération ; aucune estimation mémoire ; aucun profil par modèle.

## 2. Décisions

| ID | Sujet | Décision ou recommandation |
|---|---|---|
| D1 | Variantes | Image unique CPU + Vulkan, Vulkan facultatif à l’exécution |
| D2 | Disque minimal | 24 Gio ; sous 32 Gio, swap réduit proposé avec avertissement |
| D3 | zram | Désactivé par défaut, option du menu |
| D4 | Validation de mise à jour | Automatique après contrôle de santé, retour sinon |
| D5 | Console locale root sans mot de passe | Conservée, documentée |
| D6 | Clavier | AZERTY par défaut, choix au premier écran |
| D7 | Signature | Clé privée hors image chez toi, clé publique intégrée |
| D8 | Catalogue de modèles | Tiny + LFM, autres petits modèles en option |
| D9 | Double démarrage | **Décidé : non** |
| D10 | Secure Boot | **Décidé : non**, à désactiver |
| D11 | Format | `.img`, `.img.xz`, SHA256, signature |
| D12 | Déploiement en série | V1.1 |
| D13 | `iaos.local` (mDNS) | V1 si coût faible |
| D14 | PXE sans clé | V1.1 |
| D15 | Outils de développement | Dans l’image (taille mesurée à l’audit) |
| D16 | Systèmes de compilation | Make, CMake, Meson, configure, Python, Node.js |
| D17 | Recettes vérifiées | Oui : whisper.cpp, piper, llama.cpp récent… |
| D18 | Applications prévues pour Ollama | Passerelle API Ollama vers llama-server |
| D19 | API chiffrée (HTTPS) | Option V1, certificat généré sur la machine |
| D20 | Répartir un modèle sur plusieurs PC (RPC llama.cpp) | V1.1 |
| D21 | Test mémoire memtest86+ au démarrage | V1 si disponible dans Buildroot |
| D22 | Wi-Fi | **Décidé : complet**, personnel, entreprise, portail captif |

## 3. Tâches par domaine

### 3.0 Cadre

- [ ] P0.1 `git init`, `.gitignore` (dl, output-*, images, work, logs), commit initial.
- [ ] P0.2 Aucune modification pendant une compilation.
- [ ] P0.3 Revue du plan par `controle-iaos`.
- [ ] P0.4 `MEMOIRE.md` et `AGENTS.md` tenus à jour.

### 3.1 Audit (sans compilation ni téléchargement)

- [ ] A1 Chaque commande et menu : réel, partiel ou factice.
- [ ] A2 Noyau final : SATA/PATA/NVMe/eMMC/USB/UAS, réseau, Wi-Fi, i915,
  amdgpu SI/CIK, thermique, cgroups, swap, zram, watchdog, chemin firmware.
- [ ] A3 Firmwares : Intel AX200/AX201/AX210/AX211, Realtek rtw88/rtw89/USB,
  MediaTek MT7921/MT7922/MT76, Atheros, Broadcom ; GPU Intel et AMD.
- [ ] A4 Microcode précoce.
- [ ] A5 Mesa `hasvk` (Haswell/Ivy Bridge).
- [ ] A6 Options réelles de llama-server v1.1.1 : cache KV, flash attention,
  ajustement automatique à la mémoire, multi-modèle, interface web, HTTPS,
  déchargement après inactivité.
- [ ] A7 Paquets Buildroot disponibles : cmake, ninja, meson, pkgconf, pip,
  nftables, wireless-regdb, kbd, efibootmgr, smartmontools, memtest86+,
  navigateur texte, avahi.
- [ ] A8 Dépendances de l’hôte documentées (glslc, sgdisk, mtools, pexpect).
- [ ] A9 `make source` hors ligne : sources manquantes et taille exacte.
- [ ] A10 Génération d’images sans loop ni sudo (genimage).
- Livrable : `docs/audit.md`. **Point de contrôle avec toi.**

### 3.2 Démarrage et matériel

- [ ] H1 GRUB : slots A/B, mode sans échec (`nomodeset`, IA désactivée), récupération.
- [ ] H2 Drapeau boot du MBR protecteur ; UEFI 32 bits si retenu.
- [ ] H3 Microcode précoce Intel et AMD.
- [ ] H4 Réglages GPU par identifiant PCI ; NVIDIA → CPU.
- [ ] H5 Firmware manquant : périphérique, fichier, ajout depuis USB.
- [ ] H6 Clavier et police accentuée, persistants.
- [ ] H7 Bouton power = arrêt propre ; capot sans veille ; batterie.
- [ ] H8 Horloge : RTC, chrony, alerte TLS si date fausse, `os time`.
- [ ] H9 SSD : `noatime`, TRIM périodique.
- [ ] H10 Fonctionnement sans écran ni clavier ; redémarrage après panique ; watchdog matériel.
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
- [ ] E5 Estimation mémoire : poids + cache KV + tampons de calcul,
  affichée avant application ; refus ou avertissement si dépassement.
- [ ] E6 Contexte : par défaut le plus grand qui tient en mémoire, plafonné
  au contexte d’entraînement ; extension RoPE/YaRN seulement sur demande,
  avec avertissement ; contexte par requête simultanée.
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
    si le nouveau réglage échoue.

Modèles et API :

- [ ] E13 Modèles : catalogue, reprise, licence, débit limité, import USB,
  multimodal (fichier mmproj), embeddings, modèle trop gros signalé.
- [ ] E14 API OpenAI, interface web du serveur, passerelle Ollama (D18),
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
- [ ] N7 Pare-feu : SSH, API seulement après `api lan`.
- [ ] N8 `iaos.local` selon D13.
- [ ] N9 Fuseau horaire.
- [ ] N10 Menu utilisable par SSH.

### 3.6 Installation et déploiement

- [ ] I1 Images sans loop ni sudo.
- [ ] I2 Parcours : langue → clavier → matériel → réseau → disque →
  confirmation → installation → configuration écrite sur la cible.
- [ ] I3 Protection : support et disques utilisés exclus, OS existant
  signalé, identité revérifiée, confirmation saisie.
- [ ] I4 Fin : retrait de la clé ; entrée « démarrer le disque installé ».
- [ ] I5 Réseau : version client/serveur, coupure, serveur Linux et Windows.
- [ ] I6 Entrée UEFI NVRAM facultative.
- [ ] I7 Journal d’installation conservé.
- [ ] I8 Premier démarrage : modèle proposé, téléchargé après confirmation.

### 3.7 Développement et installateur automatique par les sources

Objectif : depuis le menu `os` → Applications, **sans aucune ligne de
commande**, l’utilisateur choisit une source ; IAOs la télécharge, détecte
la méthode, compile, installe, crée le lancement et le service, puis
affiche le résultat. Corrige B16.

- [ ] C1 Kit de développement fonctionnel : en-têtes et objets glibc,
  libstdc++, libgcc, en-têtes des bibliothèques présentes, clang configuré.
- [ ] C2 cmake, ninja, meson, pkg-config, autotools si disponibles, pip, venv, npm.
- [ ] C3 Menu Applications : source Git, archive HTTPS, clé USB, dossier ;
  taille annoncée.
- [ ] C4 Détection : CMake, Meson, configure, Makefile, Python, Node.
- [ ] C5 Dépendances manquantes nommées.
- [ ] C6 Compilation isolée : utilisateur non privilégié, limites, tâches
  adaptées à la RAM, progression, annulation, journal.
- [ ] C7 Installation `/data/apps/NOM/VERSION`, bascule atomique, PATH.
- [ ] C8 Lancer, service supervisé au démarrage, mettre à jour, revenir,
  désinstaller.
- [ ] C9 Recettes vérifiées (D17).
- [ ] C10 Persistance après mise à jour ; recompilation proposée si besoin.
- [ ] C11 Avertissement sur l’exécution de code inconnu.

### 3.8 Mises à jour et récupération

- [ ] U1 Clé publique intégrée, publication signée.
- [ ] U2 Slot inactif, essai unique, contrôle de santé, retour automatique.
- [ ] U3 Coupure pendant l’écriture sans perte du slot actif.
- [ ] U4 Configuration versionnée compatible avec le retour arrière.
- [ ] U5 Mise à jour depuis USB ou HTTPS.
- [ ] U6 Réinitialisation, sauvegarde et restauration de la configuration.
- [ ] U7 `os report` : rapport de support sans secret.
- [ ] U8 Procédure de maintenance des composants (sécurité, versions).

### 3.9 Interface et documentation

- [ ] X1 Menu `os` complet : IA et paramètres, modèles, applications,
  réseau, Wi-Fi, SSH, API, mémoire et swap, matériel, disques, services,
  mises à jour, langue, clavier, fuseau, installation, diagnostic.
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
- [ ] S4 Itérations incrémentales, puis compilation propre de certification
  (dernière compilation complète mesurée : 7 h 27).
- [ ] S5 Code de sortie réel ; aucune image publiée en cas d’échec.
- [ ] S6 Contrôle automatique du contenu.

## 4. Validation QEMU sur la même version

| ID | Test |
|---|---|
| T1–T2 | Démarrage Live BIOS et UEFI |
| T3–T5 | Refus 1 cœur, < 4 Gio, disque trop petit ; acceptation 4 Gio |
| T6–T8 | Installation Live : virtio, SATA, NVMe, USB ; BIOS et UEFI |
| T9–T10 | Installation réseau : serveur absent, mauvaise version, coupure |
| T11–T12 | Redémarrage sans clé ; configuration initiale appliquée |
| T13–T15 | Swap 16 Gio, modification, saturation sans perte SSH ni boucle |
| T16 | CPU sans SSE4.2, SSE4.2, AVX, AVX2 : capacités vérifiées et génération |
| T17 | Modèles : téléchargement, vérification, import corrompu refusé |
| T18 | API locale, LAN 401/200, `/v1/chat/completions`, interface web |
| T19–T22 | SSH, IP fixe, DHCP, pare-feu, Wi-Fi simulé |
| T23–T24 | Sans GPU → CPU ; plantage → relances bornées |
| T25 | Mise à jour signée, refus, essai, retour, coupure |
| T26 | Coupures pendant téléchargement et configuration |
| T27–T30 | Mode sans échec, menu et aide, rapport, réinitialisation |
| T31–T34 | Compilation native ; applications Git, archive, USB ; service ; persistance |
| T35 | Contexte : estimation, maximum du modèle, refus d’un contexte trop grand |
| T36 | Cache KV f16, q8_0, q4_0 avec flash attention : génération et mémoire |
| T37 | Requêtes simultanées et file d’attente |
| T38 | Réglage refusé par le serveur → ancien réglage rétabli |
| T39 | Passerelle Ollama, HTTPS, plusieurs clés |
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
- [ ] `os report` rapporté sur clé USB, puis corrections.

## 8. Reproductibilité

- [ ] Deux compilations propres comparées, écarts expliqués.

## Hors V1

PXE, ISO, NVIDIA accéléré, Ollama complet (remplacé par la passerelle),
disques 4Kn, RPC multi-PC. Abandonnés : Secure Boot, double démarrage.

## Ordre d’exécution et points de contrôle

1. Cadre → Audit → **point de contrôle**.
2. Code : mémoire, moteur et paramètres, réseau, matériel, installation,
   développement, mises à jour, interface. Tests sur l’hôte quand possible.
3. Gel → sources manquantes → **GO téléchargement**.
4. Compilation → contrôle du contenu → images.
5. QEMU → matériel ici → **point de contrôle avant compilation finale**.
6. Compilation de certification → QEMU complet → livraison → **ton test**.

## Règles

- Une phase à la fois, critère de sortie et preuve.
- Aucune modification pendant une compilation.
- Aucun ancien résultat attribué à une nouvelle image.
- Taille annoncée avant tout téléchargement sur la 4G.
- Compilations en arrière-plan avec notification réelle.
