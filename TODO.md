# IAOs — suivi de la V1.1

Ordre de travail : [PLAN.md](PLAN.md#ordre-dexécution-et-points-de-contrôle).
La livraison sur Git dépend des tests réussis sur les images finales.
Une case de développement cochée ne suffit pas.

**Machine dédiée, sans dual boot.** IAOs occupe tout le disque sélectionné
après confirmation et doit démarrer seul, sans clé USB ni système hôte.
Les deux installateurs nécessitent un écran et un clavier. La console locale
reste disponible après installation. On peut débrancher l’écran et le clavier
une fois le réseau configuré et l’accès SSH vérifié.

**Moteur unique :** llama.cpp, API compatible OpenAI de `llama-server`
et interface web. Aucun autre service d’inférence requis.

| Jalon | État | Preuve / critère suivant |
|---|---|---|
| 3.0 Cadre | Fait | Git `903ac09` et revue du plan |
| 3.1 Audit hors ligne | Fait | `93c85fd` (note interne archivée) |
| 3.3 Mémoire et swap | Tests de développement réussis | [Détail ci-dessous](#33--mémoire-et-swap) |
| 3.4 Moteur IA, KV, contexte, API | Validé QEMU | `inference-full` code 0 sur image finale : CPU sans AVX, API LAN 401/200, mode sans échec |
| 3.5 Réseau, Wi-Fi, SSH | QEMU validé | pare-feu, Wi-Fi, SSH par clé, sudo validés sous QEMU ; radio physique à l’utilisateur |
| 3.2 Matériel et démarrage | QEMU + retour utilisateur | consoles BIOS/UEFI et mode sans échec sur `436e7dfe…` ; démarrage/fonctionnement signalé sur Surface Tab (rapport utilisateur), matrice matérielle complète à compléter |
| 3.6 Installation Live et par IP | QEMU validé (BIOS + UEFI) | `live-{bios,uefi}` code 0 sur image finale : installation, redémarrage, hostname, Wi-Fi |
| 3.7 SDK et installateur automatique de sources | QEMU validé | C/C++, Python, Node, CMake et service supervisé (2 relances) passés sur image finale |
| 3.8 Mise à jour et récupération | Reporté après la V1.1 | U1–U8 hors livraison |
| 3.9–3.10 Menu, documentation, confidentialité | QEMU validé | parcours `os`, aide FR/EN et absence de secrets vérifiés sur image finale |
| 3.11 Gel et sources | Partiel | Refaire au gel (double build propre + hash). |
| Tests et livraison Git | Partiel | Dépôt public `codeur261/nodiaos` ; reste : double build propre comparé et contrôle indépendant |
| Installation physique | Testé (rapport utilisateur) | Image V1.1.1 `41901c95…` écrite/vérifiée sur `/dev/sdb` ; démarrage/fonctionnement signalé sur Surface Tab (rapport utilisateur), détails non journalisés |

## 3.3 — Mémoire et swap

Essais de développement : `python3 tests/memory-qemu.py`, traces locales
`logs/memory-result.log` et `logs/memory-qemu.log`. Noyau et SquashFS antérieurs,
initramfs de test incorporant les scripts actuels, disques virtuels temporaires.

- [x] M1 : swap DATA de 16 Gio, permissions 0600 ; aucun swap Live.
- [x] M2 : menu interactif → 2 Gio / 35 appliqués au redémarrage ; refus des tailles 0 et 256 Gio sur la cible de test. Échecs d’allocation et de formatage injectés, puis coupure de la VM avant formatage : ancien swap retrouvé actif au redémarrage.
- [x] M3 : seuil de 24 Gio pour la liste des cibles ; 23 Gio exclu.
- [x] M4 : disque vierge indépendant proposé malgré le swap DATA, puis exclu lorsqu’il porte du swap actif.
- [x] M5 : OOM forcé de `llama-server` après génération, même session SSH toujours utilisable. Test séparé : 160 Mio alloués avec swap sous limite RAM 128 Mio, puis arrêt groupé sans swap et reconnexion SSH.
- [x] M6 : présence effective du GGUF dans les mappings du serveur CPU.
- [x] M7 : zram complémentaire actif après demande, priorité 100.
- [x] M8 : bibliothèque ext4 secondaire remontée en lecture seule ; génération avec un GGUF synthétique avant et après redémarrage, puis démontage. Substitution simulée de la partition pendant le montage refusée.
- [x] Contre-revue des trois objections : levées sur ces scénarios de développement. Preuve SSH sans écho : shell distant `aios`, PID 289 avant/après, code 0.
- [ ] Refaire sur les images finales, dont installation réelle dans QEMU et saturation du moteur lui-même.

## 3.4 — Moteur et paramètres

- [x] T35 (développement) : estimation du KV, plafond GGUF à 2 048 tokens, demande à 4 096 refusée.
- [x] T36 (CPU, modèle de test) : 1 024 tokens par requête × 2, génération avec K/V f16, q8_0 et q4_0, refus du cache V quantifié sans Flash Attention.
- [x] T38 (développement) : si Vulkan forcé est indisponible, retour aux paramètres CPU et nouvelle génération ; profil relu après reboot, puis réinitialisé.
- [x] Menu IA avancé : réglage du parallélisme. T37 : deux requêtes en cours et une en attente, trois réponses de 128 tokens, top-k 17.
- [x] E16 (développement) : état de veille après inactivité et nouvelle génération après réveil. Mesure de la mémoire libérée encore à faire.
- [x] E15 : statistiques débit/file/KV estimé et réel, cgroup pic/swap affichés ; banc QEMU `--profiles` code 0 (KV f16/q8_0/q4_0, T37, E16 VmRSS 192 Kio libérés).
- [x] E13 catalogue et vision (hors VM) : `models.json` validé par `scripts/check-models.py`, avertissement de taille, `model mmproj` associé/retiré, `model terms`, `tests/model-mmproj.py` code 0.
- [x] E13 embeddings (hors VM) : `ai set embeddings|pooling`, `api embed`, refus des parcours texte en mode embeddings ; options llama-server vérifiées avec le binaire cible.
- [x] T24 sur CPU : deux relances (3 et 10 s) avec génération après chacune, arrêt au troisième échec et annulation manuelle. Après OOM, maintien du shell SSH admin PID 302, aucune relance.
- [x] T40 sur CPU : menu Optimiser, mesures llama-bench, profil écrit puis cache réutilisé au lancement.
- [x] E1 développement : compilation isolée `ggml-vulkan`, résolution dynamique du module dans l’espace utilisateur cible et benchmark CPU sans périphérique de rendu.
- [x] Intel HD 630 physique, noyau hôte : benchmark CPU/Vulkan sur GGUF synthétique avec les bibliothèques IAOs et le module injecté. Deux couches sur deux et cache KV sur GPU.
- [ ] E1–E3 : intégrer le backend au SquashFS final, vérifier la sélection automatique et le repli avec l’image identifiée.
- [x] T24 complément : diagnostic du superviseur et récupération après échec de la première relance.
- [x] E14 partiel : menu HTTPS, contrôle du certificat, deux clés, réponses OpenAI, révocation individuelle puis rotation ; les deux anciennes clés reçoivent 401 après redémarrage.
- [x] E14 développement : chat web bilingue et endpoint OpenAI testés séparément (Firefox isolé puis moteur QEMU). Exemples dans [installation](docs/installation.md#discussion-et-clients-openai).
- [ ] Compléter E4–E16 du [plan](PLAN.md), dont les profils GPU, les modèles multimodaux et les clients externes sur image finale.

## 3.5 — Accès et réseau

- [x] QEMU de développement : import de clé et mot de passe masqué dans le menu FR ; vérification yescrypt avec libcrypt après redémarrage ; refus SSH de root, aios, ancienne clé et accès sans clé.
- [x] Menu EN : blocage des nouvelles connexions, maintien de la session existante et désactivation persistante. Refus du changement de mot de passe sur pseudo-terminal root.
- [x] N6a développement : sudo cible, mauvais mot de passe refusé, élévation sans cache, `sudo os` et parcours interactif par SSH, retour à `admin`. Politique refusant `aios` vérifiée.
- [ ] N6a : répéter sur l’image finale, étendre aux coupures et aux erreurs de restauration.
- [x] Développement : menu réseau FR, IP fixe avec DNS et route, nom d’hôte persistants puis retour au DHCP et SSH. Essai `--network` en réseau isolé.
- [x] wpa_supplicant 2.12 recompilé avec EAP et WPA3. Lecture des profils ouvert caché, personnel SAE/WPA2, PEAP, TTLS, TLS par le binaire cible en VM, sans radio.
- [x] Restauration de l’IP fixe héritée après erreur de route ; secours DHCP si JSON invalide et réenregistrement depuis la console.
- [x] N7 hôte isolé : TCP 22 accessible, 8080 puis 8081 ouverts séparément puis refermés ; règles chargées deux fois.
- [x] Compilation hors ligne de nftables, Links et tzdata pour la cible ; chargement isolé vérifié.
- [x] N1 en VM : démarrage câble débranché, rétablissement du lien par QMP, adresse DHCP puis SSH sans intervention dans l’invité.
- [x] N9 en VM : choix de Paris au menu, refus d’un chemin invalide et persistance après redémarrage avec deux fichiers TZif de test.
- [x] VM de développement : route et DNS DHCP, pare-feu cible et refus de démarrer le réseau sans règles, portail simulé avec Links sans privilèges, tzdata cible et heure de Paris persistante.
- [ ] N1–N5, N7–N10 : association et migration Wi-Fi, portail réel, installation, nom local, administration distante et contrôles sur image finale.
- [ ] Essais radio confiés à l’utilisateur : préserver la carte Wi-Fi de l’hôte, utilisée pour Internet.

## 3.7 — Applications

- [x] C1 développement : menu Applications → Tester C/C++, compilation, liaison et exécution de deux exemples sous `nobody` dans QEMU. Threads, exceptions et bibliothèques OpenSSL/zlib testés séparément sur l’hôte avec le SDK cible isolé.
- [x] C2 intermédiaire : `logs/python-node-interim.log` code 0 sur le SquashFS `64a1d836…` extrait : imports Python, venv, installation pip hors ligne et npm/Node.
- [ ] Refaire sans injection sur l’image finale ; vérifier les autres en-têtes et outils de construction.
- [ ] C2–C11 partiels (`source.py`) : récupération et gestion des versions écrites ; vérifier la présence de CMake, setpriv et unshare. Isolation, limites, recettes, lancement et supervision restent à compléter ou valider.
- [ ] C2–C11 : compilation + essais de bout en bout dans QEMU (installation Makefile/CMake/Python/Node, isolation, bascule, rollback).

## 3.2 — Matériel (H1–H13)

- [x] Code écrit : GRUB mode sans échec, drapeau MBR, microcode précoce, repli CPU NVIDIA, firmware `/data/firmware`, clavier AZERTY, alimentation, horloge, TRIM, watchdog, SMART, températures, memtest. Revue : décimale thermique, secteur `online`, sous-chemin firmware, persistance SMART, marqueur safe mode consommé, étiquette ESP — corrigés.
- [x] Démarrage et fonctionnement signalés fonctionnels sur Surface Tab (rapport utilisateur, non instrumenté).
- [ ] Compilation, puis QEMU BIOS/UEFI et validation matérielle complète de chaque point (matrice).

## Autres travaux avant livraison, dans l’ordre du plan

- [ ] **3.6 Installation** : finaliser les supports USB autonome et réseau, protéger les disques utilisés, appliquer les réglages à la cible et vérifier le démarrage sans clé en BIOS et UEFI. (Correction B2 : `provision_cfg` écrit les réglages sur CFG, secrets exclus.)
- [ ] **3.9–3.10 Interface et sécurité** : vérifier chaque parcours `os`, l’aide hors ligne FR/EN, les guides, les permissions et l’absence de secrets dans l’image.
- [ ] **3.11 et livraison Git** : figer les sources, comparer deux builds propres, tester les mêmes images, vérifier les empreintes et signatures, documenter les résultats et faire relire les preuves.

> **Build Full incrémental** : les images `e34ade94…` et `11ba5184…`
> précèdent les correctifs pip et la supervision. Refaire le contrôle du
> SquashFS et les essais d’installation sur les nouveaux artefacts.

Hors livraison V1.1 : point 3.8, certification formelle, dual boot,
gestion des licences des modèles par IAOs, Ollama et sa passerelle.
