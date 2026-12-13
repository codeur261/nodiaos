# AIOS — Linux minimal pour l'inférence IA locale

Statut : **squelette en construction (étape A)**. Aucune image n'est encore
compilée ni testée. Ce dépôt ne doit pas être présenté comme fonctionnel
avant les validations documentées dans `docs/validation.md`.

## Minimal matériel (décision projet)

| Élément | Minimum | Recommandé |
|---|---|---|
| CPU | x86-64, **2 cœurs** (classe Core i5), SSE2 | Core i5/i7 4 cœurs+ |
| RAM | **4 Gio** (refus d'installation en dessous) | 8 Gio et plus |
| Stockage | 8 Gio | 32 Gio+ (modèles) |
| GPU | aucun (CPU seul) | iGPU/dGPU Vulkan Intel ou AMD |
| Firmware | BIOS ou UEFI x86-64 | UEFI x86-64 |

AVX/AVX2/FMA/F16C/SSE4.2 **ne sont pas requis** pour le socle. Les variantes
optimisées de llama.cpp sont sélectionnées au runtime.

## Décisions clés

- Distribution construite avec **Buildroot 2026.11** (BR2_EXTERNAL), pas une
  base Debian. Tout est compilé depuis les sources, image reproductible.
- Noyau **Linux 6.18 LTS** (6.18.66 fourni par Buildroot), config réduite,
  modules de compatibilité, boot BIOS+UEFI via GRUB.
- **Aucun mot de passe root sur la console** (autologin) pour ne jamais
  bloquer l'IA ; SSH **clés uniquement**, mot de passe et root distants
  désactivés. Cette décision est un compromis assumé : accès physique =
  accès root.
- **Python 3.14 et Node.js + npm** inclus dans l'image (Live et installée)
  pour les usages RAG/tooling.
- Git, `iproute2` (`ip`, `ss`, `tc`) et `iputils` (`ping`, `tracepath`) sont
  sélectionnés dans les deux profils. La chaîne C/C++ locale (Clang, binutils,
  en-têtes et bibliothèques de développement) est prévue avec GNU Make.
- llama.cpp **v1.1.1** épinglé, `GGML_NATIVE=OFF`, dispatch CPU runtime
  (`GGML_CPU_ALL_VARIANTS`), backend Vulkan optionnel.
- Installateur **CLI bilingue FR/EN**, sans interface graphique.

## Structure

```
configs/   defconfigs CPU et Full
board/     noyau, overlay, initscripts, post-build/image
package/   llamacpp, aios-hwdetect, aios-runtime, aios-installer, aios-update
scripts/   build, run-qemu, mk-initramfs, audits
docs/      architecture, matériel, validation, maintenance
buildroot/ source Buildroot (non versionnée)
output-cpu/ output-full/ dl/  sorties et cache (non versionnés)
```

## Utilisation

```
make cpu                 # build CPU-only (sans Vulkan)
make full                # build CPU + Vulkan (étape D)
make disk                # assembler images/aios.img après make cpu
make live                # images/aios-live.img : support USB autonome
make netboot             # images/aios-netboot.img : support par IP
make run-bios            # QEMU BIOS
make run-uefi            # QEMU UEFI
```

La console IAOs / Nodia Studio affiche un cafard rouge en ASCII. `accueil`
réaffiche le tableau de bord, `aide` ou `help` ouvre le guide hors ligne.
Voir `aide model`, `aide ai`, `aide reseau` et `aide systeme`.
Le français est proposé par défaut. `lang en` et `lang fr` mémorisent le choix
dans `/cfg/aios/lang` ; `help --en` change la langue pour un seul appel.
`status` résume les ressources et `doctor` vérifie des outils et montages.
`model import /chemin/modele.gguf` copie un GGUF local ; `model use modele.gguf`
le sélectionne. `chat` lance llama-cli, `ai start` pilote le serveur séparément.

`os`, `menu`, `config` ou `aios-setup --fr` ouvre le menu plein écran.
`os help` liste les raccourcis. Guide des [supports USB et du serveur
d’installation](docs/installation.md).

`model search`, `model pull tiny`, `model use tiny`, `api test Once` :
premier test technique depuis le système installé. La sélection démarre le
serveur si l’autostart est actif. Arrêter le serveur avant `chat`.
`api lan` active explicitement le partage HTTP avec clé sur toutes les
interfaces IPv4. Réserver ce mode à un réseau de confiance ; `api key`
affiche le jeton privé, `api local` rétablit l’écoute locale. `ai config`
affiche les limites et le port (8080 par défaut). `net ip` affiche les IP.

`aios-pkg install ./mon-app.ipk`, `aios-pkg list-installed` et
`aios-pkg remove mon-app` gèrent les applications AIOS dans `/data/apps`
sans modifier le système. Les applications prévues pour `/usr/bin` se
lancent depuis `/data/apps/usr/bin`. Aucun dépôt n'est préconfiguré ; les
dépôts APT Debian et Ubuntu ne sont pas compatibles avec ce socle.

## Statut des exigences

| Exigence | Implémenté | Compilé | Testé QEMU | Testé physique |
|---|---|---|---|---|
| Squelette BR2_EXTERNAL | oui | CPU | oui | non |
| Noyau 6.18 minimal | oui | 6.18.66 | oui | non |
| Boot BIOS/UEFI | oui | oui | oui | non |
| Console texte FR/EN | oui | intégrée | série BIOS/UEFI | non |
| SSH client+serveur | oui | oui | serveur avec clé | non |
| llama.cpp CPU | oui | oui | génération sans AVX | non |
| Vulkan | oui | full | repli CPU, module sans GPU | Intel HD 630, 2/2 couches |
| Gestion des modèles | oui | intégrée | menus, réglages ; transfert mesuré sur l’hôte | non |
| Embeddings / templates | oui | intégrée | `api embed`, Jinja | non |
| Statistiques et veille | oui | intégrée | KV réel, cgroup, réveil | non |
| Installateur live et réseau | oui | oui | disques jetables | non |
| Mise à jour A/B | reportée après V1.1 | non | non | non |
