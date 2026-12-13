# IAOs — suivi de la V1

Ordre de travail : [PLAN.md](PLAN.md#ordre-dexécution-et-points-de-contrôle).
Une case de développement cochée n’est pas une certification des images finales.

| Jalon | État | Preuve / critère suivant |
|---|---|---|
| 3.0 Cadre | Fait | Git `903ac09` et revue du plan |
| 3.1 Audit hors ligne | Fait | [Audit](docs/audit.md), `93c85fd` |
| 3.3 Mémoire et swap | Tests de développement réussis | [Détail ci-dessous](#33--mémoire-et-swap) |
| 3.4 Moteur IA, KV, contexte, API | En cours | Réglages et KV testés sur CPU ; Vulkan à valider |
| 3.5 Réseau, Wi-Fi, SSH | Partiel | Administration testée en VM hors sudo ; profils réseau en cours |
| 3.2 Matériel et démarrage | À suivre | H1–H13 |
| 3.6 Installation Live et par IP | À suivre | I1–I8 |
| 3.7 SDK et installateur automatique de sources | Partiel | C1 testé en développement ; C2–C11 à poursuivre |
| 3.8 Mise à jour et récupération | À suivre | U1–U8 |
| 3.9–3.10 Menu, documentation, confidentialité | À suivre | X1–X4, Z1–Z4 |
| 3.11 Gel et sources | Partiel | Sept archives autorisées vérifiées ; `make source` Full hors ligne réussi. Refaire au gel. |
| Certification et livraison | En attente | Builds propres, comparaison, matrice T1–T40, Intel et contrôle indépendant |
| Installation physique | En attente | Essais sur PC après validation des supports |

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
- [ ] Refaire sur les images de certification, dont installation réelle dans QEMU et saturation du moteur lui-même.

## 3.4 — Moteur et paramètres

- [x] T35 (développement) : estimation du KV, plafond GGUF à 2 048 tokens, demande à 4 096 refusée.
- [x] T36 (CPU, modèle de test) : 1 024 tokens par requête × 2, génération avec K/V f16, q8_0 et q4_0, refus du cache V quantifié sans Flash Attention.
- [x] T38 (développement) : si Vulkan forcé est indisponible, retour aux paramètres CPU et nouvelle génération ; profil relu après reboot, puis réinitialisé.
- [x] Menu IA avancé : réglage du parallélisme. T37 : deux requêtes en cours et une en attente, trois réponses de 128 tokens, top-k 17.
- [x] E16 (développement) : état de veille après inactivité et nouvelle génération après réveil. Mesure de la mémoire libérée encore à faire.
- [ ] E15 : statistiques et KV estimé affichés ; contrôler le débit sous charge et la mémoire réelle.
- [x] T24 sur CPU : deux relances (3 et 10 s) avec génération après chacune, arrêt au troisième échec et annulation manuelle. Après OOM, maintien du shell SSH admin PID 302, aucune relance.
- [x] T40 sur CPU : menu Optimiser, mesures llama-bench, profil écrit puis cache réutilisé au lancement.
- [x] E1 développement : compilation isolée `ggml-vulkan`, résolution dynamique du module dans l’espace utilisateur cible et benchmark CPU sans périphérique de rendu.
- [ ] E1–E3 : intégrer le backend au SquashFS final, mesurer la comparaison et le repli sur GPU réel. Accès Intel bloqué par les droits du périphérique de rendu.
- [x] T24 complément : diagnostic du superviseur et récupération après échec de la première relance.
- [x] E14 partiel : menu HTTPS, contrôle du certificat, deux clés, réponses OpenAI, révocation individuelle puis rotation ; les deux anciennes clés reçoivent 401 après redémarrage.
- [x] E14 développement : chat web bilingue et endpoint OpenAI testés séparément (Firefox isolé puis moteur QEMU). Exemples dans [installation](docs/installation.md#discussion-et-clients-openai).
- [x] T39 développement : passerelle locale activée par menu, persistante, désactivable ; tags, ps, génération et chat, flux et réponse unique. Quatre clients lents, cinquième refusé, requête authentifiée après libération d’une place, avant et après redémarrage.
- [ ] Compléter E4–E16 du [plan](PLAN.md), dont les profils GPU, les modèles multimodaux et les clients externes sur image finale.

## 3.5 — Accès et réseau

- [x] QEMU de développement : import de clé et mot de passe masqué dans le menu FR ; vérification yescrypt avec libcrypt après redémarrage ; refus SSH de root, aios, ancienne clé et accès sans clé.
- [x] Menu EN : blocage des nouvelles connexions, maintien de la session existante et désactivation persistante. Refus du changement de mot de passe sur pseudo-terminal root.
- [ ] N6a : sudo réel à compiler puis tester, dont refus, absence de cache, menu élevé par SSH. Étendre les essais aux coupures et aux erreurs de restauration.
- [x] Développement : menu réseau FR, IP fixe avec DNS et route, nom d’hôte persistants puis retour au DHCP et SSH. Essai `--network` en réseau isolé.
- [x] wpa_supplicant 2.12 recompilé avec EAP et WPA3. Lecture des profils ouvert caché, personnel SAE/WPA2, PEAP, TTLS, TLS par le binaire cible en VM, sans radio.
- [x] Restauration de l’IP fixe héritée après erreur de route ; secours DHCP si JSON invalide et réenregistrement depuis la console.
- [x] N7 hôte isolé : TCP 22 accessible, 8080 puis 8081 ouverts séparément puis refermés ; règles chargées deux fois.
- [x] N1 en VM : démarrage câble débranché, rétablissement du lien par QMP, adresse DHCP puis SSH sans intervention dans l’invité.
- [x] N9 en VM : choix de Paris au menu, refus d’un chemin invalide et persistance après redémarrage avec deux fichiers TZif de test.
- [ ] N1–N5, N7–N10 : DNS et route DHCP, association et migration Wi-Fi, portail, installation, pare-feu et tzdata cibles, nom local, administration distante.

## 3.7 — Applications

- [x] C1 développement : menu Applications → Tester C/C++, compilation, liaison et exécution de deux exemples sous `nobody` dans QEMU. Threads, exceptions et bibliothèques OpenSSL/zlib testés séparément sur l’hôte avec le SDK cible isolé.
- [ ] Refaire sans injection sur l’image finale ; vérifier les autres en-têtes et outils de construction.
- [ ] C2–C11 : installation automatique de sources, isolation, gestion des versions, services et essais de bout en bout.
