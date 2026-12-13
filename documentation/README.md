# Documentation IAOs — commandes

Dossier de référence **en lecture seule** sur le projet. Il décrit les
commandes réellement présentes dans l'arbre `nodiaOs` à la date du
12 décembre 2026 (référence : sources de `Makefile`, `scripts/`,
`board/aios/overlay/`, `package/` et `tests/`).

> Ce dossier ne remplace ni `AGENTS.md`, ni `MEMOIRE.md`, ni `PLAN.md`.
> Il ne certifie aucun résultat : une commande documentée n'est pas une
> fonctionnalité validée. Aucun build, test ou téléchargement n'a été lancé
> pour l'écrire.

## Avertissements

- Un autre agent travaille sur le dépôt. Ces pages décrivent l'état observé
  du code ; certains fichiers (`nodia`, `engine.py`, `main.py`, `gguf.py`,
  `profiles.py`, `aios-setup`, `tests/memory-qemu.py`, accès SSH) étaient
  modifiés au moment de la rédaction. En cas de divergence, **le code fait
  foi**.
- **Modèle d'accès (AGENTS.md / PLAN.md D23)** : console physique = root,
  mot de passe root verrouillé ; SSH réservé au compte `admin` par clé
  publique ; `sudo` demande le mot de passe personnel de `admin` ; le compte
  moteur `aios` n'a ni shell interactif ni privilèges. Le code correspondant
  est présent à la rédaction (`users.txt`, `sshd_config`, `sudoers`,
  `admin.py`, menu `ssh_menu`), mais **n'a pas été compilé ni testé** sur une
  image courante : vérifier après build et démarrage.
- **Ne jamais écrire une image sur un disque physique sans confirmation
  explicite.** Toutes les commandes proposées ici travaillent sur des
  fichiers (`.img`) ou des copies jetables.
- Les commandes d'administration de l'OS s'exécutent depuis la **console
  locale** (root). SSH sert à l'accès client, aux transferts et à l'API, pas
  à l'administration (`ai set`, `install-os`, `update`, `pkg`, réseau, swap…).
- `make disk`, `make live`, `make netboot` utilisent `sudo -n` : sudo doit
  être déjà autorisé sans mot de passe dans le terminal courant.
- Vulkan n'est **pas certifié** : la configuration `full` et les commandes
  `backend vulkan` existent dans le code, mais aucune image Vulkan validée
  n'était disponible à la rédaction. Voir `docs/validation.md`.

## Où lire quoi

| Fichier | Contenu |
|---|---|
| [01-hote-compilation.md](01-hote-compilation.md) | Outils de l'hôte, build Buildroot, scripts d'audit |
| [02-images-demarrage-qemu.md](02-images-demarrage-qemu.md) | `make disk/live/netboot/serve`, QEMU, vérification des images |
| [03-console-iaos.md](03-console-iaos.md) | Toutes les commandes de la console IAOs (`os`, `ai`, `model`, `net`…) |
| [04-commandes-systeme.md](04-commandes-systeme.md) | Système de base : montages, réseau, stockage, SSH, cgroups, journaux |
| [05-tests-et-diagnostics.md](05-tests-et-diagnostics.md) | Scripts de test QEMU et contrôles de cohérence |
| [06-reference-rapide.md](06-reference-rapide.md) | Aide-mémoire d'une page |

## Légende d'état

| Marque | Signification |
|---|---|
| **implémenté** | Présent dans les sources au moment de la rédaction |
| **compilé** | Un artefact compilé contenant ce code a déjà été produit |
| **testé QEMU** | Exécution réelle documentée dans un journal de `logs/` (une entrée `MEMOIRE.md` seule ne suffit pas) |
| **testé matériel** | Exécution sur un PC physique — non disponible pour l'instant |
| **restant** | Non vérifié ou non livré |

Les tableaux de ce dossier n'ajoutent aucune preuve : se référer aux
journaux de `logs/`, au scénario exécuté et aux empreintes des artefacts.
`docs/validation.md` et `MEMOIRE.md` sont des synthèses à recouper, pas des
preuves autonomes.

## Conventions du dépôt

- Buildroot `BR2_EXTERNAL` : le dépôt lui-même (`external.desc`).
- Sorties : `output-cpu/` (socle), `output-full/` (Vulkan), `dl/` (cache).
- Images : `images/` (produites par `make disk/live/netboot`).
- Journaux : `logs/`, `work/` (temporaires, ignorés par Git).
- Configuration système embarquée : `board/aios/overlay/`.
- Paquets locaux : `package/aios-*/`, `package/llamacpp/`.

## Règle de traçabilité

Pour chaque commande de ce dossier, le fichier source est indiqué en fin de
section ou dans le tableau. Si une commande n'existe plus dans le code,
c'est le code qu'il faut corriger dans la documentation, pas l'inverse.
