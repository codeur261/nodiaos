# Installation IAOs sur un autre PC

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

1. Après `make cpu`, exécuter `make live`. Contrôle depuis la racine du
   projet : `sha256sum -c images/aios-live.img.sha256`.
2. Démarrer sur la clé, choisir **Live USB / Installation**. CFG et DATA
   sont temporaires en RAM. Les choix et fichiers Live ne sont pas transférés.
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

### Applications utilisant le protocole Ollama

Dans `os → IA → Partage API`, activer la passerelle locale. Adresse :
`http://127.0.0.1:11434`. Pour une application distante, utiliser un
tunnel SSH sur le port 11434 comme ci-dessus. La passerelle sert uniquement
le modèle actif du serveur IAOs. Elle ne télécharge pas de modèle.
Si le partage LAN est actif, le client doit fournir la même authentification
`Authorization: Bearer …` que pour l’API OpenAI.

Routes prévues : `GET /api/tags`, `GET /api/ps`, `POST /api/generate`
et `POST /api/chat` (texte, réponse unique ou flux JSON par ligne).
Le port est réservé tant que la passerelle est activée. Pour le libérer,
choisir « Désactiver la passerelle Ollama locale » dans le même menu.
La passerelle accepte quatre connexions simultanées. Si elles sont toutes
occupées, elle ferme la nouvelle connexion ; réessayer après la fin d’une
requête. Le parallélisme du moteur se règle séparément dans le menu IA.
