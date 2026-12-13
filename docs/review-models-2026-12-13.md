# Revue des ajouts modèles — 13 décembre 2026

Relecture statique indépendante `controle-iaos` (GPT-6.1 Terra), puis
reproductions hôte Codex sur fichiers jetables. Aucun fichier du moteur,
du menu ou du banc OpenCode n’a été modifié par cette intervention.
Aucun build, accès à `output-cpu`/`dl`, réseau ou VM. Le résultat du PID
annoncé par OpenCode n’a pas été observé et n’est pas certifié ici.

## Relecture statique du moteur

| Réf. / gravité | Source | Objection et impact | Confirmation / correction attendue |
|---|---|---|---|
| R1 — moyenne | `board/aios/overlay/usr/lib/nodia/models.py:225` (import ligne 10) | `model recommend` appelle `memory` sans l’importer : `NameError` systématique. | Reproduit sur hôte. Restaurer l’import et tester la commande. |
| R2 — haute | `models.py:33`, `models.py:46`, `models.py:315` | `foo.mmproj.gguf` est accepté comme modèle ordinaire. Supprimer `foo.gguf` supprime aussi ce second fichier, même s’il est actif ; seule la première cible est protégée. Perte de fichier et sélection pendante. | Reproduit avec les vrais `use`, `check` et `rm` sur GGUF à en-tête synthétique. Réserver les noms de compagnons ou gérer explicitement leur rôle ; vérifier toutes les cibles avant suppression. |
| R3 — haute | `models.py:150` et `models.py:158` | Si une moitié du couple existe et l’autre manque, `pull` ne vérifie que le fichier manquant. Un modèle ou projecteur déjà présent corrompu reste accepté par cette commande. | Reproduit avec principal corrompu et projecteur absent, téléchargement simulé. Vérifier taille/SHA256 des fichiers présents dans les deux branches, avant de poursuivre le transfert. |
| R4 — moyenne | `models.py:299` | `model mmproj` compare la source au chemin du projecteur mais pas au modèle actif : le modèle lui-même peut être copié comme projecteur. La mémoire décrit à tort ce cas comme refusé. | Reproduit sans simuler `check` ni la copie. Refuser le même fichier que le modèle actif, y compris les liens physiques, puis tester le refus. La compatibilité modèle/projecteur demande aussi un vrai chargement. |
| R5 — moyenne | `models.py:46`, `engine.py:242` | Le chemin compagnon contourne `safe_name` : `.is_file()` suit un lien symbolique, ensuite passé au moteur. Le compagnon n’a pas le même contrôle de chemins que le modèle principal. | Résolution du lien reproduite sur hôte ; transmission au moteur constatée statiquement, aucun moteur lancé. Appliquer une politique cohérente à l’association, la vérification et au lancement. Aucun contournement des permissions du compte `aios` n’est démontré. |
| R6 — moyenne | `profiles.py:59` ; identité moteur `engine.py:224` | `mode & 0444` accepte un fichier root:root 0600 et ignore les permissions des répertoires parents. Il ne garantit pas sa lisibilité par `aios`, malgré l’erreur préalable promise. | Fichier 0600 accepté par `template` sur hôte ; aucun changement d’identité réel effectué. Tester sous les UID/GID du moteur avant redémarrage, avec fichier 0600 et parent non traversable. |
| R7 — moyenne | `models.py:157`, `models.py:324` | L’avertissement ne compte que le modèle principal ; un projecteur volumineux peut éviter l’avertissement alors que le total dépasse RAM disponible moins réserve. | Faux négatif reproduit avec `MemAvailable` simulé. Compter modèle + compagnon aux parcours pertinents, conserver le caractère indicatif. |
| R8 — moyenne | `engine.py:285`, `engine.py:408` | Le journal est ouvert en ajout et `ai stats` cherche la dernière ligne KV sans frontière de lancement. Un lancement sans ligne KV peut afficher une ancienne valeur comme réelle. Le pic cgroup n’est pas remis à zéro entre lancements. | Statique uniquement. Tester deux lancements avec une seule ancienne ligne KV ; attribuer la mesure à la bonne instance, documenter la portée temporelle du pic. |

Les lignes abrégées `models.py`, `profiles.py`, `engine.py` désignent
`board/aios/overlay/usr/lib/nodia/`. Les fichiers sources sont ceux
empreintés dans `logs/codex-model-validation.json` ; revérifier les lignes
et les résultats après les changements ultérieurs d’OpenCode.

Les sept premiers diagnostics sont reproductibles avec
`python3 -B work/codex-model-review.py` (artefact local ignoré par Git).
`logs/codex-review.log` conserve leur sortie et le code 0. Ce code signifie
que les objections ont été reproduites, pas que les défauts sont corrigés.
Les contrôles de montage et d’autorité sont neutralisés dans ce diagnostic
afin de n’utiliser que les fichiers temporaires ; curl n’est jamais exécuté.

## Test de récupération d’un modèle de conversation supprimé

Ajout : `tests/chat-template-recovery.py`, lancé avec
`python3 -B tests/chat-template-recovery.py` : **code 0, cinq cas**.
Le test exerce `engine.configure('set', …)`, les profils, la validation
candidate et l’écriture atomique réels. Il couvre global sans modèle,
profil par modèle et `--global` avec modèle, serveur arrêté ou redémarrage
simulé. Il vérifie que la suppression rend la configuration inexécutable,
qu’une autre modification ne la contourne pas, et que `chat-template auto`
répare le fichier persistant sans perdre les autres paramètres.

Les processus et le redémarrage sont simulés ; le GGUF ne sert qu’à lire
des métadonnées synthétiques. Il n’y a aucune inférence ni preuve QEMU.
Contre-épreuve : réintroduction en mémoire de l’ancien parseur qui ouvre
le fichier → **code 1 attendu**, « Modèle de conversation illisible ».
Journaux : `logs/codex-recovery.log` et `logs/codex-recovery-negative.log`.
Commande reproductible conservée :
`python3 -B work/codex-validate-model-review.py`. Ce pilote local relance
les contrôles, injecte l’ancien parseur en mémoire et enregistre commandes,
codes, empreintes des sources et des journaux. Ces empreintes permettent
de détecter une modification des pièces ; elles ne prouvent pas, seules,
leur provenance. Les conflits de surcharges entre scopes et un échec réel
de redémarrage/rollback ne font pas partie des cinq cas de récupération.

## Documentation d’architecture

`docs/architecture.md` décrit désormais catalogue, stockage et reprise,
association mmproj, profils, embeddings, Jinja/chat-template et `ai stats`.
Il distingue allocations annoncées dans le journal, estimation KV,
mesures cgroup et limites connues. Les affirmations de compilation et
de VM d’OpenCode restent attribuées à OpenCode jusqu’à contrôle des traces
et artefacts correspondants.

## Préparation du commit

Proposition de message français enregistrée dans
`work/commit-message-models.txt`, sans création de commit ni modification
de l’index. Le style suit les titres à l’infinitif des derniers commits.
Ce message reste une proposition après correction des objections et
validation du banc par OpenCode ; il n’atteste aucun résultat futur.

## Vérification des libellés FR/EN

Les nouveaux appels `text(EN, FR)` de `aios-setup` et les deux blocs `say`
de l’aide `nodia` ont leurs deux langues. Les aides `ai` et `model` ont été
exécutées en FR et EN sur hôte, code 0. Les nouveaux paramètres et valeurs
de pooling sont cohérents entre le parseur et l’aide. Aucun parcours du
menu n’a été exécuté par cette intervention.

- **R9 — faible**, `package/aios-installer/files/aios-setup:315` :
  `chat-template "auto, nom ou /cfg/… /data/…"` n’utilise pas `text` et reste
  français en mode anglais. Prévoir `auto, name or …` et la version FR.
- **R10 — faible**, `profiles.py:61`, aide `nodia`, menu et
  `docs/installation.md` : les indications `/cfg/…` sont trop larges ; le
  code n’accepte que `/cfg/aios/…` ou `/data/…` après résolution. Préciser
  la racine réellement autorisée dans les deux langues. L’architecture
  ajoutée l’explicite déjà.

## Résultats et blocages

Catalogue (`scripts/check-models.py`), syntaxe shell (`aios-setup`, `nodia`),
syntaxe Python (trois modules et nouveau test), aides FR/EN et
`git diff --check` : **réussis**. Journaux et empreintes dans
`logs/codex-model-validation.json`. Ces contrôles de syntaxe ne constituent
pas une nouvelle compilation Buildroot.

Le contrôle de la fonctionnalité complète **n’est pas approuvé** en l’état :
R2 et R3 doivent être corrigées avant livraison ; les autres objections
doivent être corrigées ou explicitement traitées. Implémentation inspectée,
test hôte de récupération réussi ; compilation nouvelle : non effectuée ;
QEMU nouveau : non effectué ; matériel physique : non testé. Le banc
OpenCode et la validation sur les images finales restent à vérifier.
