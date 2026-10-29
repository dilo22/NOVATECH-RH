# Vérification visuelle Desktop

Les captures utilisent uniquement des données fictives et des appels réseau simulés.

- `avant_*_1280x800.png` : état initial capturé avant modification. Le plugin Qt
  offscreen n'avait pas énuméré les polices Windows : les textes apparaissent en
  carrés. Ces images permettent une comparaison des dispositions, pas de la typographie.
- `apres_*` : cinq pages aux tailles 960 × 620, 1280 × 800 et 1600 × 900. Le script
  charge Segoe UI depuis Windows pour contourner cette limitation du rendu offscreen.

Reproduction depuis la racine :

```powershell
.\.venv\Scripts\python.exe -B tests/capture_desktop.py apres toutes
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

Ces vérifications ne remplacent pas une revue interactive Windows avec plusieurs
écrans, thèmes système et facteurs de mise à l'échelle (125 %, 150 %, 200 %).
