# Assistant : consultation individuelle locale (étape 74)

Cette fonctionnalité est activée sans authentification ni restriction de rôle,
sur décision explicite pour le développement : application locale, utilisateur
unique disposant des droits de consultation, données RH fictives. Cela ne
constitue pas un contrôle d'accès adapté à un usage partagé ou à des données réelles.

## Formulations reconnues

- Affiche la fiche de NV000005.
- Affiche la fiche du salarié NV000005.
- Donne-moi les informations du salarié NV000005.
- Donne-moi les informations de NV000005.
- Quelles sont les compétences de NV000005 ?
- Quelles formations a suivies NV000005 ?
- Quelles sont les formations suivies par NV000005 ?
- Quelle est l'affectation actuelle de NV000005 ?

La casse, les accents, les espaces et les apostrophes typographiques sont
normalisés. Le matricule est constitué de NV et de six chiffres ASCII ; aucun
séparateur n'est accepté. Une seule mention est permise, même si deux mentions
désignent le même salarié. Aucun complément libre n'est ignoré.

## Données et source

Le service `assistant_fiches.py` réutilise `obtenir_fiche_salarie()` sans dupliquer
ses requêtes SQL. Il construit explicitement la réponse à partir des seuls
champs autorisés : identité pour la synthèse, codes et dates des affectations,
libellés des compétences, intitulés et dates des formations. Les autres champs
de la fiche ne sont pas exposés. Le service partagé charge actuellement toute
la fiche, y compris pour une demande limitée à une rubrique.

Les affectations courantes sont filtrées avec la date PostgreSQL (`CURRENT_DATE`),
bornes incluses. Toutes les affectations simultanées sont restituées. Une date
de fin absente est indiquée comme non renseignée, sans supposer que le salarié
est titulaire d'un contrat permanent. Une date de début absente empêche de
déterminer si l'affectation est courante et est signalée.

Une compétence enregistrée ne prouve pas une maîtrise ou une certification.
Une formation suivie enregistrée ne prouve pas sa réussite. Les niveaux,
validations, résultats, rémunérations, coordonnées et évaluations ne sont pas
restitués. Les fiches ne sont ni journalisées par ce service ni envoyées à Ollama.

Le contrat existant reste `modele`, `reponse`, `tokens_generes`, `duree_secondes`,
avec `modele = PostgreSQL` et zéro token généré. Un salarié inexistant donne
une réponse explicite ; une panne SQL donne une erreur HTTP 503 sans détail SQL.
Aucune de ces situations ne déclenche un repli vers Ollama.

## Permissions futures

L'entrée d'`executer_consultation_fiche` est la frontière prévue pour l'ajout
ultérieur d'une identité utilisateur et d'une vérification de permissions avant
lecture. Protéger également `GET /api/fiches/{matricule}` et les autres routes
qui exposent les mêmes informations, avant tout usage partagé ou réel.
La nouvelle fonctionnalité ne modifie ni les permissions PostgreSQL, ni le
schéma, ni les contrats des routes existantes, ni les pages Desktop.

## Vérification sans données réelles

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

Les nouveaux tests remplacent la session SQL, le service de fiches et les appels
Ollama. La suite préexistante vérifie aussi statistiques, pédagogie, refus A01/A02,
navigation Desktop, gestion des threads A05 et erreurs HTTP A14.
