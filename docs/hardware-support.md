# Support matériel

## Minimum requis (décision projet)

| Élément | Minimum | Recommandé |
|---|---|---|
| CPU | x86-64, 2 cœurs (classe Core i5), **SSE2** | Core i5/i7, 4 cœurs+ |
| RAM | **4 Gio** (installation refusée en dessous) | 8 Gio+ |
| Stockage | 8 Gio | 32 Gio+ selon modèles |
| GPU | aucun (CPU seul) | iGPU/dGPU Vulkan Intel/AMD |
| Firmware | BIOS **ou** UEFI x86-64 | UEFI x86-64 |

**Hors exigence** pour le socle : AVX, AVX2, FMA, F16C, SSE4.2.
Les variantes CPU optimisées de llama.cpp sont choisies au runtime.

L'installateur refuse explicitement :
- arch != x86-64 ;
- < 2 cœurs ;
- < 4 Gio de RAM.

Les CPU x86-64 avec UEFI **32 bits** (`i386-efi`) sont un profil
complémentaire identifié (GRUB i386-efi) mais non livré en V1.

## Noyau (pilotes)

- **Stockage** : SATA/AHCI, ATA/PIIX (PATA), NVMe, USB storage + UAS.
- **USB** : XHCI/EHCI/OHCI/UHCI.
- **Réseau filaire** : e1000/e1000e (Intel), r8169 (Realtek), et contrôleurs
  Ethernet USB courants (ax88179, r8152 — à confirmer à l'étape G).
- **Wi-Fi** : cfg80211/mac80211 + pilotes Intel (iwlwifi), Atheros (ath9k/ath10k),
  Realtek, Broadcom — selon support amont du noyau 6.18.
- **GPU** : DRM + i915 (Intel), amdgpu + radeon (AMD).
- **Fichiers systèmes** : ext4, FAT, SquashFS(zstd), loop ; zram, zswap.
- **Supervision** : cgroups v2 + memcg (limite mémoire du moteur).

## Firmwares et microcode

Sélection ciblée (pas tout linux-firmware) :
- microcode Intel (`intel-microcode`) + AMD (`linux-firmware/amd-ucode`) ;
- GPU : i915, radeon, amdgpu ;
- réseau : Realtek 8169 (+ ajouts Ethernet USB courants en étape G).

Firmware manquant : l'outil de diagnostics affiche le nom du fichier demandé
par le noyau ; ajout via un mécanisme documenté (étape E/G).

## Réseau / SSH

DHCP ou IP statique, DNS, Wi-Fi (wpa_supplicant), NTP (chronyd), CA bundle,
HTTPS (curl). SSH en clés uniquement (aucune clé privée ou mot de passe
partagé distribué). API d'inférence sur localhost par défaut, tunnel SSH
documenté, exposition réseau directe explicite.

## Statut réel (à mettre à jour après tests)

- QEMU (TCG uniquement sur cet hôte, pas de KVM) : à valider.
- Matériel physique Intel/AMD (AVX / non-AVX) : **restant à vérifier**.