# Audit initial IAOs V1 — 12 décembre 2026

Point de départ Git : `903ac09`. Audit du code et des artefacts locaux ;
aucune nouvelle compilation, aucun téléchargement, aucun lancement de VM.
Les preuves QEMU antérieures restent dans [validation.md](validation.md).

## Bloquants, dans l’ordre de résolution

1. **Disques et déploiement (I2–I5, M1–M4, U1–U4).** Le Live monte CFG et
   DATA en tmpfs. L’installateur écrit des slots, mais ne déploie pas encore
   les réglages initiaux. `storage.py` refusera aussi tout disque dès
   qu’un swap existe, même quand ce swap est sur un autre disque. Il
   contrôle `diskseq` et les PARTUUID, mais réouvre les chemins des
   partitions après contrôle ; couvrir les changements d’identité et
   dépendances actives de bout en bout. La validation A/B et la résistance
   aux coupures ne sont pas démontrées. Un slot sans signature utilise
   encore son propre manifeste pour le rollback : définir la confiance
   du slot livré et rejeter un slot de mise à jour ayant perdu sa signature.
2. **Moteur et protection mémoire (E1–E12, M5–M7).** Mesa ANV/RADV, leurs
   ICD et le loader sont dans le SquashFS existant. **`libggml-vulkan` est
   absent.** L’échec précédent concernait SPIRV-Headers. La dépendance
   cible est déclarée et en cache ; sa correction doit passer un vrai
   build. `make check-rootfs` rejette cet ancien SquashFS (code 2).
   Le code actuel n’a ni superviseur ni profil KV/contexte par modèle ;
   le repli à l’échec du démarrage interactif ne couvre pas le boot ni un
   plantage ultérieur. Les changements de swap, `mmap` et du menu ne sont
   pas testés sur des images mises à jour.
3. **Applications et réseau (C1–C11, N1–N10).** Réutiliser le SDK déjà
   présent ; prouver compilation, édition de liens et exécution en natif.
   L’installateur de sources n’existe pas. La délégation du build à un
   compte non privilégié ne suffira pas : isoler aussi réseau, données et
   secrets. Le Wi-Fi est actuellement limité à un profil personnel et
   WPA3/EAP ne sont pas sélectionnés. Retester pile réseau et persistance.
4. **Certification (S1–S6, T1–T40, L1–L4).** L’identité des artefacts doit
   apparaître dans les journaux. Le disque de référence et les supports
   ne sont pas présents dans `images/`. Le couple configuration actuelle /
   SquashFS antérieur ne constitue pas une livraison.

## A1 — Commandes et menus

Inventaire des réponses implémentées, sans les assimiler à des tests.
Entrées : `board/aios/overlay/usr/bin/nodia`, `usr/lib/nodia/main.py`
dans l’overlay et `package/aios-installer/files/aios-setup`.

| Entrée | Réalité et limites |
|---|---|
| `os`, `menu`, `config`, `accueil`, `aide`/`help`, `status`, `doctor`, `lang` | Menu et aide FR/EN réels ; tableau de bord, état et diagnostic. `doctor` vérifie surtout la présence. Le dialogue `report` peut masquer l’échec de la commande affichée. Langue persistante côté console. |
| `hardware`, `cpu`, `gpu`, `ram`, `disk`, `usb`, `monitor` | Rapports noyau, stockage, montage USB en lecture seule pour ext4/FAT et suivi basique. `gpu` sait afficher `vulkaninfo`, sans prouver l’inférence. `ram swap` et menu swap codés, non testés. |
| `ai`, `chat`, `engine`, `model` | Pilotage et inférence llama.cpp ; catalogue, vérification, import, choix persistant. Contexte fixe réglable, threads et mémoire. Pas de réglages KV, de profil par modèle ni d’estimation intégrée. Essais CPU historiques avec stories260K ; LFM n’est pas un critère de validation général. |
| `api` | Activation LAN explicite, clé, retour local, liste et appel. 401/200 via `/completion` sur ancienne image ; aucun résultat équivalent pour chat OpenAI, navigateur ou passerelle Ollama. |
| `net`, `wifi`, `sshctl` | DHCP Ethernet et SSH par clé démontrés sur anciennes images. IP fixe, renouvellement, import de clés et Wi-Fi à retester. Le menu réseau est un rapport, sans réglages interactifs. |
| `services`, `logs`, `os reboot`, `os off` | Contrôles réels pour SSH et IA ; journaux locaux. Aucun superviseur démontré. |
| `dev`, `pkg`, menu « Applications installées » | Détection d’outils, création de squelettes, opkg pour `.ipk` et listes. Pas de dépôt configuré ni de parcours téléchargement → compilation → installation depuis Git, archive ou USB. |
| `install-os`, `update` | Installation destructrice à confirmation, validée sur anciennes images jetables ; versions actuelles non testées. `update` est codé, sans preuve A/B de bout en bout. |

## A2–A5 — Noyau, firmwares et démarrage

- Linux 6.18.66, configuration résolue :
  `output-cpu/build/linux-6.18.66/.config`. SATA AHCI, ATA PIIX/PATA AMD,
  NVMe, USB stockage/UAS intégrés ; MMC/eMMC non activé. i915/amdgpu en
  modules ; options SI/CIK disponibles mais pas de résultat sur ces GPU.
  Cgroups mémoire, swap et thermique activés ; zram en module ; symbole
  watchdog activé mais cœur watchdog et watchdog logiciel désactivés.
- E1000E, TIGON3, R8169, IWLWIFI, ath9k/ath9k_htc/ath10k, brcmfmac,
  rtw88 PCI sont sélectionnés. RTW89, RTL8XXXU et MT7921 PCIe/USB ne sont
  pas activés. Le profil contient des firmwares Intel anciens, 9xxx et
  `so-a0-jf-b0` ; les sélections Buildroot 22000/22260/6E pour les familles
  AX201/AX200/AX210-AX211, MT7921/MT7922 et rtw89 sont à confronter aux
  noms demandés par les modules (y compris les `.pnvm`) et aux cartes
  réelles. Aucun test Wi-Fi physique. EAP et WPA3 désactivés dans
  `output-cpu/.config`.
- Microcode Intel et AMD sur le système cible, mais aucune entrée de
  microcode dans l’archive de démarrage examinée (`logs/audit-initramfs.list`).
  `scripts/mk-initramfs.sh` ne construit pas d’archive CPIO précoce.
- Mesa 26.2.8 propose `intel_hasvk` dans `meson.options`. La recette
  Buildroot active `intel`, pas `intel_hasvk`. Tester la prise en charge
  par identifiant GPU et les exigences de ggml avant de promettre une
  accélération aux générations anciennes. L’hôte expose un render node i915
  pour `8086:5912` ; il n’y a pas de `/dev/kvm`. Aucun essai Vulkan IAOs lancé ici.

## A6 — Options d’inférence et limites

Code de llama.cpp v1.1.1 (`common/arg.cpp`,
`tools/server/server-context.cpp`), pas un test d’inférence :

- `--ctx-size`, `--parallel`, `--kv-unified-per-slot`, `--cache-type-k`,
  `--cache-type-v`, `--flash-attn`, `--[no-]kv-offload`, `--[no-]context-shift`
  et `--slot-save-path` existent. Le serveur borne le contexte du slot
  par le contexte d’entraînement dans `n_ctx_slot()` ; ne pas promettre de
  l’étendre via RoPE/YaRN sans vérifier le comportement effectif.
- `--fit`, `--fit-print`, `--fit-target` et `--fit-ctx` existent ; leur
  prise en compte de la limite de cgroup n’est pas démontrée. Modéliser
  RAM, VRAM, contexte total et par requête, K et V, mémoire de calcul et
  réserve système. Distinguer contexte utilisé et tokens à générer.
- `--models-dir`, `--models-preset`, `--models-max`, `--webui`,
  `--sleep-idle-seconds`, `--ssl-key-file` et `--ssl-cert-file` existent
  dans le code ; la présence du parseur ne valide ni les fonctions ni
  leur activation dans la V1. Interface web et HTTPS demandent un test.

## A7–A9 — SDK, outils, cache

- **Rectification :** `stdio.h`, `crt1.o` et `libc.so` manquent dans
  `/usr`, mais existent dans `/opt/aios-sdk/sysroot` du SquashFS. Les
  wrappers de `package/aios-native-sdk/files/driver` pointent sur ce
  sysroot. `du -sh` donne 413 Mio alloués au SDK dans l’arbre cible
  décompressé (pas sa contribution à la taille compressée). Il reste à
  tester `cc`/`c++` avec la libc, libstdc++, puis les bibliothèques de
  projets ; `install-sdk` ne copie qu’une sélection des bibliothèques.
- Buildroot fournit des recettes **cibles** CMake, pkgconf, python-pip,
  nftables, wireless-regdb, kbd, efibootmgr, smartmontools, lynx/links et
  avahi. Ninja, Meson, autoconf et automake sont disponibles en recettes
  **hôte** seulement dans cet arbre : prévoir leur portage cible. La
  recette `memtest86` existe ; son intégration au menu BIOS/UEFI reste à
  étudier. `pip`, `venv`, la disponibilité des dépendances et le parcours
  et les tests entièrement depuis le menu Applications restent à réaliser.
- Hôte : `/usr/bin/glslc` (shaderc 2023.8-1build1), `sgdisk`, `mcopy`,
  `mkfs.ext4`, `mkfs.vfat`, `sfdisk`, `cpio`, `unsquashfs`, QEMU, OVMF et
  Python pexpect 4.9.0 présents. Genimage et GRUB sont dans
  `output-cpu/host`. Les scripts d’assemblage actuels exigent aussi `sudo`
  pour loop/mount et utilisent le GRUB hôte.
- `make source` sur `output-cpu/.config`, namespace réseau isolé, archive
  cache `dl/` et répertoire `BUILD_DIR` neuf pour ne pas réutiliser de
  stamps : **sortie 0**, 155 lignes de contrôle de hachage (dont doublons
  hôte/cible), aucun transfert. Sources Mesa 26.2.8, SPIRV-Headers
  1.4.357.0, Linux 6.18.66, firmwares et Node inclus. Journal
  `logs/audit-source.log`. **0 octet manquant pour ce profil** ; la liste
  et la taille des archives supplémentaires ne seront mesurables
  qu’après résolution de la configuration V1 et des nouvelles recettes.

## A10 — Assemblage sans montage : option retenue pour le prototype

Réutiliser GRUB Buildroot (`output-cpu/images/grub.img`,
`efi-part/`), mtools pour fabriquer l’ESP sans montage, `mkfs.ext4 -d`
pour les slots et genimage pour assembler le GPT. Examiner le placement
BIOS Boot avec le GRUB Buildroot et les exemples `buildroot/board/pc/` :
la recette BIOS fournie est MBR, elle ne prouve pas la chaîne GPT
d’IAOs. Critère I1 : boot BIOS et UEFI des trois supports, sans loop,
sudo ni montage sur l’hôte durant leur fabrication. Pas de prototype
annoncé à ce jalon.

## Revue indépendante et état

GPT-6.1 Terra a demandé des corrections sur la provenance des artefacts,
la reproductibilité, la protection des disques, la confiance A/B, les
limites KV et l’isolation de la compilation de sources. Les critères sont
intégrés dans `PLAN.md`. Le risque reste ouvert jusqu’aux essais prévus.

| Périmètre | Implémenté | Compilé | QEMU | Physique |
|---|---|---|---|---|
| CPU, LAN, installateurs | Oui, changements en attente de tests | Artefacts antérieurs | Anciennes images uniquement | Non |
| Vulkan IA | Partiel | Mesa et loader ; backend ggml absent | Non | Non |
| Swap configurable, A/B | Partiel | Non vérifié sur artefact à jour | Non | Non |
| SDK natif / installateur de sources | SDK partiel ; installateur absent | SDK présent | Non | Non |
| KV/contexte par modèle | Contexte global uniquement | Aucun nouvel artefact | Non | Non |
