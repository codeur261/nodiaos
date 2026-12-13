#!/usr/bin/env python3
"""Validate the offline model catalogue before image assembly."""
import json
import re
import sys
from pathlib import Path

CATALOG = Path('board/aios/overlay/etc/aios/models.json')
SHA256 = re.compile(r'[0-9a-f]{64}\Z')
PINNED = re.compile(r'/resolve/[0-9a-f]{40}/')
NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9._+-]{0,126}\.gguf\Z')


def item(entry, label, seen):
    for field in ('file', 'sha256', 'url', 'bytes'):
        if field not in entry:
            raise ValueError(f'{label}: champ {field} absent')
    if not NAME.match(entry['file']):
        raise ValueError(f'{label}: nom de fichier invalide')
    if entry['file'] in seen:
        raise ValueError(f'{label}: fichier en double')
    seen.add(entry['file'])
    if type(entry['bytes']) is not int or not 0 < entry['bytes'] < 2**40:
        raise ValueError(f'{label}: taille invalide')
    if not SHA256.match(entry['sha256']):
        raise ValueError(f'{label}: SHA256 invalide')
    if not entry['url'].startswith('https://') or not PINNED.search(entry['url']):
        raise ValueError(f'{label}: URL HTTPS non figée')
    if entry['url'].rsplit('/', 1)[-1] != entry['file']:
        raise ValueError(f'{label}: URL et fichier différents')


def main():
    catalog = json.loads(CATALOG.read_text())
    if not catalog:
        raise ValueError('catalogue vide')
    seen = set()
    for key, entry in catalog.items():
        if not key.isprintable() or not key:
            raise ValueError('identifiant invalide')
        item(entry, key, seen)
        if not entry.get('terms', '').startswith('https://'):
            raise ValueError(f'{key}: conditions de l’éditeur absentes')
        if type(entry.get('context')) is not int or entry['context'] <= 0:
            raise ValueError(f'{key}: contexte absent')
        for field in ('params', 'kind'):
            if not entry.get(field) or not str(entry[field]).isprintable():
                raise ValueError(f'{key}: {field} absent')
        if entry.get('kind') not in ('text', 'vision', 'embedding'):
            raise ValueError(f'{key}: type inconnu')
        if entry.get('mmproj'):
            item(entry['mmproj'], key + ' mmproj', seen)
            if entry['kind'] != 'vision':
                raise ValueError(f'{key}: mmproj sans type vision')
    print(f'Catalogue de modèles : {len(catalog)} entrées, URL figées et empreintes valides')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, TypeError) as error:
        sys.exit(f'Catalogue invalide : {error}')
