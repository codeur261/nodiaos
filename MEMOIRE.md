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
