# Installation IAOs sur un autre PC

Branchez un **écran et un clavier** pour installer IAOs avec l’un ou
l’autre support USB. Après l’installation, ils restent utilisables pour
administrer la machine. Pour faire fonctionner le serveur sans écran ni
clavier, configurez d’abord le réseau et vérifiez l’accès administrateur
depuis un second PC, y compris après redémarrage.

Pour réserver une partie de la connexion à d’autres usages, ouvrez
**os → IA → Limiter le débit des téléchargements de modèles**. Entrez
par exemple `512` pour viser 512 Kio/s par téléchargement du catalogue.
La limite vise le débit moyen : de courtes pointes sont possibles.
Le réglage s’applique aussi aux reprises et reste enregistré au redémarrage.
Entrez `0` pour supprimer la limite. Ce réglage ne limite pas le volume
total de données ; la confirmation indique le nombre d’octets restant.

## Administration du système installé

La console physique donne accès à `root`. À distance, ouvrir **os →
Administration et SSH** sur la console de la machine pour définir le mot
de passe personnel de `admin` destiné à sudo et importer ou coller la clé
**publique** de l’administrateur. Une ancienne clé du compte moteur `aios`
n’est pas automatiquement promue. Le service reste fermé tant qu’aucune
clé admin n’a été installée. La désactivation explicite persiste au
redémarrage et bloque les nouvelles connexions. Les sessions déjà ouvertes
restent utilisables jusqu’à leur fermeture. Le changement de mot de passe
se fait uniquement sur la console locale ou série du système installé.

Se connecter avec `ssh admin@ADRESSE_IP` et vérifier l’empreinte affichée sur
la console. Pour administrer depuis la session SSH, utiliser `os` →
**Administration et SSH → Ouvrir le menu administrateur avec sudo** ou
`sudo os`. SSH refuse l’accès direct à root, au compte moteur et par mot de
passe. Sur Internet, préférer un VPN plutôt que de rediriger le port SSH
ou le port HTTP de l’IA sur le routeur.

Les deux supports sont des images disque USB brutes, pas des ISO. Depuis
Linux Mint, utiliser **Disques → sélectionner la clé → Restaurer l’image
disque**. Vérifier le modèle et la capacité de la clé avant de confirmer :
son contenu sera remplacé. Copier simplement le fichier sur la clé ne suffit
pas. Conserver une sauvegarde du PC cible ; l’installateur utilise le disque
entier. Secure Boot désactivé, BIOS ou UEFI x86-64.

## Hors ligne : `images/aios-live.img`

1. Si l’image est déjà fournie, vérifier depuis la racine du projet :
   `sha256sum -c images/aios-live.img.sha256`. Pour la créer, `make live`
   utilise les artefacts compilés dans `output-cpu/images/aios`.
2. Démarrer sur la clé, choisir **Live USB / Installation**. CFG et DATA
   sont temporaires en RAM. Pour un simple diagnostic, ouvrir `os` →
   **Matériel et prérequis**, puis quitter et éteindre la machine.
   En cas d’installation, les réglages réseau de `network.json`, le nom
   d’hôte, la langue, le clavier, le fuseau, la limite de débit, les réglages
   moteur et les clés publiques `admin` sont repris s’ils existent. Si des
   profils Wi-Fi sont enregistrés, répondre **oui** pour les transférer avec
   leurs identifiants et certificats. En cas de refus, un profil Wi-Fi actif
   est remplacé par le DHCP filaire. Les clés hôtes SSH, secrets API, mot de
   passe sudo et modèles ne sont pas transférés. Vérifier SSH et définir le mot de passe sudo sur
   le système installé avant toute utilisation sans écran.
3. `os` → **Installer sur disque** ou `os install` pour afficher les cibles.
   `install-os /dev/…` attend le chemin exact de la liste, pas une partition.
4. Contrôler les identifiants, les partitions et la taille en octets.
   Recopier la phrase `ERASE …` uniquement pour effacer le disque choisi.
   Une autre réponse annule. Après le message de fin, éteindre, retirer la
   clé et redémarrer sur le disque.

## Avec un serveur : `images/aios-netboot.img`

1. Sur le PC qui possède les artefacts, lancer `make netboot`, puis
   `sha256sum -c images/aios-netboot.img.sha256`. L'image et le contenu de
   `images/netinstall/` forment un ensemble. Ne pas les remplacer pendant
   une installation. La clé contient les empreintes des trois fichiers.
2. Relever l'adresse du PC avec `ip -br -4 addr`. Depuis le projet, lancer
   `make serve IP=192.168.1.178` en remplaçant l'exemple par l'IPv4 actuelle.
   Garder ce terminal ouvert. Serveur HTTP en lecture seule, TCP 8090,
   réservé au réseau local de confiance. Arrêt : Ctrl+C. Le port 8090 est
   indépendant du serveur d’inférence 8080.
3. Démarrer la clé sur le PC cible relié en Ethernet. Choisir **Installation
   réseau** (entrée série `s` seulement pour la console série). Saisir l'IPv4
   du serveur sans `http://` ni port. Choisir l'interface si plusieurs sont
   proposées. DHCP par défaut, configuration manuelle si DHCP échoue.
4. Après `HTTP OK`, choisir le disque et confirmer comme pour le Live.
   Les fichiers sont transférés directement sur le disque, vérifiés puis
   recopiés vers le second slot. Aucun modèle n’est fourni. Si la connexion
   est interrompue après confirmation, le disque peut rester incomplet :
   corriger la connexion et recommencer depuis la clé.

Le serveur et le client sont deux machines distinctes ; pour installer sur
le PC qui héberge le serveur, utiliser la clé autonome ou un second serveur.
Le mini-support n’est pas un démarrage PXE et ne configure pas le Wi-Fi.
Limites : 2 cœurs, 4 Gio de RAM minimum, cible ≥ 24 Gio à secteurs logiques de
512 octets, sans montage, swap actif sur la cible ni dépendance au système démarré.
Le système installé réserve 16 Gio dans `/data/.aios-swap` et active le
swap à chaque démarrage, même sans modèle. Vérifier avec `cat /proc/swaps`.
Prévoir de la place supplémentaire pour les modèles. En Live, aucun swap
interne n'est activé.

Dans `os` → **Mémoire et swap**, consulter le swap actif, modifier sa taille
(1 à 256 Gio selon l’espace libre) et la préférence Linux `swappiness`
(1 à 200), ou restaurer les valeurs 16 Gio / 60. Application au prochain
démarrage. En console : `ram swap` pour consulter, `ram swap 8 40` pour
enregistrer 8 Gio et une préférence de 40. Le swap reste activé. Pendant
le changement, il faut assez d’espace libre pour le nouveau fichier entier
plus 512 Mio de réserve. Le fichier existant est conservé jusqu’à ce que
son remplaçant soit formaté, synchronisé et vérifié.
`ram swap 16 60 on` ajoute zram au prochain démarrage : taille logique
limitée au quart de la RAM, au plus 2 Gio, stockage comprimé plafonné à la
moitié de cette taille. `ram swap 16 60 off` revient aux valeurs par défaut.
zram a priorité sur DATA et reste désactivé si zswap est actif.

### Bibliothèque sur un second disque

Sur le système installé, ouvrir `os` → **IA, modèles et API** → **Second
disque de modèles**. Sélectionner une partition ext4 indépendante non
montée dont la racine contient des `.gguf` lisibles. Confirmer son identité.
Le montage est en lecture seule sans rejeu de journal ; IAOs mémorise UUID
et PARTUUID. Choisir ensuite le modèle sous son nom `disk:mon.gguf`.
Il n'est pas copié sur DATA. Le disque est requis pour ce modèle au prochain
démarrage. Pour le retirer, arrêter l'IA puis saisir `off` dans le même
dialogue. Les fichiers du disque sont conservés.

En console : `model disk /dev/...`, `model list`, `model use disk:mon.gguf` ;
puis `ai stop` et `model disk off` avant de débrancher le disque.

### Catalogue, modèles vision et embeddings

`model search` parcourt le catalogue hors ligne, `model info smolvlm:256m`
affiche taille, paramètres, type, contexte et conditions de l’éditeur, et
`model terms` liste les liens. IAOs ne gère pas les licences : vérifier les
conditions avant d’utiliser un modèle. `model pull` contrôle l’espace DATA,
télécharge en HTTPS avec reprise, vérifie la taille et le SHA256, puis
conserve le modèle précédent en cas d’échec. Un avertissement s’affiche si
les poids dépassent la RAM disponible ; le swap ne garantit pas la place.

Un modèle vision annonce un projecteur `mmproj`. `model pull smolvlm:256m`
télécharge le modèle et son projecteur. Pour un GGUF importé, ouvrir
**os → IA → Projecteur multimodal (mmproj)** ou saisir
`model mmproj /chemin/projecteur.gguf` ; `model mmproj off` le retire.
Le moteur reçoit `--mmproj` automatiquement au prochain démarrage.

Pour l’API d’embeddings, `ai set embeddings on` puis `ai set pooling mean`
redémarrent un serveur dédié aux vecteurs ; `api embed TEXTE` vérifie la
réponse. Dans ce mode, l’interface de discussion et `api ask` sont
indisponibles : revenir avec `ai set embeddings off`. Le menu avancé permet
aussi `jinja on/off` et un modèle de conversation (`chat-template`) intégré
ou un fichier lisible par tous sous `/cfg/aios` ou `/data`. Le prompt système
se place dans les messages de la requête OpenAI, pas dans un réglage du serveur.

## Discussion et clients OpenAI

Après activation du modèle, `os → IA → Partage API → Discussion` vérifie
la page du serveur. Pour y accéder depuis un poste de travail en conservant
le mode local, ouvrir un tunnel avec le compte administrateur configuré :

```sh
ssh -N -L 127.0.0.1:8080:127.0.0.1:8080 admin@ADRESSE_IAOS
```

Ouvrir `http://127.0.0.1:8080/`. La page garde la conversation dans
l’onglet. « Nouvelle conversation » efface les messages. Adapter le port
si nécessaire. Exemples pour le même tunnel local, sans clé :

```sh
curl -fsS http://127.0.0.1:8080/v1/models
```

```python
import json
from urllib.request import Request, urlopen

body = {"messages": [{"role": "user", "content": "Bonjour"}], "stream": False}
request = Request("http://127.0.0.1:8080/v1/chat/completions",
                  data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
with urlopen(request, timeout=120) as response:
    print(json.load(response)["choices"][0]["message"]["content"])
```

Dans Open WebUI, ajouter une connexion de type OpenAI. Si le processus
utilise le même réseau que le tunnel, la base est `http://127.0.0.1:8080/v1`.
Depuis un autre poste ou un conteneur, utiliser une adresse joignable.
En partage HTTPS, utiliser `https://ADRESSE_IAOS:8080/v1`, vérifier
l’empreinte du certificat depuis la console, importer ce certificat sur
le client et renseigner une clé propre à ce client.

Le parallélisme des requêtes se règle dans le menu IA de `os`.
