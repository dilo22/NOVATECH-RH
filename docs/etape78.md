# Étape 78 — sécurisation PostgreSQL, état du 30 octobre 2026

## Reprise effectuée le 30 octobre

La référence validée est PostgreSQL 18.6, `novatech:5432`.
La migration 002 n'a pas été rejouée. L'authentification applicative n'est pas
encore implémentée : les tables de sécurité ne constituent pas à elles seules
un contrôle d'accès FastAPI.

### Sauvegarde avant sécurisation

Dossier local à ACL restreintes :
`database/backups/etape78_securisation_20261030_101416_UTC/`.

- Archive complète : `novatech_complete.dump`, SHA-256
  `87be98b563517d90ea59903708ce24600435610879ab26a3a26a0c571d25f137`.
- Objets globaux : `globals_sans_mots_de_passe.sql`, export `pg_dumpall
  --globals-only --no-role-passwords`. Rôles et attributs nécessaires présents.
- Restauration réelle dans `novatech_verif_20261030_101416_utc`, avec les
  propriétaires et ACL, sans options `--no-owner` ou `--no-privileges`.
- Contenu des 27 tables (19 RH, 8 sécurité), propriétaires et ACL identiques.
- La source n'a pas changé pendant la sauvegarde.

Les rôles existaient dans le cluster de restauration. Leur création à partir
du fichier global n'a pas été rejouée sur ce même cluster, pour éviter de
modifier les rôles en production. Une restauration sur un nouveau cluster
nécessite d'abord les rôles/propriétaires et leurs appartenances, puis
l'archive de base. Les secrets sont volontairement absents des objets globaux :
les réinitialiser séparément avant de réautoriser les connexions.

### Privilèges et configuration

Seule révocation exécutée, dans `novatech:5432` :
`REVOKE CREATE ON SCHEMA public FROM PUBLIC;`.
Le vérificateur a passé immédiatement après cette instruction.

- `novatech_runtime` : aucun rôle hérité, aucun attribut privilégié,
  aucun CREATE sur `public`, `rh` et `securite`, aucun CREATE de schéma.
- Les 19 tables RH : SELECT uniquement.
- Utilisateurs, sessions, tentatives : SELECT/INSERT/UPDATE/DELETE.
- Événements : SELECT/INSERT, sans UPDATE/DELETE/TRUNCATE.
- Profils, permissions, associations et migrations : SELECT uniquement.
- Séquences techniques : USAGE autorisé. Les tables temporaires restent
  autorisées par TEMP au niveau de la base ; cela ne permet pas de créer un
  objet persistant dans les trois schémas.

Le secret runtime a été renouvelé et reste uniquement dans `.env.backend`,
déjà exclu par le motif `.env.*` existant. Le backend lit ce fichier directement,
sans charger les variables ETL et sans repli vers `.env` ou un DB_USER hérité.
Un compte autre que `novatech_runtime` est refusé au chargement.
L'héritage ACL de `.env.backend` est désactivé ; accès explicites limités au
propriétaire local du projet, au compte d'exécution Codex, à SYSTEM et aux
administrateurs Windows. La réécriture atomique de dotenv a nécessité une
réapplication des ACL ; la rotation finale a été faite ensuite par écriture
en place, conservant ces ACL.

`.env` est strictement inchangé : les identifiants ETL/maintenance y restent
séparés. Aucun ETL n'a été exécuté ni modifié. Aucun ancien accès administratif
n'a été révoqué. Le moteur RH conserve `default_transaction_read_only=on`.
Les opérations techniques ont été contrôlées avec le même compte runtime sur
une connexion ponctuelle en écriture, sans ajouter de service d'authentification.

### Contrôles et tests

Commandes depuis la racine :

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -q
.\.venv\Scripts\python.exe -B -m tools.controler_runtime_pg
```

- **83 tests réussis** en 14,269 s : les 80 tests précédents et 3 tests de
  séparation de configuration, absence de repli et refus du compte privilégié.
- **20 endpoints ASGI**, sans simulation de PostgreSQL, répondent 200 avec
  `novatech_runtime` : statistiques, salariés, suggestions, fiches simple et
  détaillée, organisation, formations et les six rubriques de l'explorateur.
- **6 recherches multicritères** : réponses PostgreSQL ; générateur et
  classificateur Ollama interdits par les contrôles.
- Export anomalies : **403**.
- **9 opérations interdites réellement refusées** avec SQLSTATE 42501 :
  écritures RH, modification/suppression d'audit, modification des permissions,
  création de tables dans les trois schémas et création de schéma.
- Création et modification fictives d'utilisateur, session, tentative et
  événement, puis annulation intégrale de la transaction. Aucune ligne fictive
  conservée. Les séquences techniques peuvent avancer malgré un rollback.
- Empreintes des 19 tables RH inchangées après contrôles.

### Réseau : audit uniquement

`listen_addresses='*'`, port 5432, SSL désactivé. Les règles HBA consultées
utilisent SCRAM-SHA-256 et ne couvrent que les connexions locales, y compris
la réplication locale ; aucune erreur de lecture des règles.
Cela ne signifie pas que PostgreSQL écoute uniquement sur loopback.

Les trois profils du pare-feu Windows sont actifs. Aucune règle contenant
explicitement `5432` ou `PostgreSQL` n'a été trouvée par `netsh`.
La lecture structurée des règles via CIM est refusée : la politique effective,
notamment les règles générales, plages et stratégies, n'est pas entièrement
certifiée. Aucune configuration réseau ni règle n'a été modifiée.

### Point d'arrêt et limite de validation

Un serveur Python préexistant (PID 24844, démarré le 29 octobre) écoute encore
sur `127.0.0.1:8000`. Un contrôle HTTP supplémentaire de `/api/health` a expiré
après cinq secondes, sans proxy configuré. Les connexions et endpoints du
backend nouvellement importé passent, mais le fonctionnement et l'identité SQL
de ce processus ancien ne sont donc pas validés. Aucune connexion PostgreSQL
cliente n'était visible lors du diagnostic qui a suivi.

Les changements ont été suspendus à ce point ; aucun processus n'a été arrêté
ou redémarré. Le délai n'établit pas à lui seul une régression : la cause du
blocage du serveur existant reste à diagnostiquer. Ne pas lancer une seconde
instance sur le port 8000 tant que ce processus l'occupe.

Après résolution de ce point, le démarrage prévu reste :

```powershell
.\.venv\Scripts\python.exe -B -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
.\.venv\Scripts\python.exe -B -m desktop.main
```

La sécurisation PostgreSQL est vérifiée ; la validation du serveur HTTP
préexistant et l'authentification applicative restent ouvertes.
Aucune dépendance installée, aucune opération Git ni modification de données RH.

---

# Historique du premier arrêt

## État au 29 octobre 2026

L'authentification n'est pas implémentée. Ne pas exposer l'API au réseau et ne
pas démarrer l'application comme si les contrôles de cette étape étaient actifs.
L'absence actuelle d'authentification reste celle du prototype précédent.

Conformément à la consigne de l'utilisateur, l'implémentation a été arrêtée après
une erreur du contrôle de sécurité exécuté après la migration. Le contrôle
interrogeait `pg_tables` avec `has_table_privilege` et construisait des noms
`rh.<table>` : PostgreSQL a évalué cette fonction pour une table système avant
de filtrer son schéma. Erreur : relation `rh.pg_statistic` inexistante.
Ce défaut appartient au script de vérification, pas au schéma RH.

## Opérations réalisées

- Sauvegarde PostgreSQL au format custom :
  `database/backups/etape78_20261029_154106/avant_etape78.dump`.
- SHA-256 : `5be6c5670ad8ef39e3e5d3684458f0db7fb23e4bf91195166eaaeb896a1e545c`.
- Vérification du catalogue par `pg_restore --list`.
- Restauration réelle, sans erreur, dans la base isolée
  `novatech_restore_etape78_20261029154107`, conservée pour inspection.
- Comparaison des nombres de lignes et empreintes de toutes les lignes des
  19 tables RH entre la source et la restauration : identiques avant migration.
- Migration `database/migrations/002_securite.sql` exécutée et validée par commit.
- Création de `novatech_migration` (NOLOGIN) et `novatech_runtime` (LOGIN), sans
  privilèges superutilisateur, création de base ou création de rôle.
- Propriété du schéma et des tables techniques attribuée au rôle de migration.
- Autorisation SELECT uniquement sur les tables RH pour le rôle runtime.
- Journal technique : SELECT et INSERT autorisés, UPDATE/DELETE/TRUNCATE interdits.

La migration contient huit tables techniques dans le schéma `securite` :
profils, permissions, profil_permissions, utilisateurs, sessions, tentatives,
evenements et migrations. Aucun utilisateur applicatif n'a été créé.

## Diagnostic après arrêt, exclusivement en lecture

Les 19 tables RH restent identiques à leurs empreintes avant migration.
Le rôle runtime n'a aucun droit INSERT, UPDATE, DELETE ou TRUNCATE sur ces tables.
Les restrictions du journal sont confirmées par des vérifications explicites,
table par table, des privilèges effectifs. Aucun test d'écriture RH n'a été tenté.
Rapport : `database/backups/etape78_20261029_154106/diagnostic_arret.json`.

Le fichier `.env` n'a pas été modifié : la configuration précédente utilise
encore le compte privilégié identifié lors de l'audit. Il ne faut pas l'utiliser
pour les opérations courantes. Le mot de passe aléatoire du nouveau rôle runtime
n'a pas été persisté, le script s'étant arrêté avant cette étape : il faudra le
renouveler de façon contrôlée et configurer l'application lors de la reprise.

Les archives et la base restaurée contiennent des données RH : les conserver
localement avec des accès restreints. Aucun contenu individuel ni secret n'a été
affiché dans les sorties de commande.

## Travaux non réalisés

Backend d'authentification, sessions applicatives, initialisation contrôlée du
compte administrateur, interfaces Desktop, gestion des comptes et historique,
captures et nouveaux tests : non réalisés après le point d'arrêt.
Aucune dépendance installée, aucune opération Git, aucun ETL modifié.
Les 80 tests de référence avaient réussi pendant l'audit ; ils n'ont pas été
réexécutés après cette migration. L'étape 78 n'est pas validée.

## Reprise proposée, après décision de l'utilisateur

Ne pas rejouer la migration 002 : elle est déjà appliquée.
Vérifier les droits du rôle runtime par OID ou par table explicitement qualifiée,
puis renouveler son secret et remplacer la configuration superutilisateur.
Implémenter ensuite le backend, le client Desktop et les tests autorisés.
L'initialisation locale devra demander le secret initial de façon interactive,
sans mot de passe initial intégré au code distribué.
