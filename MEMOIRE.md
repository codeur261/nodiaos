# IAOs / Nodia Studio — mémoire de travail

## 12 décembre 2026 — reprise

- Lire `AGENTS.md`. Revue indépendante par `controle-iaos` (GPT-6.1 Terra).
  Le profil est à la demande, pas un service de surveillance permanent.
- Projet local sans historique Git. `output-cpu/` est la sortie Buildroot ;
  `dl/` est partagé. Ne pas lancer `clean` pour changer l'overlay. Les
  paquets locaux modifiés nécessitent leur cible `*-rebuild` avant le
  réassemblage. Images et sessions tmux ne changent pas de version ensemble.
- Priorités utilisateur : console autonome FR/EN, modèles installés depuis
  IAOs, API réseau après activation, Live USB et mini-installateur par IP.
  Pas d’annonce « prêt » sur la seule présence de commandes.
- Hôte : QEMU TCG. `aios-cpu` et `nodia` sont des sessions utilisateur
  potentiellement anciennes. Ne pas les interrompre. Tests sur copies.

### Preuves et limites

- CPU Linux 6.18.66, BIOS et UEFI, accès SSH par clé : `logs/boot-cpu-*.log`.
  Console ASCII et menu : `logs/console-*.log`. Images CPU successives.
- `tests/inference-qemu.py` / `logs/inference-qemu.log` : copie de l’image
  CPU, téléchargement de stories260K (1 185 376 octets) **dans la VM**,
  SHA256, génération HTTP de 8 tokens sans AVX ni SSE4.2, arrêt, génération
  CLI et benchmark ; redémarrage UEFI, clé hôte et réglage des threads
  conservés, autostart et requête locale. Aucun test LFM, GPU ou PC physique.
- Échecs historiques : alerte de nuit incorrecte ; confusion noyau/headers ;
  GRUB `efi_uga`, `/lib64`, loopback et option opkg corrigés. Installateur :
  clés du manifeste divergentes puis `partprobe` occupé. Mini-installateur :
  `libz.so.1` absent au chargement de Python. Vérifier chaque correction
  par une installation et un redémarrage sans le support source.
- `make disk` produit le disque de référence, `make live` et `make netboot`
  les supports distincts. Serveur : `make serve IP=adresse_ipv4_locale`,
  port 8090. Le manifeste du client réseau doit correspondre aux fichiers
  servis. Ne pas confondre ce serveur et l'API d'inférence.
- Restant : validation des supports, LAN, restauration A/B, Wi-Fi matériel,
  Vulkan, tests de charge mémoire, reproductibilité et licences. Consulter
  les entrées suivantes pour les résultats plus récents.

### Contrôle indépendant GPT-6.1 Terra — 12 décembre

- Première revue réalisée sur GPT-6.1 Terra en lecture seule (consigne de
  session), puis profil persistant `controle-iaos` reconnu par
  `opencode debug agents` avec `openai/gpt-6.1-terra`. Le contrôle confirme
  la preuve CPU, pas l'installation ni le rollback. Aucune validation physique.
- P0 signalés : swap actif, course d’identité du disque, média dupliqué.
  Modifications : refuser le swap actif, lier sgdisk au descripteur ouvert,
  revérifier diskseq/PARTUUID, bloquer les PARTUUID ambigus. Refaire les tests.
- P1 : vérifier l'authenticité du retour arrière, la publication réseau
  atomique et les scénarios d'interruption. Ne pas mêler des journaux de
  versions différentes. Contrôle de la nouvelle image encore nécessaire.
- Après inclusion des dépendances Python, le mini-installateur atteint la
  saisie de l'IP. Le test a ensuite attendu un choix Ethernet à cause de
  `sit0` ; filtre corrigé dans le code, à retester. LAN et activation du
  modèle à la sélection en cours d'intégration.

### Point urgent — 12 décembre

- QEMU : installation réseau BIOS puis Live UEFI réussies sur disques jetables,
  redémarrés chacun en BIOS et UEFI (`logs/media-netboot-bios.log`,
  `logs/media-live-uefi.log`).
- `tests/inference-qemu.py` réussi : sélection, HTTP externe via redirection
  QEMU 401 sans clé, 200 avec clé, retour local et redémarrage UEFI
  (`logs/lan-acceptance.log`). Pas de test physique.
- Images QEMU/netinstall corrompues par automontage hôte supprimées.
  `work/aios-live-cpu.img` et `work/aios-nodia.img` conservés (sessions tmux).
  Scripts corrigés : ext4 peuplé après détachement, publication netinstall
  atomique. À valider par une nouvelle génération propre.
- Build incrémental Vulkan relancé après interruption (timeout wrapper) pendant
  téléchargement Mesa (`dri.freedesktop.org` lent). Watcher réarmé, statut dans
  `logs/vulkan-build.status`. Pas encore terminé.
- LFM : non téléchargé/testé, mais pas jugé incompatible. stories260K (petit
  GGUF) a été validé en génération CPU ; tout modèle GGUF compatible llama.cpp
  reste à tester réellement (taille/RAM/CPU/Vulkan).

### 12 décembre — correction du faux succès Vulkan

- `logs/vulkan-build.log:11425-11441` : CMake ne trouve pas SPIRV-Headers,
  make retourne 2. Le script `work/finish-vulkan.sh` a poursuivi l’assemblage
  malgré l’erreur puis écrit DONE. Statut rectifié manuellement. Ne pas réutiliser ce script.
- Les trois SHA256 correspondent. `unsquashfs -l images/netinstall/rootfs.squashfs`
  montre ANV, RADV, ICD, loader et vulkaninfo mais aucun libggml-vulkan.
  Images de 15:51–15:52 non validées sous QEMU. Seuls les résultats des
  versions CPU antérieures sont acquis. A/B et matériel restent à vérifier.

### 12 décembre — arrêt et plan

- Compilation arrêtée à la demande (code 143). Images et netinstall supprimées.
- Modifiés depuis, non testés : SPIRV-Headers, check-rootfs, swap 16 Gio,
  menu swap, DHCP/Wi-Fi, Vulkan auto, mmap.
- `PLAN.md` : plan complet V1. Ne rien exécuter avant le GO utilisateur.
- Constat `output-cpu/target` : clang/ld/make/git/node présents mais ni
  stdio.h, ni crt1.o, ni libc.so, ni cmake/pkg-config/pip. Compilation
  native jamais testée et non fonctionnelle. Installateur de sources absent.
  Ajouté au plan : B16, D15–D17, phase 6 bis (C1–C12), tests T31–T34.

### 12 décembre — GO, cadre et audit

- GO reçu. Dépôt Git initialisé sur `main`, état de départ `903ac09`.
  Caches, sorties, journaux et images ignorés ; aucun push.
- `docs/audit.md` : inventaire A1–A10. Rectification SDK : les en-têtes,
  objets de démarrage et `libc.so` sont dans `/opt/aios-sdk/sysroot` de
  l’ancien SquashFS ; compilation native non démontrée, installateur de
  sources absent. KV et contexte par modèle à implémenter.
- `make source` dans un namespace sans réseau, avec répertoire de travail
  neuf : code 0, cache complet pour la configuration Vulkan actuelle
  (`logs/audit-source.log`). Nouveaux paquets du plan non inclus.
- `make check-rootfs` sur l’ancien SquashFS : rejet attendu du backend
  Vulkan absent, code 2. Ni build, ni nouvelles images, ni nouveau QEMU.
- Revue du plan par `controle-iaos` : objections sur traçabilité et deux
  builds, protections des disques, A/B, estimation KV et isolation des
  builds tiers intégrées à `PLAN.md`. Validation technique encore ouverte.
- Point de contrôle utilisateur prévu par le plan à la fin de l’audit.

### Reprise — mémoire M1 à M8

- `TODO.md` suit le plan et les preuves. Jalon de développement uniquement.
- `tests/memory-qemu.py` : sortie 0, trois démarrages directs TCG, 2 vCPU,
  4096 Mio ; noyau et SquashFS existants, initramfs de test temporaire,
  aucune compilation, aucun téléchargement. Journaux `logs/memory-result.log`
  et `logs/memory-qemu.log`. Les premiers essais ont révélé la commande
  `stat` absente, un problème de propriétaire de clé dans la fixture et
  le comptage des tâches d’un même groupe OOM ; tests corrigés.
- Swap 16 Gio → 2 Gio / 35 + zram, Live sans swap, filtrage des cibles,
  dépassement mémoire simulé sous cgroup et reconnexion SSH. Bibliothèque
  ext4 secondaire en lecture seule et `mmap` CPU confirmé via `/proc` ;
  génération de huit tokens avec un GGUF synthétique non entraîné du test.
  Ce test ne mesure pas la qualité du modèle ni le comportement Vulkan.

### Après coupure de courant — reprise 3.3

- `git fsck --full`, `git diff --check` réussis. `disk_swap.py` partiellement
  écrit : ancienne version et fin du remplacement mélangées, syntaxe invalide
  à la ligne 102. Reconstruction du bloc, contrôle de syntaxe shell/Python/JSON
  et contrôle des fichiers source. SHA256 des trois artefacts identiques à
  l’audit ; 114 archives revérifiées (128 couples fichier/empreinte).
- GPT des deux anciennes VM contrôlées, `fsck.fat -n` et `e2fsck -fn` sur
  copies des dix partitions FAT/ext4 : tous les codes 0, voir
  `logs/post-outage-vms.log`. Aucun fsck du disque physique monté.
  Hôte : dnsmasq en conflit sur le port 53, casper-md5check sans fichier de
  contrôle ; pas d’intervention sur ces services.
- Objections GPT-6.1 : ancien swap à préserver, identité du second disque
  à vérifier au montage, OOM à tester sur le moteur lui-même. Corrections :
  nouveau swap séparé et vérifié avant remplacement, contrôle UUID/numéro
  de périphérique/diskseq avant et après montage en lecture seule.
- `python3 tests/memory-qemu.py` code 0 après correction de la navigation
  VT100 du test. Échec d’allocation, échec de `mkswap`, substitution du
  périphérique et arrêt brutal de la VM pendant la préparation du swap :
  refus ou restauration attendus. Menu FR → 2 Gio / 35 / zram actif après
  redémarrage. OOM forcé du serveur réel (limites de test, pas un test de
  charge représentatif) : la même session SSH a répondu après le kill.
  Journaux `logs/memory-{result,qemu}.log`. Aucun test sur matériel physique.
- État sauvegardé dans Git `786f8b6`. SHA256 de `logs/memory-qemu.log` :
  `d62727545ef72d04975d6bc70a285ca05a87611807902092f66eba5a6961d71e`.
  L’ancien `logs/vulkan-build.status` a été rectifié : le processus avait
  été interrompu volontairement (SIGTERM, 143), malgré le `rc=0` du trap.
  SPIRV-Headers est maintenant résolu par CMake, mais `libggml-vulkan`
  n’a pas été produite. Ne pas assimiler le cache CMake à un build réussi.

### 3.3 — contre-revue et 3.4 — premiers profils

- La revue a relevé un écho SSH possible dans la première preuve. Nouveau
  test sans PTY distant ni écho local : avant/après OOM du vrai serveur,
  `aios:289` dans le même shell et code SSH 0. Objections levées pour les
  essais de développement par `controle-iaos`. Nouveau SHA256 de
  `logs/memory-qemu.log` : `c1fec829ad7cab0e0d12a5858520edf082a2569715d55baa4f76ea48dc890a98`.
- `python3 tests/memory-qemu.py --profiles`, code 0, deux boots directs,
  GGUF synthétique, traces de l’allocateur activées uniquement dans le test.
  `/props` confirme contexte 1 024 × 2. K/V f16 : 0,50 Mio ; q8_0 :
  0,27 Mio ; q4_0 : 0,14 Mio. Génération de 8 tokens par combinaison.
  Refus du contexte excessif et de Flash Attention désactivé avec V quantifié.
  Repli de configuration sur échec de Vulkan forcé, persistance et reset.
  Voir `logs/profiles-result.log`, `logs/profiles-qemu.log`. Aucun essai
  d’accélération Vulkan ni de certification dans ce passage.

### V1 — profils et administration

- `tests/memory-qemu.py --profiles` code 0, SHA256 `logs/profiles-qemu.log`
  `712857c123f4054f47ae496f5d2bf4dacd710bae66b6571730d42853ad8bc546`.
  Menu avancé, trois formats KV avec traces par lancement, T37 (2 actifs,
  1 différé, 3 × 128 tokens), génération limitée à 5, veille et réveil.
  Restauration du lien de sélection testée par exception injectée.
- `tests/memory-qemu.py --access` code 0, SHA256 `logs/access-qemu.log`
  `370ccb401200398604ba45e1547537e8f5bbfdf2527da93bca9dc0573ef24996`.
  Trois boots directs, menus FR/EN, SSH admin uniquement par clé, refus de
  l’ancien compte, arrêt persistant, vérification du secret par libcrypt,
  quatre erreurs simples injectées. Configurations CPU/Full résolues avec
  root verrouillé et sudo activé, visudo hôte OK, contrôle de permissions
  testé sur SquashFS synthétique. Pas de sudo cible dans cet essai.
- Contre-revue `controle-iaos` : débit nul à l’instant de lecture, mémoire
  libérée à mesurer ; coupure et double échec d’activation à tester, confirmer
  l’absence d’écoute et le vrai sudo via SSH. Ancien système avec scripts
  injectés uniquement. Pas de certification. Refonte des langages après V1.

### Réseau — développement hors ligne

- L’ancien wpa_supplicant n’avait ni SAE ni EAP. Activation WPA3 et EAP dans
  les deux defconfig. Archive 2.12 vérifiée dans `dl/`. Compilation isolée
  sur copie des sources préparées, configuration Buildroot Full, toolchain
  cible existante. `logs/wpa-build.log` : configuration seulement malgré le
  code 0 de make. `logs/wpa-compile.log` : compilation et édition de liens,
  code 0, SHA256 du binaire de test
  `32d1eb97e161d5dd81476610761b82a5f3e2ea8c4d4bc2a9d57a61c5c5d5352c`.
- Premier essai Ethernet : `eth0` n’existe pas. Le menu liste maintenant les
  interfaces physiques et leur adresse MAC. `QA_WPA=work/wpa-test.1gRpfF/src/wpa_supplicant/wpa_supplicant
  python3 tests/memory-qemu.py --network`, code 0, deux boots directs TCG,
  `logs/network-qemu.log` SHA256 `ddbdeeeebce21ba5ff7405a6a67680a43c9e2c8c0120f9166dfda8384d8fdc5e`.
  SSH, nom d’hôte, réseau fixe (route et DNS) persistant, retour au DHCP
  et reconnexion SSH. Le réseau QEMU isolé n’a fourni ni DNS ni route par
  DHCP. Validation du parseur WPA sur 5 profils, erreur témoin rejetée.
  Aucun test radio, portail, Internet, branchement USB ou câble tardif.

### Moteur CPU — T24 et T40

- Séparation des ports QEMU après un échec de redirection (2287 occupé).
  `--profiles` code 0, journal remplacé, SHA256 `logs/profiles-qemu.log`
  `3f06f6d20bf84b284bca7810a5a0b1801395858748dea36375e90838fe18ef27`.
  Débit moyen positif sur 384 tokens synthétiques, retrait du mapping du
  GGUF en veille puis retour après génération. Menu Optimiser : six mesures,
  sélection 2 threads, 256/128 et f16 sur ce seul essai ; réutilisation
  du résultat CPU. Deux relances après kill, arrêt au troisième échec,
  annulation manuelle. Aucun benchmark Vulkan réel.
- `tests/memory-qemu.py` code 0, quatre boots, SHA256 du nouveau
  `logs/memory-qemu.log` : `bff3b1e5333b53f55cbdea6b9186059bd70c6f4fedc4cdc44b45ba35f6de905f`.
  OOM moteur sans boucle, même shell SSH admin PID 302, code 0.
  Ces deux campagnes précèdent les changements HTTPS.

### Contre-essais supervision, HTTPS et réseau

- `--api` et `--profiles` ont échoué (1) : `status` remplaçait les arguments
  par la ligne de commande binaire du superviseur. Variable corrigée, puis
  codes 0 sur l’ancien SquashFS avec scripts injectés, QEMU TCG direct.
  SHA256 `logs/profiles-qemu.log`
  `404cdbedea57299108474c6aec0d602f58bab18a3b3d358ef9da6dc8db67b083` :
  T24 y compris diagnostic et premier essai raté, T37, T40 CPU.
- OpenSSL cible isolé `work/openssl-test.EbZFB9/src/apps/openssl`, SHA256
  `cd2bfc7a2b55eb1360c311faad78405baba950f6d9a2bf8bb632ec3eccd975a5`.
  `logs/api-qemu.log` `a399792031543e76f51933cef53246686449a516fe62e81a8fd4c706b39beed6` :
  trois boots, confiance TLS, réponses 401/200, suppression d’une clé sans
  invalider l’autre, rotation et 401 pour les deux anciennes après reboot.
- `--network` code 0, journal avant ajout du fuseau
  `ccdfd87efd16e4c98c7270b1f437a3879f5c44a70afc2d14489a2129fb78c929` :
  restauration avec et sans JSON, secours filaire sur JSON corrompu et SSH.
- CPU et Full : defconfig résolues avec nftables et tzdata. Linux 6.18.66
  olddefconfig isolé `work/kconfig.LopZgR/.config` : NF_TABLES_INET et
  NFT_CT intégrés. `python3 tests/firewall.py` code 0 sur l’hôte dans deux
  espaces réseau jetables : accès TCP, changement et fermeture du port API.
  Compilation cible et validation du démarrage avec filtrage à faire.
- Revue GPT-6.1 : démarrage sans règles et migration Wi-Fi historique
  à corriger. Contrôle obligatoire avant mise en réseau et ouverture LAN ;
  refus avant mutation d’un ancien profil Wi-Fi sans JSON (migration à faire).
  `logs/firewall-result.log` code 0, SHA256
  `54b13dfb87510b8c14530839dc33f2820c98c1722dd4fa82b26a89bd1ab6ba6e`,
  règles absentes refusées et menu FR sur hôte, après correction du lanceur
  de test qui tentait de créer /run/nodia hors de son espace accessible.
- Nouvelle fixture : contrôle nft explicitement neutralisé **dans l’initramfs
  de test uniquement**. `--api` 0, SHA256 `logs/api-qemu.log`
  `871882b30b5bd5f6827b3a7e45009a5705f5924a2980d80118f1c924bebcd479`,
  200 pour la nouvelle clé et 401 pour les deux précédentes au troisième boot.
  `--network` : `timeout` absent (127), remplacé par attente bornée en sh ;
  code final 0, SHA256 `logs/network-qemu.log`
  `43e58b13850d50974e9c12df6e91ec688a7b4ea253030dab74fe58bb5c47578f`.
  Deux TZif hôte injectés, Paris choisi par menu et relu, IP absente câble
  débranché puis 10.0.2.15 et SSH après branchement QMP. Pas de preuve
  DNS/route DHCP ni du lien /etc/localtime définitif.

### Discussion web et correctifs de la contre-revue

- Page autonome servie par `llama-server --ui --path`. Recette : désactivation
  explicite de l’acquisition d’assets HF et du build npm. Reconstruction
  cible en attente. Firefox 146.0.1 isolé, `tests/web-chat.py` contre un
  double HTTP, code 0 : FR/EN, 401, deux tours, HTML traité en texte,
  remise à zéro. `logs/web-result.log` SHA256
  `9be5a005964a7e61cb9137a43c95647a3c858a738b878ae21486b34b7482306d`.
- `--api` QEMU trois boots code 0 avant ajout de la passerelle,
  `logs/api-qemu.log` SHA256
  `ec8ba6f95aeca09a01ace84e3edc6aeee008c95bdf90347450ff19a12607bc97`.
  Menu Discussion, page HTTPS accessible sans clé, chat refusé sans clé,
  trois tokens générés via `/v1/chat/completions` avec clé.
- Revue : contrôle de la politique drop et du hook input ajouté. Essai
  hôte avec politique accept injectée puis refusée, code 0, SHA256 du
  `logs/firewall-result.log` `49fafe72bc45faaeb934874514982488642ac1ecdda992b513eb535cdb1057e4`.
  Sélection Wi-Fi et changement de carte passent par `change()`.
  `--network` code 0, `logs/network-qemu.log` SHA256
  `ce093456d88ad242cc0ad4e258ab91e926b10f18764d67b7e4b89e23c13943c4`.
  Test du refus avant mutation via sélection enregistrée, radio simulée
  pour ce refus uniquement. Pas de migration automatique du Wi-Fi ancien.

### T39 — passerelle locale, portée des essais

- `api ollama on|off`, menu FR/EN, écoute 127.0.0.1:11434 sous `aios`,
  démarrage optionnel S89gateway. Premier `--api` code 0, journal remplacé
  `d2598e5bc4337f21a2b3b8384c31296beadcfc678448b56bf02d55d519ce1d2b`.
- Objections GPT-6.1 traitées : quatre clients bornés, erreur NDJSON sans
  second en-tête HTTP, comparaison de toute la chaîne d’entrée au fichier,
  retrait de l’écriture WPA avant refus. Test hôte `tests/gateway-stream.py`
  code 0, erreur puis déconnexion après un fragment, `logs/gateway-stream.log`
  `b76fbf63b51eed7cd5f8e5509a17a77cd3600da23246761cae6661d3c0d05783`.
  `tests/firewall.py` code 0 y compris accept général injecté sous policy
  drop, `logs/firewall-result.log`
  `0bf04321227a9bea29505d767a39f2a1d5c030ea5bf60defd98ef0a76fe48285`.
  Vérifier la représentation des règles avec nft 1.1.7 cible.
- `--network` et `--api` codes 0, trois boots chacun, mêmes limites de
  fixture. SHA256 `logs/network-qemu.log`
  `3f7c343df64c7190bb0c1d3ea74b15a9a3866198760ff8441e9e77a862b2078d`,
  `logs/api-qemu.log`
  `65ef6fdced43135f8b210a3b539bff5560b75e506f26d652349f72ace9c45eec`.
  Deux occurrences de WEB_CHAT_OK et OLLAMA_OK : menu d’activation,
  redémarrage, clé requise en partage, client lent, liste et modèle actif,
  génération et chat avec/sans flux. Arrêt et fermeture du port testés.
  Clients Ollama tiers et Open WebUI non testés.

### E1 — première édition de liens du backend Vulkan

- Reprise incrémentale hors ligne, CMake de `output-cpu/host/bin`, cible
  `ggml-vulkan` seule, deux tâches. `logs/vk-backend.status` 0 ; journal
  SHA256 `5d1d600f4f327b9eb264a2620623fab341920d5a437d5b00eb7aff1f45cbf0fd`.
  `output-cpu/build/llamacpp-v1.1.1/bin/libggml-vulkan.so` : ELF x86-64,
  33 004 696 octets non dépouillé, SHA256
  `50dce6d20335c9f795fc6a725846f8401aac350f1b7e88664bfd9a9c03814b39`.
  Export `ggml_backend_init`, dépendances dont libvulkan.so.1. Pas
  d’installation dans le target ni de nouveau SquashFS.
- Deux essais `vulkaninfo --summary` du target en espace isolé : code 1,
  `logs/intel-summary.log`, `logs/intel-dri.log`, refus d’accès au renderD128.
  ACL de session lightdm, pas aheshman. Aucun changement de permissions.
- Premier montage du module sur target en lecture seule impossible. Corrigé
  par montages temporaires privés dans /tmp de bwrap. `tests/native-backend.py`
  avec `--plugin` code 0 ; `logs/native-cpu.log` SHA256
  `b873fa2e8af2638b6c86873b8758ffa95aac15842710aca5e500621f2c55de22`.
  `dlopen` par Python cible, CPU Haswell avec GGUF synthétique, refus de
  `-dev Vulkan0` code 1 sans nœud de rendu. Ne mesure pas le GPU.
- Le cache de comparaison inclut maintenant les greffons sous `/usr/bin`,
  les bibliothèques llama et les ICD. Premier `--profiles` avec
  `QA_VK_PLUGIN` : échec 1 en exigeant le maintien du mapping sur VM sans
  GPU. Vérifier l’éventuel refus d’initialisation dans la trace du serveur.
- Contre-essai `QA_VK_PLUGIN=output-cpu/build/llamacpp-v1.1.1/bin/libggml-vulkan.so
  python3 tests/memory-qemu.py --profiles` code 0 ; module injecté via
  `GGML_BACKEND_PATH` depuis SYS_A jetable. `logs/profiles-qemu.log`
  `448486c486ceca744705bf5878e81c2093cf59c0abd9099654f05fe85e6cfb17` :
  `ggml_backend_init returned NULL` sans GPU, génération CPU de 8 tokens,
  T24/T37/T40 réussis. Aucun déport GPU démontré.

### C1 — compilation et exécution natives

- Échec réel de l’ancien SDK : `/usr/lib64/libc_nonshared.a` absent, puis
  `-lpthread` non résolu. Recette corrigée avec les archives de liaison glibc,
  dépendances OpenSSL et zlib et recherche dans les bibliothèques du système.
  Le motif `libc*.so*` copiait également libclang plusieurs fois ; resserré.
- `tests/native-sdk.sh`, code 0 dans bwrap avec target Buildroot et SDK
  reconstruit séparément. C/libm, C++17/thread/exception, OpenSSL et zlib
  compilés, liés et exécutés. Versions Node, npm, Git et Python affichées.
  `logs/native-sdk-libs.log` SHA256
  `27a45a7542296437341f76c2fad19c75e5ff15edaddbec43d14a5127725e43af`.
- `--sdk` : premier peuplement du disque témoin 128 Mio trop petit (1),
  ordre corrigé. Dernière fixture : montage sur l’ancien SquashFS du SDK
  généré par `install-sdk` sur DATA et des quatre pilotes. Revue GPT-6.1
  pendant le démarrage, puis code final 0 et marqueurs `cc OK (42)` et
  `c++ OK (42)` vérifiés. `logs/sdk-qemu.log` SHA256
  `b77decc8404a54877bfb23c2f781259a524b584eae5333aaa9c579fa1679b283`.
  Parcours du menu français, exécution sous nobody, aide anglaise. Refaire
  sur image finale sans injection ; installation des sources encore à faire.

### Pré-inventaire hors gel

- `show-info` Full, comparaison à `dl/`, puis HEAD uniquement : libmnl,
  libnftnl, nftables, sudo, Links, tzcode et tzdata, 14 553 805 octets au
  total. `logs/preflight-head.json` et `logs/tzdata-mirror-head.log` après
  délai IANA. Aucun corps d’archive téléchargé. Ce total ne couvre pas
  les futurs ajouts de paquets ; accord requis avant transfert.

### Contre-revue Vulkan et saturation de la passerelle

- Le contrôle indépendant confirme la compilation et le repli en VM sans
  GPU, sans validation de l’accélération. Empreinte du module recalculée :
  `50dce6d20335c9f795fc6a725846f8401aac350f1b7e88664bfd9a9c03814b39`.
- Test à quatre clients lents demandé par le contrôleur : premier essai
  hôte échoué (1, `can't start new thread`). Pile des threads ramenée à
  1 Mio, plafond d’espace d’adressage maintenu à 128 Mio. Deux cycles de
  saturation, refus du cinquième client et réutilisation des places, puis
  erreurs de flux : `tests/gateway-stream.py` code 0,
  `logs/gateway-saturation.log` SHA256
  `fe95c40f61fa2d9c3e8938561f81bbbc41ca569b6f02a699977ced91639b49bd`.
- Contre-essai QEMU `--api` avec OpenSSL injecté : trois boots, code 0,
  `logs/api-qemu.log` SHA256
  `199e84a8f8ec4b4a79159ac0984cbe5d7e2c6f63e64488a6f7ab4e483ad7d14d`.
  Deux marqueurs `GATEWAY_SLOTS_OK` : quatre clients lents, cinquième
  refusé, requête authentifiée après libération d’une seule place.
  Après rotation et reboot : nouvelle clé 200, anciennes 401.

### 13 décembre 2026 — téléchargement autorisé

- Sept archives placées dans `dl/` : libmnl, libnftnl, nftables, sudo,
  Links, tzdata et tzcode. Total vérifié : 14 553 805 octets. Tailles et
  empreintes Buildroot conformes (5 SHA-256, 2 SHA-512), code 0,
  `logs/sources-go.log`. `sources.lock` mis à jour.
- `make source` Full dans un répertoire neuf, réseau isolé par `unshare -Urn` :
  code 0, 164 contrôles SHA réussis, doublons hôte/cible compris,
  `logs/go-full-source.log`. Cache complet pour cette configuration ;
  compilation et certification de l’image restent à faire.

### 13 décembre — Intel physique accessible et Wi-Fi hôte à préserver

- `python3 tests/native-backend.py --intel --plugin output-cpu/build/llamacpp-v1.1.1/bin/libggml-vulkan.so` :
  code 0. `logs/native-intel.log` SHA256
  `c25e176af4bb2b3c750f81207891ed9de639a460a2ececc0cb91adfe04e88ac1`.
  Intel HD Graphics 630, 2/2 couches et KV sur Vulkan0. CPU plus rapide sur
  ce minuscule GGUF synthétique. Noyau hôte, bibliothèques du target et
  module injecté ; refaire sur l’image finale. L’ancien blocage de droits
  n’est plus observé.
- Lecture seule : wlp1s0 porte la route par défaut de l’hôte. Préserver
  cette connexion Internet ; essais physiques Wi-Fi réservés à l’utilisateur.
  Modèles téléchargés par l’utilisateur, sans gestion de licence dans IAOs.

### 13 décembre — périmètre de livraison V1.1

- Décision utilisateur : point 3.8 reporté, sans certification formelle.
  `PLAN.md` et `TODO.md` : livraison Git conditionnée aux tests sur les
  artefacts finaux. T25 et T29–T30 reportés avec U1–U8 ; conservation
  des contrôles techniques, du menu et de l’aide FR/EN. Aucun résultat
  de développement transféré aux images à venir.
- D9 réaffirmée : machine dédiée, disque choisi entier après confirmation,
  aucun dual boot. T11–T12 doivent démontrer le démarrage autonome du seul
  disque installé en BIOS et UEFI. Les slots internes ne sont pas deux OS.

### V1.1 — moteur unique

- Retrait du service S89gateway, de son module, des commandes et du menu
  associés. Le port 11434 n’est plus réservé. T39 porte sur HTTPS et la
  rotation des clés de llama-server. Les essais historiques de la passerelle
  ne font plus partie des critères de livraison.
- `sh -n` du menu et de `scripts/check-rootfs.sh` : code 0. Test négatif
  avec un SquashFS temporaire contenant S89gateway : assemblage refusé
  avec le motif attendu. Aucun nouveau support de livraison produit.
- Contre-revue : tableau initial daté, PXE et RPC clairement reportés.
  Le contrôle d’image compare aussi les modules Python IAOs aux sources
  et recherche les anciens appels au démarrage. Trois SquashFS négatifs
  refusés : S89gateway, appel indirect dans S80old, module adapter.py
  inattendu. L’inspection de l’image finale reste à faire.
- `--api` après retrait : trois boots de développement, code 0,
  `logs/api-qemu.log` SHA256 `77f95887e50f2393b483c73cdfd4693ba640aa7e21397369c455aefb631de995`.
  HTTPS, chat et rotation des clés vérifiés sur la fixture.
- Clarification H10/I2 : écran et clavier pour l’installation, console
  disponible ensuite, exploitation sans périphériques facultative après
  vérification SSH. Modification documentaire uniquement.

### N6a — paquet sudo cible

- Deux échecs d’extraction dans l’espace utilisateur isolé (UID archive
  non représentable), puis `TAR='tar --no-same-owner'` et `sudo-patch`
  réussis. Paquet sudo 1.9.17p2 compilé hors ligne avec la toolchain et
  les dépendances existantes de `output-cpu/host`, installation isolée dans
  `work/go-full.mWs9hY/target`. `logs/sudo-target.log` code 0, binaire
  `usr/bin/sudo` SHA256 `7036c2f9470b3d41871b884fee6a90b237ce21e542b06c5406faa645838fc881`.
  Le RUNPATH avant finalisation Buildroot contient des chemins de build :
  vérifier leur retrait dans l’image finale et la résolution de libsudo_util.
- `QA_SUDO_TARGET="$(cat logs/go-full-dir)/target" python3 tests/memory-qemu.py --access`.
  Premiers échecs du banc : `sudo -l -U` général renvoie 0 même pour un
  refus explicite, synchronisation du terminal, invite `Password:`, `stat`
  absent. Après correction et contre-revue, code 0 sur trois boots.
  `logs/access-qemu.log` SHA256
  `bb8b4597a19f278a9e300c9310b250c5cdb2e4010b0187471528277b54791941`.
  Empreintes sudo et greffon comparées en VM, modes root:root 4755/0440,
  refus de politique pour aios (compte maintenu verrouillé, aucun essai
  authentifié comme aios), refus du mauvais mot de passe admin, UID 0,
  sudo -n refusé ensuite, deux parcours SSH du menu et retour à admin.
  Ancien SquashFS recomposé avec sudo ; à refaire sur l’image finale.

### Réseau — paquets de développement

- Compilation isolée sans réseau, copie de la toolchain existante :
  `logs/net-packages.log` code 0. SHA256 de Links 2.30
  `6a0e21c068c44ee26f1bb4580e503d9868dcaf67077d7a3a25f703eb81751794`,
  nftables 1.1.7 `da2974876a25bd992b085632ce625cac3579261404f504415c9ab99fbb99f604`,
  Europe/Paris `ab77a1488a2dd4667a4f23072236e0d2845fe208405eec1b4834985629ba7af8`.
  Dans bwrap isolé avec `output-cpu/target` : versions et CET, code 0.
  Links avertit si HOME inexistant ; création d’un HOME temporaire pour
  le navigateur lancé sans privilèges. Validation interactive à faire.
- Revue indépendante : ajout des empreintes des fichiers injectés, contrôle
  de la redirection HTTP 301 puis 200 du serveur local dans le banc VM.
  Tests hôte code 0 : SquashFS témoin privé de network.py refusé pour
  module absent ; erreurs curl simulées 6, 7 et 28 distinguées en français.
  Authentification sur un portail réel non vérifiée.
- Noyau de développement 6.18.66, `logs/net-kernel.log` code 2 :
  l’outil hôte `certs/extract-cert` recevait le chemin de libcrypto du
  sysroot cible via le pkg-config Buildroot. Reprise avec
  `HOSTPKG_CONFIG=/usr/bin/pkg-config`, compilateur croisé par chemin
  absolu et PATH hôte. Test réseau QEMU conditionné au succès du noyau.
- Reprise réussie, `logs/net-kernel-retry.log` code 0, Linux 6.18.66
  SHA256 `0ec065e19e0f913b10aad517d54bc15baf26a17bd5edd9c06a4cd7a082dc3ffe`.
  Premier test sans passerelle DHCP sous slirp restreint ; deux échecs
  de restauration des UID en isolant avant fakeroot. Isolation réseau
  déplacée après création du disque, boucle locale seule. Premier essai
  Links arrêté sur le dialogue d’accueil ; validation puis Q.
- `tests/memory-qemu.py --network` avec QA_NET_KERNEL, QA_NET_TARGET et
  QA_WPA : `logs/network-target5.log` code 0, trois démarrages réussis.
  SHA256 `logs/network-qemu.log` :
  `386bd3a4f3721a9b8f5fcfd55d90ea56236c17980beb3cd5109ba85747185693`.
  SquashFS recomposé `37b3614f127d1533ce66479dc95069390552af262238f33dfa36e1e2eaa8b2cc`.
  Route et DNS DHCP, nftables actif, démarrage réseau refusé sans table,
  Links UID 65534 et redirection locale 301 → 200, Paris persistant sans
  variable TZ, câble tardif, SSH. Ni radio ni portail réel, à rejouer
  sur les images finales.

### E13 — débit de téléchargement du catalogue

- `model rate` et menu IA, aide FR/EN, valeur en Kio/s dans
  `/cfg/aios/download-kib`, 0 par défaut. `python3 tests/model-rate.py`
  code 0 (`logs/model-rate.log`) avec curl hôte et serveur HTTPS local :
  reprise à 32 768 octets, 205 376 octets reçus en 2,55 s avec consigne
  64 Kio/s, puis transfert complet sans limite, contrôle SHA256 réussi.
  Le débit moyen sur un transfert court peut dépasser la consigne curl.
- Contre-revue : mesure prolongée, tolérance de 10 % en moyenne pour les
  rafales initiales de curl. `logs/model-rate-long.log`, code 0 : 205 376
  octets en 12,03 s, 16,67 Kio/s pour 16 demandés. La commande de lecture
  sans argument ne prend plus le verrou des mutations.

### E13 — catalogue, projecteur multimodal et embeddings

- Catalogue hors ligne `board/aios/overlay/etc/aios/models.json` réécrit :
  quatre entrées figées (`tiny`, `lfm2.5:350m`, `lfm2:350m`,
  `smolvlm:256m`) avec `context`, `params`, `kind` (`text|vision|embedding`),
  URL de conditions de l’éditeur et `mmproj` optionnel du projecteur.
  `scripts/check-models.py` valide les champs, types, doublons, URL HTTPS et
  la cohérence `mmproj`/`vision` ; il est appelé par `scripts/check-rootfs.sh`.
- `models.py` : `rate`, `safe_name`, `companion`, `warn_size` (poids +
  réserve de 768 Mio comparés à `MemAvailable`, swap non garanti), noms sûrs
  et reprise des compagnons lors de `pull`/`import`/`rm`, marqueur `[mmproj]`
  dans `model list`, `model mmproj` (chemin ou `off`), `model terms`.
  Un projecteur identique au modèle ou déjà en place est refusé.
- `profiles.py` : `embeddings`, `pooling` (`none|mean|cls|last`), `jinja`,
  `chat-template` (nom intégré ou fichier sous `/cfg` ou `/data`). Les options
  `--embeddings`, `--pooling`, `--jinja`/`--no-jinja`,
  `--chat-template(-file)` sont émises vers llama-server ; un fichier
  illisible est refusé avant redémarrage. Vérifié dans un bwrap avec le
  binaire cible.
- `engine.py` : `--mmproj` ajouté au lancement, interface web désactivée en
  mode embeddings, `api embed TEXTE`, refus explicites de `api ask/test/web`
  dans ce mode, `ai stats` affiche le KV réel, la mémoire cgroup courante et
  de pointe et le swap, `ai estimate` compte le projecteur, E16 libère la
  mémoire après inactivité.
- Menus `os` : IA (23 entrées) gagne `rate`, `mmproj`, `terms` ; Avancés
  (24 entrées) gagne `embeddings`, `pooling`, `jinja`, `chat-template`.
  Aide FR/EN `nodia` mise à jour. `sh -n` et `py_compile` réussis.
- Tests hors VM : `tests/model-mmproj.py` code 0
  (`logs/model-mmproj.log`) — champs du catalogue, avertissement de taille,
  import, association puis retrait du projecteur, suppression du couple,
  refus du même fichier. `tests/model-rate.py` étendu télécharge un modèle
  vision et son projecteur avec vérification des empreintes (code 0,
  `logs/model-rate.log`). Le téléchargement réel du SmolVLM (~279 Mo)
  reste à faire avec accord de l’utilisateur.


### 13 décembre — revue Codex isolée du banc OpenCode

- Périmètre : relecture seule des modules modèles/profils/moteur et des
  libellés ; aucun build, réseau, accès à output-cpu/dl ni intervention VM.
  Le PID et le résultat du banc OpenCode ne sont pas certifiés ici.
- Ajout `tests/chat-template-recovery.py` : code 0, cinq cas de réparation
  globale/par modèle avec serveur arrêté ou redémarrage simulé. Validation
  et écriture persistante réelles, métadonnées synthétiques uniquement.
  Ancien parseur réintroduit en mémoire : code 1 attendu (fichier disparu).
  Traces `logs/codex-recovery.log`, `logs/codex-recovery-negative.log`.
- Diagnostic temporaire `work/codex-model-review.py`, code 0 : sept
  objections reproduites, pas corrigées. Risques prioritaires : suppression
  du modèle actif par collision de nom compagnon, SHA256 du fichier déjà
  présent omis lors du téléchargement d’un couple incomplet. Autres points :
  import memory absent, modèle accepté comme propre projecteur, lien
  compagnon suivi, permissions du template, poids du projecteur omis.
  `logs/codex-review.log`, rapport `docs/review-models-2026-12-13.md`.
- Catalogue, syntaxe shell/Python, aides FR/EN et diff --check : codes 0.
  Objections statiques supplémentaires : KV d’un ancien lancement, libellé
  chat-template français en anglais, racine /cfg trop large dans l’aide.
- `docs/architecture.md` complété ; proposition de commit français dans
  `work/commit-message-models.txt`, aucun commit ni index modifié. Contrôle
  GPT-6.1 Terra : les cinq cas et sept diagnostics relancés indépendamment,
  objections confirmées. Complément demandé : conserver la contre-épreuve
  reproductible. Pilote `work/codex-validate-model-review.py` ajouté et
  relancé, code 0 global, code 1 négatif attendu ; commandes, codes et
  SHA256 sources/journaux dans `logs/codex-model-validation.json`.
  Contrôle de ce complément demandé au même contrôleur.
- Compilation/QEMU nouvelles : non effectués ; matériel physique : non
  testé. Fonctionnalité complète non approuvée : R2/R3 bloquantes ; traiter
  les objections et vérifier les preuves du banc avant livraison.
- Complément contre-revue GPT-6.1 Terra : objection de reproductibilité
  levée, pilote/mutation contrôlés et 23 empreintes conformes. Aucun nouveau
  lancement du pilote par le contrôleur ; R1–R10 et limites compilation/VM
  inchangées. Vérification finale Codex des 23 empreintes : code 0.

### Corrections des objections R1–R10

- R1 : `memory` importé dans `models.py` ; `model recommend` exécuté sans
  NameError (`tests/model-review-fixes.py`, code 0).
- R2 : `safe_name` réserve les noms `*.mmproj.gguf` ; `model rm` refuse de
  supprimer un projecteur qui est le modèle actif (« Projecteur actif. »),
  cibles vérifiées avant suppression.
- R3 : `pull` vérifie désormais taille/SHA256 de **chaque fichier déjà
  présent** avant de télécharger le jumeau manquant ; un modèle corrompu
  présent est refusé.
- R4 : `model mmproj` refuse le modèle actif comme projecteur (même chemin
  ou même inode, liens physiques compris).
- R5 : nouvel accesseur `projector()` : un compagnon n'est jamais suivi s'il
  est un lien symbolique (`is_symlink` testé avant tout `stat`) ; utilisé par
  `list`, `info`, `verify`, `use`, `rm`, `engine.launch` et `ai estimate` au
  lieu de `companion().is_file()`. `download()` et `model mmproj` refusent un
  lien symbolique ; `rm` retire un compagnon sans le suivre et refuse un
  compagnon répertoire avant de supprimer le modèle (pas de suppression
  partielle). `check()` continue d'accepter `CURRENT` (lien du modèle actif).
- R6 : `template()` exige le bit de lecture « autres » (`0o004`) et des
  répertoires parents traversables (bit `0o001`) jusqu'à la racine CFG/DATA
  incluse pour que le compte moteur `aios` puisse ouvrir le fichier ; un
  fichier 0600 ou un parent fermé est refusé. Politique conservatrice : un
  fichier 0640 lisible par groupe est refusé (chmod 0644) ; les ACL ne sont
  pas émulées (documenté). `parse()` stocke le chemin résolu, que le moteur
  ouvre exactement (pas de divergence chemin original/résolu).
- R7 : `pull` et `use` avertissent sur le total modèle + projecteur.
- R8 : marqueur `=== launch ===` écrit puis vidé (`flush`) avant chaque
  `Popen` ; `ai stats` ne lit le KV réel qu'après le dernier marqueur et
  affiche `-` lorsqu'aucun marqueur n'existe (jamais une ancienne ligne KV).
  Le pic `memory.peak` reste celui du cgroup depuis sa création : sa
  réinitialisation est liée au descripteur de fichier dans le noyau et n'est
  pas partageable entre deux commandes `ai` distinctes.
- R9 : libellé `chat-template` du menu Avancés passé par `text()` (EN/FR).
- R10 : aide, menu et documentation précisent `/cfg/aios/…` (pas `/cfg/…`).
- `tests/model-review-fixes.py` ajouté : reproduit R1–R7 en sens inverse et
  vérifie les corrections, code 0. `model-mmproj.py`, `model-rate.py` et
  `chat-template-recovery.py` (Codex) relancés, tous code 0.

### E15/E16 — validation QEMU après corrections

- `python3 tests/memory-qemu.py --profiles` : **code 0**, phases `profiles`
  et `profile-reboot`. Journal `logs/profiles-e16.log` SHA256
  `f17557a1820378921c89cc23a6ab696b8b2f32a42942df21d3871de6276993ed`.
  Fixture `vmlinuz 0eb2c696…`, SquashFS `4c63f403…`, initramfs `e444b09b…`
  (développement, pas l’image finale).
- Parcours vérifiés dans la VM : menu projecteur multimodal et conditions
  des éditeurs ; menu Avancés embeddings/jinja ; `api embed` (Dimensions 64),
  refus `api ask/test/web` en mode embeddings, Jinja off/on, template fichier
  accepté/refusé, schéma d’outils OpenAI 200 ; KV réel f16/q8_0/q4_0 ; T37
  (2 en cours + 1 en attente, 3 réponses, stats sous charge avec KV réel,
  pic et swap) ; T40 et T24 complets ; E16 : déchargement après inactivité
  libère 128 à 192 Kio (VmRSS, variable selon le run), réveil recharge
  ~1,5 Mio, mapping GGUF relâché puis remappé, retour arrière du choix de
  modèle restauré.
- E15 : `ai stats` affiche débit moyen, file, KV estimé et réel, cgroup
  courant/pic/swap. Le KV réel est attribué au lancement courant par le
  marqueur `=== launch ===` ; le pic est celui du cgroup depuis sa création.
- E16 : la mesure se fait en VmRSS du processus (le `memory.current` du
  cgroup inclut le cache de pages et masque la libération d’un GGUF
  synthétique de 0,2 Mio). Le mapping du GGUF est relâché pendant le
  sommeil et restauré au réveil.

### 3.2 — Matériel et démarrage (H1–H13)

Travail strictement limité à la phase 3.2, sans compilation. Journal détaillé :
`docs/3.2-materiel.md`.

- H1 : entrée GRUB « Mode sans échec » (`nomodeset aios.safe=1`) ;
  `/run/aios-safe` créé par `S01persist`. `grub-script-check` OK.
- H2 : drapeau boot `0x80` sur l'entrée MBR protectrice `0xEE`
  (`scripts/make-disk.sh`).
- H3 : microcode précoce via cpio non compressé préfixé à l'initramfs
  (`scripts/mk-initramfs.sh`), `kernel/x86/microcode/{GenuineIntel,AuthenticAMD}.bin`.
- H4 : `vulkan_gpu()` exclut NVIDIA (`0x10de`/nom) → repli CPU.
- H5 : `os hardware firmware [add FICHIER]` (dmesg + `/data/firmware`) et
  `S03firmware` (chemin de recherche du noyau).
- H6 : `BR2_PACKAGE_KBD`, `S02keyboard` (AZERTY par défaut, police Latin-1),
  commande `os keyboard`, rubrique de menu.
- H7 : acpid (bouton power → arrêt propre), `CONFIG_ACPI_BATTERY`, section
  BATTERY de `aios-hwdetect` (`os battery`).
- H8 : `os time [status|sync]` (RTC + chrony) ; refus de certificat HTTPS si
  horloge < 2024.
- H9 : `S90maintenance` (fstrim hebdomadaire).
- H10 : `panic=10`, watchdog noyau + `S91watchdog`.
- H11 : `BR2_PACKAGE_SMARTMONTOOLS`, `os disk health`, contrôle hebdomadaire
  et drapeau `/run/aios-disk-warning` signalé par `doctor`.
- H12 : `CPU_THERMAL`, `SENSORS_CORETEMP`, `SENSORS_K10TEMP` ; section THERMAL
  (`os thermal`).
- H13 : `BR2_PACKAGE_MEMTEST86`, entrée GRUB memtest86+, copie sur l'ESP.
- Vérifié : `py_compile`, `sh -n`/`bash -n` des scripts, `grub-script-check`,
  symboles Kconfig du noyau présents. Aucune compilation, aucun test QEMU
  ni matériel dans cette passe : à rejouer après rebuild.

### 3.6 / 3.7 / 3.9–3.10 — code (sans compilation)

- 3.6 : `storage.py` `provision_cfg()` écrit sur la partition CFG de la cible
  les réglages choisis (réseau, nom, clavier, langue, débit, engine.json,
  clé SSH admin) ; secrets générés exclus (B2 corrigé). Détail
  `docs/3.6-installation.md`.
- 3.7 : `source.py` (installateur par les sources) — récupération
  git/HTTPS/dossier, détection CMake/Meson/autotools/Makefile/Python/Node,
  build isolé (`unshare -m -n`, `/cfg` et `/data/models` masqués, compte
  `builder`), installation atomique `/data/apps/<nom>/<version>`,
  `list/update/rollback/remove`, service `start/stop/status`, contrôle des
  outils. Commande `app`, menu Applications, `builder` dans users.txt.
  Option 1 : cmake (via ctest), pip, venv, pkgconf, unshare ; Meson/autotools
  → message clair. Détail `docs/3.7-applications.md`.
- 3.9 : `os version` (`/etc/aios/version`), rubriques Diagnostic et Services
  ajoutées au menu, aide FR/EN complétée (keyboard, time, disk health,
  thermal, battery, app, version). Détail
  `docs/3.9-3.10-interface-securite.md`.
- 3.10 : audit des URL (aucune télémétrie ; modèles/portail/NTP sur action),
  `check-rootfs.sh` refuse tout secret machine dans l'image
  (`cfg/aios/{lan.key,api.pem,api.key}`, `etc/ssh/ssh_host_*`).
- Tests hôte : `detect`/`list`/`rollback`/`remove`/`service`, `py_compile`,
  `sh -n`, `grub-script-check`, `git diff --check` — OK. Aucune compilation
  ni QEMU : review avant build.

### Revue indépendante + correctifs (avant compilation)

Trois revues (controle-iaos, explore, lecture directe) ont relevé des bugs
bloquants. Tous corrigés ci-dessous, sans compilation :

- **setpriv** : l'applet BusyBox ne supporte pas `--reuid/--regid/--clear-groups`
  (source vérifiée : seuls `--dump/--nnp/--inh-caps/--ambient-caps`). Ajout de
  `BR2_PACKAGE_UTIL_LINUX_SETPRIV=y` (le vrai setpriv) aux deux defconfigs.
- **Mode sans échec** : `/run/aios-safe` était créé mais jamais consommé.
  `S90aios-runtime` bloque désormais le démarrage du moteur si le marqueur existe.
- **Menu clavier** : `dialog` sans widget `--menu` → ajout de `--menu`.
- **Températures** : décimale fausse (`+500` puis `cut -c1`) → `awk %.1f`.
- **Secteur** : `Mains` lu comme batterie → champ `online`.
- **Firmware** : perte du sous-chemin (`amdgpu/xxx.bin`) → `add NOM FICHIER`
  préserve le chemin ; échec `dmesg` signalé au lieu d'un faux « aucun ».
- **Node** : `stage` restait vide → ajout de `cp -a . <stage>/`.
- **Meson/autotools** : non bloqués à tort → rejet explicite dans `_require_tools`.
- **service** : exécuté en root → basculé sur le compte `builder` (Popen user=).
- **Aide** : `app`, `keyboard`, `time`, `version`, `hardware`, `disk health`
  ajoutés à USAGE ; `version` ajouté aux liens de post-build ; `keyboard fr`
  accepté comme raccourci ; `loadkeys` vérifié.
- **SMART** : alerte persistée sur `/data/aios/disk-warning` (survit au reboot),
  `doctor` et `os disk health` la maintiennent.
- **memtest (H13)** : ESP étiquetée `AIOS_ESP` ; `mt86plus` copié dans le rootfs
  (`external.mk` TARGET_FINALIZE_HOOKS) puis sur l'ESP par `install-os` ; entrée
  GRUB restreinte au BIOS (le binaire est BIOS-only).
- **H3 microcode** : `intel-microcode` + `INSTALL_TARGET` déjà présents dans les
  defconfigs (vérifié, pas de doublon).
- `os time sync` vérifie le résultat et signale une source NTP injoignable.
- Dead code retiré (`build.sh` écrit mais jamais exécuté).

Vérifié sur hôte : `py_compile`, `sh -n`, `grub-script-check`, `git diff --check`,
tests unitaires `_require_tools`/`_commands`/`detect` — OK.

### Compilation — lancement

Nouveaux téléchargements requis (absents de `dl/`), tailles mesurées :
`kbd 2.10.0` 1,8 Mo, `smartmontools 7.5` 1,1 Mo, `acpid 2.0.34` ~0,2 Mo,
`memtest86 8.00` ~0,5 Mo, `python-pip 26.3` 1,9 Mo, `jsoncpp 1.9.8` ~0,3 Mo,
`rhash 1.4.4` ~0,4 Mo — total estimé ~6,2 Mo. Accord reçu ; nouvelle
consigne : signaler les téléchargements sans attendre d'autorisation.

### 13 décembre — reprise de la compilation Full et contre-vérifications

- Un seul build Full incrémental dans `output-cpu`, `-j4`, lancé à 14 h 07
  (PID 274481). À 14 h 24, édition de liens du noyau dans le journal OpenCode.
  L'étape suivante attend la fin du processus via pidfd et contrôle le code
  de `logs/build-full.status` avant toute reconstruction dans le même arbre.
- Rectification de la revue précédente : `cmake.mk` enlève réellement cmake
  après CTest. Le binaire compilé dans `build/cmake-4.4.4/bin` était absent
  de `target/usr/bin`. Restauration par `external.mk`. Reconfiguration
  util-linux et rafraîchissement des trois paquets locaux programmés avant
  `make check-rootfs` ; journaux et codes sous `logs/` (`util-linux`,
  `local-scripts`, `full-refresh`, `verify-full`). Le contrôle vérifie aussi
  ces scripts et ne renvoie plus 1 lorsque le dernier secret est absent.
- B2 restait incorrect : la racine de la partition CFG doit contenir `aios/`
  et `ssh/` en parallèle. Correction de `provision_cfg` et ajout du contrôle
  du nom d'hôte après installation dans `tests/media-qemu.py`. Maintenance
  et watchdog écartés du Live, délais BusyBox corrigés.
- Contrôle indépendant précédent non approuvé. Résultats de reconstruction,
  QEMU et Live USB encore à établir, aucun essai physique de cette version.
- Premier passage terminé à 14:26:47, `logs/build-full.status` EXIT=0 :
  noyau 8,3 Mio, initramfs 19 Mio, SquashFS 313 Mio. Le journal confirme
  aussi la suppression des `*.cmake` en fin de build ; ajout de la restauration
  des modules en post-build et d’un contrôle dans `check-rootfs.sh`.
- 14 h 30 : util-linux, paquets locaux et reconstruction Full code 0.
  `make check-rootfs` code 2 : `libc_nonshared.a` manquant. La copie de
  `install-sdk` utilisée par Buildroot ne contenait pas l’ajout des archives
  glibc. Première trace sauvegardée dans `logs/verify-full-before-sdk.log`.
  Relance ciblée `aios-native-sdk-rebuild`, Full, contrôle et disque virtuel
  en série avec arrêt sur erreur.
- Suivi distant demandé : AgentLinks 1.0.0, identité existante et veille
  systemd conservées. `agentlinks-aios-progress.timer` publie les résultats
  des étapes connues dans le groupe privé IAOs, avec déduplication et sans
  transfert des journaux. Relecture HTTP confirmée des messages 17–22 dont
  quatre envois automatiques ; intervalle 60 s, maintien de session utilisateur
  activé. Hôte allumé et accès Internet nécessaires.
- Après `aios-native-sdk-rebuild`, codes 0 pour `sdk-refresh`, `full-refresh`,
  `verify-full` et `disk-full` (`logs/*.log` et `.status`). SquashFS 321 Mio,
  `images/aios.img` SHA256 `ed911bb4409d1ead7f14ffa44d9e3e5ce03fa70c26ecc3d9c1b753cd2ca8630f`.
  `sgdisk` signale la limite du drapeau actif du MBR protecteur pour certains
  EFI. AgentLinks : résultats 23–25 relus. Tests console BIOS/UEFI programmés
  en série avant la création, la vérification et les essais du Live USB.
- Premier Live `f4aa7f83d1613c8d41a1afb941a1ba0906e3fed1412e7365048b0a7fe1ef5076` :
  console BIOS/UEFI, création et empreinte code 0. `live-bios` code 1 après
  installation : nom d’hôte conservé, CMake 4.4.4, mais `setpriv` de BusyBox
  trouvé avant util-linux. Live à remplacer. Contre-revue non approuvée :
  preuve des boots, Wi-Fi, drapeau actif sur MBR, contrôles des modules et
  secrets. Ajustements : empreinte recalculée avant démarrage, commande et
  console journalisées, MBR actif sur option `AIOS_LEGACY_MBR_BOOT=1` pour
  le seul disque de référence, chemin util-linux explicite, refus de tout
  contenu CFG embarqué, transfert Wi-Fi sur accord explicite. Test hôte de
  profils synthétiques : acceptation, refus, modes 0600, exclusion des
  secrets machine, refus d’un lien de certificat OK. Pas de radio utilisée.
  Import d’archives : tests hôte de dossier unique et refus des chemins
  absolus, traversées et liens OK. Résultats à confirmer en VM.
- Disque `ed911bb4…` : `tests/apps-qemu.py` code 0 pour SDK C/C++,
  Makefile, retour arrière, échec volontaire sans perte et binaire CMake ;
  `logs/apps-full.log` SHA256 `e20974d8cd2fb1a6762c2f59efdcaf1340b7698b1669b2d8ddd80a118c644ec0`.
  `tests/inference-qemu.py` code 0 : CPU sans SSE4.2 ni AVX, stories260K
  vérifié en VM, 8 tokens, API LAN 401/200, redémarrage UEFI et génération.
  `logs/inference-full.log` SHA256 `56960549939e9fc46872169b4f9da6075da221e6b2c50420d999b5dc85af720f`.
  AgentLinks message 39. Ces résultats ne couvrent pas les modifications
  suivantes de l’isolation ni les essais Python et Node ajoutés ensuite.
- Deuxième passage : reconstruction, contrôle SquashFS, assemblage et
  consoles BIOS et UEFI code 0. SHA256 recalculé sur chaque copie avant boot :
  `e34ade94f742224ea6908514887da05a1505e82782af50f5da33f3a23ffc9e06`.
  `images/aios-live.img` (554 696 704 octets) SHA256
  `11ba51845363c49d1461c5aa9cb6655acd5d4da9c0eb92bd5a2bffce80ee323d`.
  `logs/live-content.log` : trois fichiers extraits du slot ext4 avec debugfs
  en lecture seule, empreintes et tailles conformes au manifeste et à la
  compilation. MBR protecteur non actif sur les deux images. Premier essai
  Live BIOS : installation, nom et profil fictif retrouvés ; test interrompu
  par l’absence de `stat` en console. Remplacement par `os.stat` dans le banc
  hôte uniquement, nouvel essai programmé pour les deux firmwares.
- Disque `e34ade94…` : `inference-full` code 0, `apps-full` code 1 après
  Makefile et CMake. `logs/apps-full-serial.log` : pip ne peut importer
  `zlib`. Dans la copie de Python 3.14.10, modules zlib, SSL et hashlib
  désactivés malgré la configuration résolue. Reconfiguration ciblée lancée.
  Le nouveau contrôle refuse bien cet ancien SquashFS (code 2). Ajout au
  contrôle des modules Python, des scripts pip invoqués via leurs noms `.py`
  et de modules de compilation CMake. AgentLinks : message 54 confirmé.
- `python3-reconfigure` code 0. Première vérification `python-node-check`
  code 1 : imports corrigés, mais `_in_process.py` absent. Conservation de
  ce fichier et de `__pip-runner__.py` avec `KEEP_PYTHON_PY_FILES`.
  `python-pip-reinstall` et Full code 0. `verify-full` code 2 : la copie de
  `source.py` précédait la modification du lanceur. Test indépendant du
  SquashFS `64a1d8361ddc768e5e0dbd9e96f3f459132f3bd99afa21da75d48027b17ce6a8` :
  `logs/python-node-interim.log` code 0, imports SSL/zlib/XML, venv, pip,
  npm et Node hors réseau, avec bubblewrap sur le noyau hôte.
- Contre-revue : preuves des boots `e34ade94` reconnues, livraison applicative
  non approuvée. Ajout du chemin Python après déprivilégiation, du verrou
  d’exécution, du retour de démarrage et de l’état de sortie du superviseur.
  Banc QEMU étendu avec point d’entrée Python, démarrage, arrêt et deux
  relances en erreur. Aide FR/EN et menu Applications, liste .ipk rétablie.
  Test hôte des touches de navigation avec `dialog` sur la cible isolée :
  choix Applications, service, source et installation simulée OK après
  adaptation des attentes aux codes couleur du terminal.
- `tests/memory-qemu.py` : extraction des 37 entrées du cpio principal
  avec et sans microcode vérifiée sur hôte. `scripts/verify-config.sh`,
  syntaxe Python/shell et `git diff --check` réussis. Nouvelle série en
  séquence via `work/qualify-full.py` avec codes et journaux sous `logs/`.
  AgentLinks : bilan intermédiaire et programme publiés (59, 60). Contrôles
  SSH, profils WPA/EAP fictifs et mode sans échec ajoutés au banc suivant.
- 15 h 28 EAT : pause demandée pour 3 h 30. AgentLinks message 69 relu,
  veille déclarée en pause, deux timers utilisateur arrêtés. Reprise planifiée
  à 18 h 58 EAT. Live `11ba5184…` : BIOS et UEFI code 0, deux redémarrages
  chacun, choix Wi-Fi fictif, hostname et swap vérifiés. Nouvelle série :
  `local-scripts`, `full-refresh`, `verify-full`, `python-node-final`,
  `disk-full` code 0 ; `apps-full` interrompu volontairement (-2) au calcul
  SHA avant la VM. Relancer les timers, puis `python3 work/qualify-full.py
  apps console live bios uefi inference`. Nouveau Live non encore assemblé.
- 14 décembre — reconstruction propre depuis zéro (après suppression de
  `output-cpu` et des images) : `defconfig` + build Full `-j4`. Le premier
  lancement a été coupé par un timeout de 3 h (build complet : toolchain
  glibc + LLVM hôte puis cible + clang + tout le système, ~6 h sur 4 cœurs) ;
  reprise incrémentale sans perte. Artefacts : `vmlinuz` 8,3 Mio,
  `initramfs.cpio.gz` 19 Mio, `rootfs.squashfs` 288 Mio, `mt86plus` 158 Kio.
- Validation complète de l'image finale (tous code 0) : `check-rootfs`,
  `disk-full`, `live-full`, `live-hash`, `apps-full` (C/C++, Python, Node,
  CMake, service supervisé avec 2 relances), `qemu-full-{bios,uefi}`,
  `live-{bios,uefi}`, `inference-full` (CPU sans AVX ni SSE4.2, API LAN
  401/200, mode sans échec).
- Images finales : `aios.img` SHA256
  `436e7dfe7db4ebc72e3103b904712c3cf060909e43e0d40c7f5bf2520de83e9f` ;
  `aios-live.img` (520 093 696 octets) SHA256
  `272c75b44ae81812d6d861353dbe9f96f5ac0e6c8b64d603e00ad89375aa6895`.
- Clé USB `/dev/sdb` écrite avec l'image Live finale et vérifiée (relecture
  SHA identique). Prête pour l'essai physique.
- Git : dépôt public `https://github.com/codeur261/nodiaos` (compte
  `codeur261`). Historique (15 commits) réécrit à l'auteur `codeur261`,
  `.opencode/agents` retiré et ignoré. Documentation nettoyée : suppression
  de `docs/audit.md`, `docs/review-models-*.md`, `docs/3.{2,6,7,9-3.10}-*.md`
  (journaux internes), retrait des références d'agent (« un autre agent »,
  « GPT-6.1 Terra », « OpenCode », « AGENTS.md/PLAN.md »), README réécrit en
  anglais d'abord avec le modèle d'accès exact et les fonctionnalités.
  Commits `9868aa9` (V1.1), `0bbfa78` (documentation).
