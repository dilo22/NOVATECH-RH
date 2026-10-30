# Étape 76 — recherche instantanée et fiches détaillées

## Démarrage local

Dans deux terminaux, depuis la racine :

```powershell
.\.venv\Scripts\python.exe -B -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

```powershell
.\.venv\Scripts\python.exe -B -m desktop.main
```

Le prototype fonctionne sans authentification, sur décision explicite : utilisateur
local unique, droits de consultation complets, données fictives. Les fiches
contiennent des données individuelles, dont absences, évaluations et rémunérations.
Ne pas exposer l'API sur un réseau non fiable. L'écoute reste sur 127.0.0.1.
Une authentification et des permissions devront précéder tout usage partagé/réel.
Le service n'envoie aucune de ces données à Ollama.

Les nouveaux services n'écrivent aucun log de contenu. Un filtre retire les URL
des routes salariés/fiches des journaux d'accès Uvicorn standards. La commande
ci-dessus désactive en plus les journaux d'accès. Un éventuel proxy, outil de
supervision ou journal HTTP externe devra également exclure paramètres et contenus.

## Recherche

`GET /api/salaries/suggestions?q=JA&limite=15`

- Réponse : `total`, `resultats` (matricule, nom, prénom), 15 résultats maximum.
- Vide/espaces : résultat vide ; le Desktop n'effectue aucun appel avant saisie.
- Requête limitée à 100 caractères ; limite de 1 à 15, sinon HTTP 422.
- Normalisation minuscules + décomposition Unicode NFD + suppression des marques
  combinatoires. Pas de recherche phonétique ni correction orthographique.
- Préfixe de chaque mot du nom OU du prénom, ou du matricule entier. Tirets,
  apostrophes et autres séparateurs délimitent les mots. `%` et `_` ne sont pas
  des jokers : ils sont des séparateurs ; une saisie uniquement ponctuée est vide.
- Plusieurs mots : ET entre les préfixes, chacun pouvant correspondre à un champ
  différent. `JA ELO` peut donc trouver nom Jacquet et prénom Élodie.
- Tri nom normalisé, prénom normalisé, matricule ; total et limite proviennent
  d'une seule instruction SQL et du même instantané.
- La requête existante `/api/salaries?recherche=...` conserve sa recherche par
  sous-chaîne ; le nouveau chemin statique précède `/{salarie_id}`.

Le Dashboard attend 250 ms après la dernière frappe. Deux workers au maximum
peuvent être actifs ; seule la dernière demande en attente est conservée. Chaque
modification, sélection ou Échap invalide les réponses/erreurs plus anciennes.
Les correspondances sont mises en gras, avec échappement du HTML des noms.
La saisie conserve le focus pendant l'arrivée des résultats.

Flèches pour sélectionner, Entrée pour ouvrir, Échap pour masquer les résultats.
Ctrl+K depuis la fenêtre principale ou une fiche ramène à la recherche du Dashboard.

## Fenêtres

Une fiche par matricule, plusieurs salariés consultables simultanément. Les
fenêtres sont non modales, initialement 1000×700, minimum 720×500. Une sélection
répétée réactive la fenêtre existante. Dans la page Salariés, double-cliquer une
ligne d'un tableau de la fiche chargée ouvre sa fenêtre détaillée.

`GET /api/fiches/{matricule}/detail` ajoute :

- Général : identité, naissance, genre, embauche, email, statut et temps de travail
  tels qu'enregistrés, affectations courantes et date de référence PostgreSQL.
- Parcours : contrats, historique complet des affectations.
- Compétences : niveaux/validations enregistrés ; formations et dates/résultats ;
  onglet Certifications indiquant explicitement que les données ne sont pas modélisées.
- Suivi RH : absences et motifs, évaluations avec matricule manager, rémunérations.

Le service réutilise `obtenir_fiche_salarie()` ; le contrat de `/api/fiches/{matricule}`
reste intact. Les schémas communs sont partagés dans `schemas/fiche.py`. Les champs
de formation restent ceux de cette fiche existante (sans coût individuel ajouté).
Le nouvel endpoint exige NV suivi de six chiffres ASCII, renvoie 404 si introuvable
et 503 sans détails SQL si la base est indisponible. Une valeur absente n'est pas
inventée et les listes vides sont signalées.

Chaque fenêtre porte un matricule immuable ; le worker et la fenêtre vérifient
la concordance du matricule reçu. Elle ne reçoit jamais les résultats d'une autre
fenêtre. La fermeture pendant un appel réseau est différée sans bloquer Qt,
sans `terminate()`. La fermeture principale coordonne toutes les fiches et les
workers de suggestions. Une fenêtre en cours de fermeture n'est pas dupliquée.

## Indexation proposée, non appliquée

La recherche fonctionne sans extension ni nouvel index, mais scanne les noms
normalisés. Un index d'expression B-tree `text_pattern_ops` sur le matricule en
minuscules serait une piste pour ses préfixes. Il ne suffit pas pour tous les
mots d'un nom composé. Pour un volume important, mesurer puis étudier un index
GIN de texte normalisé avec configuration `simple`, en vérifiant préalablement
que sa tokenisation conserve les règles métier. Aucun index, fonction, extension,
colonne ou migration n'a été créé automatiquement.

## Tests

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p "test_etape76*.py" -v
.\.venv\Scripts\python.exe -B tests/capture_etape76.py
```

Les nouveaux tests utilisent des données fictives : fixture SQLite en mémoire
(adaptateur des primitives PostgreSQL), API ASGI et réseau simulé avec de vrais
QThread/widgets Qt. Les contrôles de syntaxe PostgreSQL peuvent se faire sur des
constantes `VALUES`, sans lire de fiche individuelle ni modifier de table.

Le mode `offscreen` vérifie navigation, clavier, réponses inversées, bornage des
workers, fenêtres multiples, fermeture et tailles. Il ne remplace pas une revue
interactive Windows des écrans multiples et des facteurs DPI 125–200 %.

Captures fictives : [recherche](ui/etape76_recherche.png) et [fiche](ui/etape76_fiche.png).
