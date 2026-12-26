# Charte PDF

Mise en page des documents externes de delpeuch.net : A4 portrait, thème clair, dégradé bleu, anneaux numérotés et pied de page avec les coordonnées.

## Créer un document

Il faut `uv` et Chrome ou Chromium.

1. Copier `exemple.html` et remplacer le contenu.
2. Copier `contact.example.json` en `contact.json` et mettre les coordonnées du pied de page. Ce fichier reste local : le dépôt est public.
3. Générer le PDF :

```bash
uv run charte/pdf/build.py mon-document.html -o mon-document.pdf
```

Ne pas ranger de document privé dans ce dépôt : le script accepte un fichier situé n'importe où.

## Fonds seuls

`fonds/page` et `fonds/couverture` existent en PDF et en PNG (150 dpi), pour Word, LibreOffice ou un autre outil. Les régénérer après un changement de dégradé dans `build.py` (la couverture est aussi définie dans `charte.css`) :

```bash
uv run charte/pdf/build.py --backgrounds
```

## Repères

| Élément | Valeur |
| --- | --- |
| Accent : anneaux, filet de couverture | `#1ba1e6` |
| Liens, renvois, contexte | `#0b6199` |
| Titres | `#14364f`, `#0d2c44` en couverture |
| Texte, texte secondaire | `#222831`, `#5a6b7b` |
| Fond de page | `#f3f6f9`, dégradé vers `#d3e8f6` en haut à droite |
| Dégradé de couverture | `#8fd0f5` vers `#f3f6f9` |
| En-tête de tableau, ligne de groupe | `#d9ebf7`, `#e9f3fa` |
| Titres | Inter Display, 35 pt en couverture, 16 pt pour les sections |
| Texte | Inter, 9,7 pt |
| Marges | 17 mm en haut, 16 mm sur les côtés, 21 mm en bas |

## Blocs HTML

| Classe | Usage |
| --- | --- |
| `cover` | Couverture, sans pied de page ; à placer en premier |
| `<h2><i>1</i>Titre</h2>` | Titre avec anneau numéroté |
| `card` | Cadre blanc autour d'un tableau ou d'une liste ; ajouter `long` s'il dépasse une page |
| `facts` | Tableau libellé et valeur |
| `num`, `group`, `total` | Colonne de montants, ligne de groupe, ligne de total |
| `badge` | Renvoi ou numéro de pièce |
| `note` | Texte en petit |
| `page` | Commence une nouvelle page |

Les polices Inter sont sous licence SIL OFL 1.1 (`fonts/OFL.txt`).
