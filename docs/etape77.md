# Étape 77 — Explorateur de données RH

## Démarrer et tester

Depuis la racine, dans deux terminaux :

```powershell
.\.venv\Scripts\python.exe -B -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

```powershell
.\.venv\Scripts\python.exe -B -m desktop.main
```

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p "test_etape77*.py" -v
.\.venv\Scripts\python.exe -B tests/capture_etape77.py
```

Mode inchangé : prototype local, données fictives, utilisateur unique disposant
des droits de consultation, sans authentification. Ne pas exposer sur un réseau
non fiable. Ajouter identité, permissions et politique d'export avant usage
partagé/réel. Aucun nouveau rôle n'est simulé. Les routes explorateur sont exclues
des logs d'accès Uvicorn standards ; aucun service ne journalise les lignes ou
les termes recherchés. Un proxy externe devrait respecter la même confidentialité.

## Audit préalable

Les colonnes et clés des 19 tables réelles ont été vérifiées en lecture seule,
ainsi que la migration et les services existants :

| Ensemble | Tables et relations |
|---|---|
| Identité et organisation | `salaries` (id, matricule unique, identité et champs personnels/professionnels), `sites` (code, ville, région), `departements` (code, libellé), `affectations` (salarié, site, département, dates, type) |
| Métiers et postes | `metiers` (code, intitulé, famille, criticité), `postes` (code, site, département, métier), `occupations_postes` (salarié, poste, dates, type), `postes_ouverts` (code source, intitulé, site, département, statut, criticité, date/effectif cibles) |
| Contrats | `contrats` (salarié, type, dates, heures, statut, salaire) |
| Compétences | `competences` (id, libellé), `salarie_competences` (salarié, compétence, niveau, validation, date) |
| Formations | `catalogue_formations` (id, intitulé), `formations_suivies` (salarié, catalogue, dates, résultat, coût, organisme) |
| Suivi RH | `types_absence`, `absences` (salarié, type, dates, validation), `evaluations` (salarié, année, notes, décision, manager), `remunerations` (salarié, année, montants, bande) |
| Traçabilité | `lots_import` (fichier, feuille, empreinte, dates, statut, compteurs), `anomalies_import` (lot, incident, matricule source, type, statut, dates, feuille/ligne, JSON de détails) |

Les FK relient les données individuelles à `salaries.id`, les référentiels à
leurs codes/id, les occupations aux postes et les anomalies aux lots. Le
matricule source d'une anomalie n'est pas une FK et peut être inconnu.

Les six indicateurs restent calculés sans changement par `obtenir_statistiques` :
`COUNT(*)` de `salaries`, `sites`, `departements`, `formations_suivies`,
`salarie_competences`, `anomalies_import`. L'explorateur suit ces unités : salarié,
site, département, participation à une formation, attribution de compétence,
anomalie documentée. Une compétence ou formation n'est donc pas comptée comme un
salarié distinct dans sa rubrique.

Les anomalies existent à la fois dans la base et dans `data/reports` : les quatre
lots actuellement documentés correspondent aux rejets d'affectations, compétences,
formations et conflits de postes. L'explorateur utilise exclusivement la base,
source du compteur, sans additionner les CSV ni les relire/modifier. Il expose le
nom du rapport et le statut historique du lot, pas son JSON de détails. Les autres
rapports ETL non enregistrés ne sont pas ajoutés implicitement au compteur.

## Navigation et six rubriques

Chaque carte conserve sa valeur et ajoute « Voir plus → ». Une seule page
`Explorateur` dans la zone centrale est réutilisée. Les cinq pages précédentes,
la recherche instantanée, Ctrl+K, les fenêtres de fiches indépendantes et
l'assistant restent disponibles. « ← Dashboard » permet le retour.
Entrée sur une ligne sélectionnée ouvre les mêmes informations que le double-clic.

| Rubrique | Colonnes/filtres et action |
|---|---|
| Salariés | Une ligne par salarié : identité, embauche, statut source, tous les sites/départements/affectations actuels, métiers issus des occupations actuelles. Filtres site, département, métier, statut et périmètre des filtres (actuel/historique). Double-clic : fiche étape 76. |
| Sites | Code, ville, région ; effectif actuel et nombre de salariés avec une affectation enregistrée, historiques inclus. Filtre site. Double-clic : salariés actuellement associés. |
| Départements | Code, libellé, mêmes deux effectifs. Filtre département. Double-clic : salariés actuellement associés. |
| Formations | Chaque participation : salarié, intitulé, dates, résultat enregistré et organisme. Filtres résultat/organisme. Double-clic : fiche salarié. |
| Compétences | Chaque attribution : salarié, libellé enregistré, niveau, validation et date d'évaluation. Filtres compétence/niveau/validation. Double-clic : fiche salarié. |
| Anomalies | Incident et matricule sources, type/statut enregistrés, feuille/ligne, dates et provenance du lot. Filtres statut/feuille. Double-clic : fiche si matricule de format valide (404 possible), sinon métadonnées de la ligne. |

Affectations et occupations courantes : début <= `CURRENT_DATE`, fin absente ou
>= cette date. Aucune ligne courante n'est choisie arbitrairement. Site et
département sont filtrés sur la même affectation. Les métiers ont leur propre
relation via les postes, sans prétendre qu'une occupation correspond à une
affectation particulière. Une valeur vide de métier signifie « non disponible
dans ces relations », pas « aucun métier dans le classeur source ».

Le périmètre historique change les conditions des filtres salariés, pas les
colonnes explicitement nommées « actuels ». Les effectifs historiques des sites
et départements reprennent la logique des répartitions existantes ; le
double-clic utilise explicitement le périmètre actuel, modifiable dans la page.

## API et SQL

Nouveaux endpoints :

- `GET /api/explorateur/{rubrique}`
- `GET /api/explorateur/{rubrique}/export?format=csv|xlsx`

Rubriques fermées : `salaries`, `sites`, `departements`, `formations`,
`competences`, `anomalies`. Aucun nom de table ou colonne libre n'est accepté.
Le premier renvoie colonnes, options de filtres, page, total global, total filtré,
lignes et autorisation d'export. Les options proviennent des référentiels ou des
valeurs réellement présentes ; aucun statut n'est inventé.

Paramètres communs : `q` (100 caractères maximum), `page` >= 1, `taille` 1–100,
`tri` dans les seules colonnes affichées, `sens=asc|desc`. Filtres selon rubrique :
`site`, `departement`, `metier`, `statut`, `periode=actuelles|historique`,
`resultat`, `organisme`, `competence` (id), `niveau` 1–5, `validation`, `feuille`.
Un filtre non autorisé pour la rubrique, un paramètre inconnu/répété ou un tri
non autorisé est refusé (422). Une valeur sans correspondance donne zéro résultat.

Recherche textuelle par sous-chaîne insensible à la casse ; `%` et `_` restent
littéraux. Contrairement à la recherche instantanée de l'étape 76, cet explorateur
ne promet pas de repli phonétique ni de normalisation des accents.

Filtrage, tri et pagination s'exécutent dans PostgreSQL. Les valeurs sont liées ;
les fragments SQL proviennent uniquement du catalogue interne. Compteurs et
page sont lus dans une seule instruction. Les jointures n'introduisent pas de
doublons : les salariés utilisent des agrégats et des `EXISTS`. Les lectures
d'options sont en nombre fixe par rubrique, jamais une requête par ligne.
Les anciennes routes et leurs contrats ne sont pas changés.

## Asynchronisme

Un worker de consultation et une dernière demande en attente au maximum. Chaque
recherche, filtre, tri, changement de page/rubrique invalide les générations
antérieures. La saisie est temporisée à 300 ms. Le tableau est désactivé pendant
la recherche ; une erreur reste explicite et retire les anciennes lignes.
Un worker distinct réalise le téléchargement d'export, sans bloquer Qt.

Les workers ont un parent Qt et restent référencés jusqu'à `finished`.
La fermeture A05 surveille aussi les workers de l'explorateur et de l'export,
avec interruption coopérative, sans `terminate()` ni attente UI bloquante.

## Export et confidentialité

Les exports portent sur **tous les résultats filtrés**, pas uniquement la page,
dans l'ordre demandé. Le chemin est choisi explicitement par l'utilisateur.
Les cinq rubriques professionnelles sont autorisées dans ce prototype local ;
les anomalies sont interdites à l'export (403), même en appelant directement l'API.
Le même catalogue de colonnes autorisées est utilisé pour tableau et export :
pas d'email, naissance, rémunération, absence, évaluation ou JSON brut.

CSV UTF-8 avec BOM et séparateur `;`, XLSX via OpenPyXL déjà installé. Les chaînes
pouvant déclencher une formule de tableur sont préfixées par une apostrophe.
Lecture serveur par curseur, lots de 500, fichier temporaire et téléchargement
par blocs ; XLSX en écriture seule, pas de tableau complet en mémoire.
Le fichier client est écrit via `QSaveFile` : pas de fichier partiel ni remplacement
de l'original en cas d'erreur. Les réponses d'export portent `Cache-Control: no-store`.
Les fichiers exportés contiennent des données nominatives : leur stockage et
partage restent sous le contrôle de l'utilisateur local.

## Validation et limites

Validation effectuée : **80 tests réussis, 0 échec**, dont les 67 tests précédents
et 13 tests supplémentaires. Compilation backend/Desktop réussie. Sur PostgreSQL
réel en lecture seule, les six sources, leurs filtres et le tri ont été vérifiés :
600 salariés, 8 sites, 10 départements, 1 216 formations suivies, 1 741 attributions
de compétences et 223 anomalies au moment de la vérification. Les captures
utilisent un jeu fictif distinct et ne constituent pas un export de ces lignes.

Les tests ajoutés utilisent une fixture SQL en mémoire (seule la projection
PostgreSQL `string_agg` des salariés est remplacée pour SQLite), des appels ASGI
et de vrais widgets/QThread avec réseau simulé. Les six rubriques ont également
été interrogées sur PostgreSQL en lecture seule pour contrôler SQL et compteurs.
Aucun schéma, index, ETL ou fichier métier n'est modifié.

Limites : recherche textuelle sans suppression des accents, rubriques bornées,
pas d'édition, pas d'export des anomalies, métadonnées détaillées JSON non exposées,
pas de lecture additionnelle des rapports non importés. Les coûts individuels des
formations sont exclus du catalogue d'export. Les performances à très grande
échelle et le rendu Windows interactif multi-écrans/DPI nécessitent une revue
complémentaire ; les tests graphiques sont en mode offscreen.

Captures en données fictives :

- [Dashboard](ui/etape77_dashboard.png)
- [Salariés](ui/etape77_salaries.png)
- [Sites](ui/etape77_sites.png)
- [Départements](ui/etape77_departements.png)
- [Formations](ui/etape77_formations.png)
- [Compétences](ui/etape77_competences.png)
- [Anomalies](ui/etape77_anomalies.png)
