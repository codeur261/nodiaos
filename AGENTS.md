# AGENTS.md — AIOS

## Rôle
Tu construis **AIOS**, un Linux minimal destiné à recycler de vieux PC x86-64 en machines d’inférence IA locale.

Ce fichier est la consigne de travail pour les agents qui interviennent dans ce dépôt. Lis-le avant toute modification.

## Continuité et contrôle indépendant
- Lire `MEMOIRE.md` avant de reprendre. Y consigner chaque jalon, l’artefact
  concerné, le test, son résultat et les blocages. Ne pas y écrire de secrets.
- L’utilisateur a demandé une revue GPT-6.1. Pour chaque livraison importante,
  faire contrôler les modifications et les résultats par le sous-agent
  `controle-iaos` (`.opencode/agents/controle-iaos.md`, GPT-6.1 Terra).
  Le contrôleur ne se délègue jamais à lui-même. Remonter ses objections
  et vérifier les corrections. Si le contrôle échoue, le dire explicitement.
- Pour chaque tâche longue, capter le code de sortie et le journal avec un
  mécanisme de notification vérifié. Ni `pgrep -f` qui se détecte lui-même,
  ni la seule présence d'un fichier ne valident le résultat. Pas de promesse
  d'heure ou de veille permanente sans preuve.
- Préserver le cache `dl/` et les VM ouvertes. Préparer les sources avant un
  nouveau build ; tenir compte de la 4G. Aucun modèle dans le système :
  installation depuis IAOs. Utiliser des copies de disques jetables pour
  tester. Ne jamais effacer un disque physique sans confirmation explicite.
- Identité : IAOs / Nodia Studio, cafard rouge en texte, aide FR par défaut,
  anglais en option. Commandes courtes et documentation hors ligne. Minimum
  installateur : x86-64, 2 cœurs, 4 Gio. API locale par défaut, LAN explicite.

## État actuel (réel)
- Image CPU Buildroot démarrée en BIOS et UEFI sous QEMU TCG. Une génération
  CPU a été observée avec stories260K. Voir `MEMOIRE.md` et les journaux
  pour les versions testées. Ne pas transposer ces résultats à une nouvelle
  image, aux médias Live, à Vulkan ou au matériel physique.
- Environnement hôte vérifié (machine de travail actuelle) :
  - Linux Mint 22.3 / Ubuntu noble base, noyau `6.14.0-37-generic`, x86_64.
  - RAM hôte : 11 Gio (information hôte, pas une cible AIOS).
  - GPU hôte : Intel HD Graphics 630 (i915) ; Vulkan fonctionnel côté hôte (Mesa Intel).
  - QEMU installé sur l’hôte : `qemu-system-x86_64` 8.2.2, `qemu-img`, `qemu-utils`, OVMF, `swtpm`.
  - **KVM non disponible** sur l’hôte (`/dev/kvm` absent) : les tests QEMU tourneront en TCG (plus lent), sauf si un autre hôte est utilisé.

Ne pas présenter AIOS comme fonctionnel tant que les artefacts ne sont pas compilés et testés.

## Règles de travail (obligatoires)

- Pour chaque nouvelle fonction destinée à l’utilisateur, intégrer le parcours
  dans `os` (menu de configuration) sans saisie de commande, l’aide FR/EN
  et un test du parcours. Une commande seule ne clôt pas la tâche.
- Accès : console physique root, mot de passe root verrouillé. SSH réservé
  à `admin` par clé publique. `sudo` demande le mot de passe personnel de
  `admin`. Le compte moteur `aios` reste sans shell interactif ni privilèges.
- **Implémenter, compiler, tester, puis rapporter.** Ne pas livrer uniquement de la doc/config présentée comme fonctionnelle sans compilation.
- Ne pas inventer de résultats, de versions, d’URLs, de hash, ni de tests.
- Pour chaque exigence importante, indiquer : `implémenté / compilé / testé sous QEMU / testé sur matériel physique / restant à vérifier`.
- Prendre les décisions réversibles nécessaires et les documenter. Ne demander une intervention utilisateur que pour un blocage réel ou une action destructive non déjà autorisée.
- Conserver les changements cohérents avec les conventions Buildroot/BR2_EXTERNAL.
- Ne pas utiliser `-march=native` dans les artefacts distribués.
- Ne pas incorporer de secrets, clés privées, identités machine ou mots de passe dans les images reproductibles.
- Préférer des sources officielles et des versions figées/réellement disponibles.

## Mission

MISSION — CONSTRUIRE AIOS, UN LINUX MINIMAL POUR L’IA LOCALE

Tu dois implémenter un projet de construction d’OS Linux compilable,
installable et reproductible, destiné à recycler de vieux PC en
machines d’inférence locale.

Réalise les fichiers, construis les images et vérifie les résultats.
Ne livre pas uniquement une documentation ou des configurations
présentées comme fonctionnelles sans compilation.

1. OBJECTIF

Le système doit :
- fonctionner sur des PC x86-64 anciens et récents ;
- démarrer en BIOS et UEFI ;
- fonctionner sans GPU dédié et sans CPU disposant d’AVX ;
- exploiter un GPU/iGPU Vulkan compatible lorsque c’est pertinent ;
- fournir un client SSH et un serveur SSH ;
- démarrer automatiquement son service d’inférence ;
- préserver les ressources disponibles pour l’IA ;
- conserver configurations et modèles après redémarrage.

La détection du matériel, le modèle, le contexte et les paramètres
d’inférence relèvent de l’installation et de la configuration.
Ils ne doivent pas être figés pour une machine particulière.

La V1 cible x86-64. Les CPU exclusivement 32 bits sont hors périmètre.
Les machines x86-64 avec firmware UEFI 32 bits constituent un profil
complémentaire à identifier explicitement.

2. DÉCISIONS D’ARCHITECTURE

Socle :
- Buildroot avec arbre BR2_EXTERNAL ;
- toolchain glibc, C++, threads ;
- BusyBox init ;
- eudev ;
- OpenSSH client et serveur ;
- llama.cpp compilé depuis les sources ;
- pilotes DRM, Mesa et Vulkan Loader ;
- aucun bureau graphique ;
- aucun conteneur requis pour exécuter l’IA.

Noyau :
- branche initiale Linux 6.18 LTS ;
- figer une version corrective officielle réellement disponible ;
- vérifier sa compatibilité avec la version Buildroot choisie ;
- documenter tout changement nécessaire.

Bootloader :
- GRUB pour BIOS et UEFI x86-64 ;
- table GPT ordinaire, avec partition BIOS Boot et ESP ;
- ne pas créer de MBR hybride ;
- prévoir le chemin EFI de démarrage amovible ;
- fonctionnement sans entrée NVRAM préexistante.

Secure Boot :
- ne pas annoncer son support sans chaîne de signature validée ;
- documenter clairement le mode pris en charge pour la V1.

Moteur :
- llama.cpp principal ;
- Ollama facultatif dans une phase ultérieure ;
- aucune dépendance à Ollama pour démarrer ou utiliser AIOS.

3. SOURCES ET ENVIRONNEMENT DE BUILD

Avant l’implémentation :
- lire les instructions du dépôt ;
- inventorier l’existant ;
- vérifier les documentations et sources officielles ;
- sélectionner des versions compatibles entre elles.

Figer :
- version Buildroot ;
- noyau ;
- llama.cpp ;
- éventuelles surcharges Mesa et autres paquets ;
- patches et dépendances externes ajoutées.

Utiliser les mécanismes Buildroot de téléchargement et de hash.
Éviter un second système de verrouillage divergent.

sources.lock doit récapituler les références réellement utilisées.
Aucun placeholder, URL inventée ou branche mouvante dans le build livré.

Séparer :
- sources Buildroot ;
- arbre BR2_EXTERNAL ;
- cache des téléchargements ;
- répertoires de compilation CPU et Vulkan ;
- images finales.

Proposer un environnement de compilation documenté, éventuellement
conteneurisé, avec version ou digest figé.
Le conteneur de build ne doit pas devenir une dépendance du système cible.

4. STRUCTURE DU PROJET

Organisation indicative :

aios/
  README.md
  Makefile
  sources.lock
  external.desc
  Config.in
  external.mk
  configs/
    aios_cpu_x86_64_defconfig
    aios_full_x86_64_defconfig
  board/aios/
    linux.config
    linux-qemu.fragment
    busybox.config
    genimage.cfg
    grub.cfg
    overlay/
    initramfs-overlay/
    users.txt
    post-build.sh
    post-image.sh
  package/
    llamacpp/
    aios-hwdetect/
    aios-runtime/
    aios-installer/
    aios-update/
  scripts/
    build.sh
    verify-config.sh
    audit-isa.sh
    run-qemu.sh
    compare-builds.sh
  tests/
  docs/
    architecture.md
    hardware-support.md
    validation.md
    maintenance.md

Adapter cette structure aux conventions effectives de Buildroot.

Les deux defconfig partagent le même socle :
- CPU : développement rapide sans pile Vulkan ;
- Full : CPU + Vulkan Intel/AMD.

Prévoir une vérification évitant leur divergence involontaire.

5. COMPATIBILITÉ CPU

Compiler le socle utilisateur pour x86-64 de base :
- pas d’exigence x86-64-v2 ;
- pas d’AVX, AVX2, FMA, F16C ou SSE4.2 obligatoire ;
- aucun -march=native dans les artefacts distribués.

Pour llama.cpp :
- GGML_NATIVE désactivé explicitement ;
- backend CPU de base sans AVX ;
- variantes optimisées pour les CPU compatibles ;
- sélection dynamique amont privilégiée si elle fonctionne dans
  la version figée ;
- variantes séparées et lanceur contrôlé comme solution de repli.

La sélection doit tenir compte du support CPU et du support de l’état
des registres par l’OS. Ne pas se limiter à chercher "avx" dans un texte.

Auditer :
- options de compilation ;
- dépendances ;
- exigences ELF ;
- code exécuté avant la sélection des backends.

Attention :
la présence d’instructions AVX dans une bibliothèque multi-versionnée
comme glibc ne prouve pas qu’AVX est obligatoire.
Un scan objdump global ne constitue pas une preuve de compatibilité.

Combiner audit et tests d’exécution :
- CPU sans AVX ;
- CPU sans SSE4.2 si le socle le revendique ;
- CPU AVX ;
- CPU AVX2.

Vérifier les capacités réellement présentées par QEMU.
Ne pas considérer le seul nom d’un profil QEMU comme une preuve.

6. NOYAU ET MATÉRIEL

Objectif : noyau réduit, pilotes de compatibilité en modules,
chargés uniquement lorsque nécessaires.

Conserver :
- SMP, ACPI, PCI/PCIe ;
- gestion thermique et fréquence CPU ;
- support des microcodes Intel et AMD ;
- modules, firmwares, devtmpfs, procfs, sysfs, tmpfs ;
- sockets Unix, IPv4/IPv6 ;
- console texte, clavier PS/2 et USB ;
- contrôleurs USB anciens et récents ;
- SATA/AHCI, ATA/PATA courant, NVMe ;
- stockage USB et UAS ;
- partitions GPT et MBR ;
- ext4, FAT, SquashFS et loop ;
- swap et zram disponibles ;
- cgroups nécessaires à la limitation mémoire ;
- pilotes réseau et GPU retenus.

Réseau :
- familles Ethernet Intel, Realtek, Broadcom courantes ;
- adaptateurs Ethernet USB courants ;
- Wi-Fi Intel, Atheros, Realtek et Broadcom selon support amont ;
- cfg80211/mac80211 et composants nécessaires.

GPU :
- DRM ;
- i915 ;
- amdgpu ;
- pilotes complémentaires uniquement avec justification.

Retirer du profil principal :
- audio ;
- webcams, acquisition vidéo et télévision ;
- Bluetooth ;
- hyperviseur ;
- instrumentation de développement lourde.

Ne pas désactiver les protections CPU par défaut.
Ne pas imposer le gouverneur performance.
Préserver la gestion thermique des vieux PC et portables.

Vérifier les symboles Kconfig dans les sources sélectionnées.
Contrôler la configuration finale après résolution des dépendances.

7. FIRMWARES ET MICROCODE

Séparer :
- microcodes CPU et leur chargement précoce ;
- firmwares GPU ;
- firmwares réseau.

Construire une sélection documentée couvrant les familles annoncées.
Conserver les fichiers associés nécessaires aux firmwares sélectionnés.

Ne pas copier aveuglément tout linux-firmware.
Ne pas réduire la sélection au point de casser le matériel promis.

En cas de firmware manquant :
- identifier le périphérique ;
- afficher le nom du fichier demandé ;
- permettre son ajout par un mécanisme documenté.

Respecter les licences de redistribution.

8. DÉMARRAGE ET STOCKAGE

Utiliser un initramfs réduit contenant :
- outils de montage ;
- modules nécessaires au disque de démarrage ;
- dépendances de ces modules ;
- prise en charge de SquashFS et loop ;
- script /init ;
- console de récupération.

Sélection des partitions par UUID/PARTUUID.
Prévoir un délai borné pour l’apparition du stockage USB.
Ne jamais dépendre de noms fixes comme /dev/sda.

Architecture installée cible : six partitions GPT.

1. BIOS_BOOT
   Réservée à GRUB BIOS.

2. ESP
   FAT32, chargeur EFI et éléments GRUB nécessaires.

3. SYS_A
   ext4 contenant un ensemble versionné :
   - noyau ;
   - initramfs ;
   - rootfs.squashfs ;
   - manifeste.

4. SYS_B
   Même organisation pour mise à jour et récupération.

5. CFG
   ext4 : réseau, clés SSH, réglages et état persistant.

6. DATA
   ext4 : modèles, téléchargements et journaux bornés.

Dimensionner ESP et slots d’après les artefacts mesurés avec marge,
sans imposer arbitrairement une taille trop petite.

Le rootfs SquashFS est monté en lecture seule depuis le slot choisi.
Les modules correspondent exactement au noyau de ce slot.

Ne pas recopier l’image système entière ou les modèles en RAM.
Utiliser de petits tmpfs bornés pour les données temporaires.

Définir précisément les montages persistants.
Éviter un overlay global non maîtrisé qui grossit sans contrôle.

9. MISES À JOUR ET ROLLBACK

Implémenter après validation du premier démarrage et de l’inférence.

Une mise à jour concerne un ensemble cohérent :
- noyau ;
- initramfs ;
- modules ;
- rootfs ;
- manifeste.

Écrire dans le slot inactif, vérifier les artefacts, puis programmer
un démarrage d’essai.

Prévoir :
- nombre borné de tentatives ;
- validation explicite d’un démarrage réussi ;
- retour automatique au slot précédent ;
- gestion d’une coupure pendant l’écriture ;
- migrations de configuration compatibles avec le retour arrière.

Éviter de modifier le bootloader lors d’une simple mise à jour système.

Vérifier l’authenticité des mises à jour par signature.
Une empreinte téléchargée depuis la même source ne remplace pas
une signature vérifiée avec une clé de confiance.

Choisir un mécanisme existant si compatible avec cette architecture,
sinon documenter et tester précisément le mécanisme implémenté.

Ne pas annoncer un rollback fiable sur la seule présence de SYS_A/SYS_B.

10. VULKAN SANS BUREAU

Intégrer :
- DRM noyau ;
- firmwares ;
- libdrm ;
- Vulkan Loader ;
- Mesa ANV Intel et RADV AMD ;
- fichiers ICD ;
- backend Vulkan de llama.cpp.

Éviter Xorg, Wayland, GLX et les dépendances graphiques inutiles,
dans la mesure permise par les versions retenues.

Vérifier les dépendances réelles de Mesa, notamment LLVM.
Mesurer leur coût en compilation et en stockage.

Ne pas utiliser Vulkan logiciel pour l’inférence CPU.
Exclure explicitement les périphériques logiciels de la sélection.

Vérifier les fonctions et extensions nécessaires au backend :
la simple présence d’un périphérique Vulkan n’est pas suffisante.

Traiter les anciens GPU AMD selon leur ID et leur pilote.
Ne pas appliquer des paramètres amdgpu/radeon globaux sans contrôle.

NVIDIA :
- le système reste utilisable sur CPU ;
- accélération hors profil principal ;
- aucune promesse de compatibilité NVIDIA universelle.

11. MOTEUR ET CHOIX DU BACKEND

Compiler :
- serveur ;
- outil CLI ;
- benchmark ;
- backends et bibliothèques nécessaires.

Prévoir les modes cpu, vulkan et auto.

Mode auto :
- démarrer sur CPU si le GPU n’est pas utilisable ;
- tester Vulkan avec le modèle effectivement sélectionné ;
- borner durée et consommation du test ;
- comparer CPU/Vulkan lorsque possible ;
- enregistrer le résultat.

Le cache du profil dépend au minimum :
- du matériel ;
- du noyau et du pilote ;
- de Mesa et du moteur ;
- du modèle et de sa quantification ;
- des principaux paramètres d’exécution.

Sans modèle disponible, différer le test réel.
Ne pas bloquer le démarrage ou SSH dans l’attente d’un téléchargement.

En cas de plantage :
- relances limitées et espacées ;
- repli CPU si l’échec est attribuable au GPU ;
- arrêt explicite si le modèle échoue aussi sur CPU ;
- raison consultable ;
- commande pour réinitialiser et retester.

Ne pas masquer un modèle incompatible comme un simple problème GPU.

12. MODÈLES ET COMPATIBILITÉ

Ne pas embarquer un gros modèle obligatoire dans l’image système.

Accepter :
- import depuis un disque ou une clé ;
- téléchargement HTTPS ;
- installation ultérieure.

Tester :
- un petit GGUF de référence ;
- le modèle LFM/GGUF de l’utilisateur lorsqu’il est disponible.

Vérifier :
- architecture supportée ;
- tokenizer ;
- template de conversation ;
- quantification ;
- opérations nécessaires sur CPU et Vulkan.

Un fichier GGUF n’est pas une garantie universelle de compatibilité.

Pour un téléchargement :
- contrôler l’espace disponible ;
- écrire dans un fichier temporaire ;
- vérifier taille et empreinte attendues ;
- renommer après validation ;
- préserver le modèle précédent en cas d’échec.

13. MÉMOIRE ET SUPERVISION

Faire fonctionner le moteur sous utilisateur dédié non privilégié.

Créer un groupe de contrôle mémoire dédié :
- limite calculée selon la machine et configurable ;
- réserve pour le système, SSH et les outils d’administration ;
- politique explicite en cas de dépassement ;
- prise en compte du swap.

Avec BusyBox init, configurer explicitement le montage des cgroups
et l’affectation du processus. Ne pas supposer que systemd le fera.

zram :
- option configurable ;
- taille bornée ;
- éviter la double compression avec d’autres mécanismes ;
- ne pas la présenter comme une extension garantie de la capacité
  d’inférence.

Ne pas multiplier automatiquement les instances du moteur.
Garder une configuration prudente, modifiable à l’installation.

Tester qu’un dépassement mémoire du moteur ne coupe pas SSH
et ne provoque pas de boucle infinie de relancement.

14. RÉSEAU ET SSH

Intégrer :
- DHCP et configuration statique ;
- DNS ;
- iw et wpa_supplicant ;
- synchronisation horaire ;
- certificats CA ;
- téléchargement HTTPS.

Si l’horloge est incorrecte :
- permettre sa correction ;
- signaler clairement l’échec TLS ;
- ne jamais désactiver automatiquement la vérification des certificats.

SSH :
- client et serveur ;
- clés hôtes uniques générées sur la machine ;
- persistance des clés ;
- import d’une clé publique ;
- aucun mot de passe partagé ni clé privée distribuée.

Prévoir un accès console pour l’installation initiale.

API d’inférence :
- écoute locale par défaut ;
- tunnel SSH documenté ;
- exposition réseau directe configurable explicitement.

15. INSTALLATEUR ET MODE LIVE

Le mode Live sert au diagnostic sans écriture automatique
sur les disques internes.

Ne pas monter automatiquement les partitions internes en écriture,
ni activer leur swap.
Contrôler également les effets de la récupération de journal
lors des montages de diagnostic.

Afficher :
- CPU et instructions ;
- mémoire ;
- disques, modèle, capacité et identifiants ;
- interfaces réseau ;
- GPU et état du support Vulkan.

Exclure comme cible :
- le disque contenant le système Live ;
- ses partitions ;
- les périphériques dont dépend le système en cours.

Avant effacement :
- afficher la cible exacte et les partitions concernées ;
- demander une confirmation explicite ;
- revérifier l’identité du disque juste avant l’écriture.

Ne pas parser les disques depuis du texte destiné à l’affichage humain.
Utiliser les interfaces structurées disponibles.

Configurer :
- disque ;
- réseau ;
- clé SSH ;
- modèle ;
- backend ;
- contexte, threads et mémoire.

Vérifier les systèmes de fichiers avant montage en écriture lorsque
nécessaire. Gérer les erreurs irrécupérables sans boucle de reboot
ni réparation destructive silencieuse.

16. VALIDATION PAR ÉTAPES

A — Sources et squelette
Versions réelles, recettes, configurations et environnement de build.

B — Boot CPU
BIOS puis UEFI sous QEMU ; stockage, réseau, console et SSH.

C — Inférence CPU
Test réel sans AVX, puis variantes optimisées.

D — Vulkan
Compilation, énumération, test sur matériel Intel/AMD disponible,
puis échec GPU et repli CPU.

E — Installation et persistance
Installation sur disque virtuel, reboot, clés et réglages conservés.

F — Mise à jour
Slot inactif, démarrage d’essai, validation, échec et retour arrière.
Tester une interruption d’écriture.

G — Allègement
Mesurer puis retirer uniquement les composants démontrés inutiles.

Ne pas bloquer le travail CPU sur la disponibilité d’un GPU physique.
Classer les tests matériels indisponibles comme restant à vérifier.

17. REPRODUCTIBILITÉ ET LIVRAISON

Fournir :
- dépôt complet ;
- commandes de build ;
- configurations finales ;
- manifestes de versions et empreintes ;
- images réellement produites ;
- rapports de validation ;
- limites matérielles connues ;
- sortie make legal-info et compléments nécessaires.

La reproductibilité doit être testée par deux builds propres.
Comparer les artefacts, expliquer les différences et maîtriser
timestamps, chemins et identifiants générés.

Les secrets et identités propres à la machine doivent être créés
au déploiement, pas incorporés dans l’image reproductible.

Mesures à rapporter :
- taille noyau/initramfs/rootfs ;
- RAM au repos, avec méthode ;
- temps de démarrage ;
- performances CPU et Vulkan ;
- comportement en manque de mémoire.

Pour chaque exigence, indiquer :
- implémenté ;
- compilé ;
- testé sous QEMU ;
- testé sur matériel physique ;
- restant à vérifier.

Ne pas inventer les résultats.
Ne pas qualifier l’OS de fonctionnel si seul son plan est écrit.

## Ordre d’exécution attendu
Commencer par **A, B et C**, puis poursuivre D → G.
Ne pas bloquer A/B/C sur l’absence de GPU physique.
