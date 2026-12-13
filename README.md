# veille-bourses

Suivi des bourses de master et de doctorat en production animale (zootechnie, élevage, nutrition et santé animale), avec dates, statuts et diagramme de Gantt.

## Comment ça marche

- **`feeds.txt`** : les flux RSS/Atom surveillés (alertes Google, scholars4dev…). Une URL par ligne.
- **`recurrentes.json`** : les grandes bourses qui reviennent chaque année, avec leur lien officiel. Quand un cycle est passé, le script projette automatiquement le suivant (marqué « à vérifier »). `verifie: true` signifie que la date limite a été confirmée sur une source officielle.
- **`collecte_bourses.py`** : lit les flux, garde les bourses pertinentes pour la production animale (ou ouvertes à tous les domaines), au niveau master ou doctorat, et détecte la date limite, le pays et l'éligibilité probable depuis le Maroc. Le résultat est **cumulatif** : une bourse reste listée jusqu'à 30 jours après sa date limite (ou 90 jours sans nouvelle apparition si la date est inconnue).
- **`bourses.json`** : le résultat, lu par le site (`index.html`).
- **GitHub Actions** (`.github/workflows/veille.yml`) lance les tests puis la collecte chaque jour à 7 h (heure du Maroc). On peut aussi la lancer à la main depuis l'onglet *Actions* → *Veille bourses* → *Run workflow*.

## Ajouter une source

Ajoutez une ligne dans `feeds.txt`. Pour une alerte Google : créez l'alerte sur google.com/alerts, choisissez *Envoyer à : Flux RSS*, puis copiez l'adresse du flux.

## Tester en local

```
python -m unittest discover tests
python collecte_bourses.py
```
