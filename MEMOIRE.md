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
