# Recherche RH multicritère — étape 75

Mode actuel : application locale, utilisateur unique avec droits de consultation,
données fictives, sans authentification. Avant un usage partagé/réel, ajouter une
identité et une vérification des permissions avant les lectures de l'orchestrateur,
ainsi que sur les autres routes RH. Aucun contenu n'est journalisé par ce moteur.

## Parcours

1. Les consultations par matricule (étape 74) restent prioritaires.
2. Les formulations entièrement couvertes par les services historiques restent
   inchangées, avec leurs réponses existantes.
3. Les nouvelles formulations sont analysées en clauses typées, toutes résolues
   contre les référentiels avant la recherche des salariés.
4. Si une valeur est inconnue/ambiguë, refus explicite. Si la grammaire est
   incomplète, refus global par le routage existant, sans tentative partielle.
5. Les seules questions générales pédagogiques déjà autorisées peuvent atteindre
   Ollama. Le moteur multicritère n'utilise ni classificateur ni générateur IA.

## Grammaire nouvelle

Début exact : `Quels salariés …` (liste) ou `Combien de salariés …` (comptage).
La casse, les accents, les espaces et les apostrophes typographiques sont normalisés.
La ponctuation terminale simple est acceptée.

Clauses :

| Clause | Sens |
|---|---|
| `travaillent en Finance` | Département courant |
| `travaillent dans le département Finance` | Département courant |
| `du département Maintenance` | Département courant |
| `travaillent à Toulon` | Site courant résolu par ville |
| `travaillent sur le site de Toulon` | Même sens |
| `en CDI` | Au moins un contrat enregistré |
| `en CDI en cours` | Contrat couvrant la date de référence |
| `possèdent SQL` / `possèdent la compétence SQL` | Compétence enregistrée |
| `possèdent SQL au niveau 4` | Niveau exactement 4 sur cette compétence |
| `possèdent SQL au niveau 4 ou supérieur` | Niveau >= 4 sur cette compétence |
| `ont une formation enregistrée` | Présence d'un enregistrement quelconque |
| `ont suivi une formation` | Date renseignée et non future |
| `ont suivi une formation intitulée SQL analytique` | Même règle et intitulé résolu |
| `ont une formation enregistrée intitulée SQL analytique` | Intitulé résolu, sans filtre temporel |

Les clauses peuvent être combinées avec `et`, ou juxtaposées quand le début de
la clause suivante est explicite (exemple : `en CDI travaillent en Finance`).
Une famille ne peut apparaître qu'une fois. Département et site restent deux
familles mais sont appliqués sur la même affectation.

Les types de contrat sont validés depuis les valeurs distinctes réellement
enregistrées dans `rh.contrats` (il n'existe pas de table de référentiel dédiée).
Les villes, départements, compétences et intitulés de formation sont résolus à
partir de leurs tables. Aucun premier résultat n'est choisi en cas de collision.

Limitations : pas de négation, exclusion, OU entre critères, valeurs multiples,
comparaison stricte, niveau maximal, statut de contrat, résultat de formation,
date personnalisée, télétravail, âge ou rémunération. Une condition non reconnue
dans une valeur rend celle-ci inconnue et entraîne le refus de toute la demande.
Les synonymes hors grammaire ne sont pas interprétés librement. Les autres
formulations simples précédemment prises en charge restent disponibles.

## Règles SQL

Chaque salarié provient une seule fois de `rh.salaries`. Les liens sont testés
avec `EXISTS`, jamais par une multiplication des lignes puis un dédoublonnage
des noms. Département et site utilisent la même ligne d'affectation ; compétence
et niveau la même ligne de `salarie_competences`.

- Affectation courante : début <= date et fin absente ou >= date, bornes incluses.
- Contrat enregistré : aucune condition temporelle ou de statut implicite.
- Contrat en cours : mêmes bornes de dates, sans filtre de statut implicite.
- Compétence : au moins un enregistrement correspondant, pas nécessairement le
  plus récent ; aucun niveau de maîtrise actuel ni certification n'est affirmé.
- Formation suivie : date non nulle <= date ; réussite non supposée.
- Formation enregistrée : date absente ou future admise.

Un CTE `reference` utilise `CURRENT_DATE` PostgreSQL. Total et liste proviennent
d'une seule instruction et d'un même instantané de lecture. Les paramètres sont
liés ; tables, colonnes, opérateurs et fragments SQL sont contrôlés par le code.

Liste : maximum 50 salariés, tri par matricule, nom et prénom restitués ; total,
nombre affiché et troncature explicites. Pas de pagination conversationnelle.
Comptage : total réel, y compris zéro. Le JSON conserve `modele`, `reponse`,
`tokens_generes`, `duree_secondes`, avec PostgreSQL comme source et zéro token.

## Tests

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

La fixture SQLite attachée `rh` est exclusivement en mémoire. Les mêmes requêtes
`EXISTS` sont exécutées avec une date contrôlée ; aucun schéma PostgreSQL n'est
créé ou modifié. Les tests vérifient aussi la requête unique total/liste et le
routage FastAPI sans appel Ollama. La fixture ne mesure pas les performances
du planificateur PostgreSQL sur un volume de production.

## Vérifier les six exemples sur FastAPI / PostgreSQL réel

Depuis la racine, démarrer l'API si nécessaire dans un terminal distinct :

```powershell
.\.venv\Scripts\python.exe -B -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Puis exécuter le client local fourni :

```powershell
powershell -NoProfile -File .\tests\verifier_recherche_rh.ps1
```

Ce script envoie les six questions à `POST /api/assistant/question`, exige la
source PostgreSQL et affiche les réponses réelles. Il n'impose aucun effectif
attendu, n'appelle pas directement Ollama et n'effectue aucune écriture SQL.
