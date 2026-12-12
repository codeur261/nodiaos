# Maintenance

## Build

```
make cpu      # image CPU (sans Vulkan)
make full     # image CPU + Vulkan (étape D)
make disk     # assemble l'image disque GPT bootable (sudo)
make run-bios # QEMU BIOS
make run-uefi # QEMU UEFI
make menuconfig-cpu  # ajuster la config, puis savedefconfig
```

Arborescence des sorties :
- `output-cpu/`, `output-full/` : arbres de build (séparés CPU/Vulkan).
- `dl/` : cache des téléchargements Buildroot.
- `images/` : images disque produites.
- `dist/sources/` : tarballs épinglés (Buildroot, llama.cpp).

`sources.lock` est la référence des versions/hash réellement utilisés.

## Reproduction

1. Cloner le dépôt + récupérer Buildroot (voir `sources.lock`).
2. `make cpu` dans un environnement de build documenté.
3. `make disk`.
4. Comparer deux builds propres : `scripts/compare-builds.sh` (penser à
   fixer `SOURCE_DATE_EPOCH` pour neutraliser les timestamps SquashFS).

L'environnement de build de référence est Linux Mint 22.3 (noble) avec les
paquets listés dans `docs/architecture.md` ; l'assemblage disque utilise les
outils hôte `grub-install`/`sgdisk`/`losetup`. Le conteneur de build
(optionnel) ne doit pas devenir une dépendance de la cible.

## Mises à jour système (cible)

La mise à jour remplace l'ensemble {noyau, initramfs, modules, rootfs,
manifest} dans le slot inactif, démarre un essai borné, puis valide ou
revient. Le bootloader n'est pas modifié lors d'une simple mise à jour.
Voir `package/aios-update` (implémentation à l'étape F).

## Paquets applicatifs (opkg)

`aios-pkg` exige que DATA soit montée et utilise `/data/apps` comme racine
d'installation. Les paquets utilisent `Architecture: aios-x86_64` ou `all`.
Leurs scripts de maintenance ne sont pas lancés en mode hors ligne ; leurs
dépendances applicatives doivent être disponibles pour AIOS.

Pour ajouter un dépôt administré, déclarer `src/gz NOM URL_HTTPS` dans
`/cfg/aios/opkg-feeds.conf`. L'index doit publier une signature détachée
`Packages.sig` et une `SHA256sum` par archive. Importer la clé publique dans
`/data/apps/etc/opkg/gpg` (`gpg --homedir /data/apps/etc/opkg/gpg --import
CLE`), vérifier l'empreinte et régler la confiance du signataire, puis
utiliser `aios-pkg update` et `aios-pkg install NOM`. Pour un `.ipk` local,
la vérification de la provenance incombe à l'administrateur.

## Sécurité

- Aucun secret ni identité machine dans l'image reproductible : clés SSH
  hôte et fingerprint générés au premier démarrage sur CFG.
- Mise à jour vérifiée par signature (clé de confiance) — jamais par
  « empreinte téléchargée depuis la même source ».
- TLS : en cas d'horloge incorrecte, signaler l'échec ; **ne jamais**
  désactiver la vérification des certificats automatiquement.
- Secure Boot : non pris en charge en V1 (aucune chaîne de signature
  validée) ; documenté.
