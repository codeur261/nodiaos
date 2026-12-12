# IAOs — suivi de la V1

Ordre de travail : [PLAN.md](PLAN.md#ordre-dexécution-et-points-de-contrôle).
Une case de développement cochée n’est pas une certification des images finales.

| Jalon | État | Preuve / critère suivant |
|---|---|---|
| 3.0 Cadre | Fait | Git `903ac09` et revue du plan |
| 3.1 Audit hors ligne | Fait | [Audit](docs/audit.md), `93c85fd` |
| 3.3 Mémoire et swap | Tests de développement réussis | [Détail ci-dessous](#33--mémoire-et-swap) |
| 3.4 Moteur IA, KV, contexte, API | En cours | Réglages et KV testés sur CPU ; Vulkan à valider |
| 3.5 Réseau, Wi-Fi, SSH | À suivre | N1–N10 |
| 3.2 Matériel et démarrage | À suivre | H1–H13 |
| 3.6 Installation Live et par IP | À suivre | I1–I8 |
| 3.7 SDK et installateur automatique de sources | À suivre | C1–C11, sans commande manuelle |
| 3.8 Mise à jour et récupération | À suivre | U1–U8 |
| 3.9–3.10 Menu, documentation, confidentialité | À suivre | X1–X4, Z1–Z4 |
| 3.11 Gel et sources | En attente | Chiffrer les ajouts avant le GO téléchargement |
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
- [ ] Essai réel du menu IA avancé et requêtes concurrentes T37.
- [ ] E1–E3 : backend Vulkan, sélection mesurée, supervision et relances bornées.
- [ ] Compléter les autres tâches E4–E16 du [plan](PLAN.md), dont les tests API et les profils de performance.
