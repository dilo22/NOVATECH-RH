# Lancement durable du backend — phase 1

Cette phase prepare le lanceur et les scripts Windows. Elle n'installe aucune
tache, ne remplace pas le serveur principal et n'active pas l'authentification.
Le PID historique 43456 doit etre reidentifie avant toute future bascule : un
numero de PID seul ne prouve pas l'identite d'un processus.

## Verification au demarrage et controle local

Les prerequis comprennent le Python du virtualenv, les dependances deja
installees et le fichier `.env.backend`. Aucun telechargement, installation,
demarrage de PostgreSQL ou chargement des identifiants ETL de `.env` n'est
effectue automatiquement. L'hote PostgreSQL doit etre une adresse loopback
ou `localhost` ; l'adresse du serveur effectif est egalement verifiee.

Le controle SQL utilise le moteur reel importe par FastAPI, avec un delai de
connexion borne et un timeout SQL local a la transaction de verification.
Il ne lit aucune fiche et n'ecrit aucune ligne. Il controle notamment :

- `novatech:5432`, PostgreSQL 18, `novatech_runtime`, transaction readonly ;
- absence de superutilisateur, creation base/role, replication, bypass RLS
  et appartenance a un autre role ;
- aucun CREATE sur la base ou un schema permanent ;
- 19 tables RH et SELECT uniquement, sans ecriture ni grant-option de colonne ;
- huit tables techniques, colonnes attendues et droits exacts du modele valide ;
- audit SELECT/INSERT seulement, referentiels SELECT seulement ;
- sequences techniques USAGE/SELECT sans UPDATE, aucun droit sur les sequences RH ;
- migration 002 et contenu attendu des trois profils et trois permissions.

Une erreur de privilege arrete le lancement sans tenter de la reparer.
Le catalogue de securite est volontairement verifie selon la phase 1 actuelle :
une future evolution approuvee de permissions/migration devra mettre ce contrat
a jour dans le meme lot. La migration 002 n'est jamais rejouee par le lanceur.

Le verrou est un mutex Windows local. Le socket est reserve exclusivement avant
le lancement Uvicorn, et les proprietaires IPv4 et IPv6 sont inventories.
L'arret utilise un evenement Windows a ACL explicites utilisateur courant et
SYSTEM, avec un nom unique a chaque incarnation. L'etat local contient le PID,
sa date de creation, le projet et le port ; un ancien PID reutilise n'autorise
pas l'arret d'un nouveau processus.

L'etat est protege par ACL et ecrit atomiquement. Les journaux JSON tournants
sont limites a 1 Mio par fichier, avec trois sauvegardes. Ils ne contiennent ni
requete RH, ni matricule, ni URL SQL, ni mot de passe, ni traceback brut.

## Utilisation du lanceur

Depuis `H:\Dilo\application\NOVATECH-RH`, avec le virtualenv existant :

```powershell
.\.venv\Scripts\python.exe -B -m backend.lancement_backend status
.\.venv\Scripts\python.exe -B -m backend.lancement_backend start
.\.venv\Scripts\python.exe -B -m backend.lancement_backend stop
```

`start` reste actif pendant la vie du serveur. Il utilise exclusivement
`.env.backend` et le compte `novatech_runtime`, lie le serveur a
`127.0.0.1:8000` et n'utilise jamais `--reload`. Le Desktop conserve son entree
habituelle et sa fermeture n'arrete pas le backend :

```powershell
.\.venv\Scripts\python.exe -B -m desktop.main
```

Le lanceur refuse de remplacer le proprietaire d'un port deja occupe. Un serveur
demarre auparavant par une commande Uvicorn manuelle ne devient pas un serveur
gere par simple lecture du PID. Le canal d'arret cooperatif est local et aucun
endpoint HTTP d'arret n'est ajoute. `stop` ne doit pas etre utilise pour tenter
de terminer une instance externe non geree.

Les essais peuvent utiliser un port isole, apres verification de sa disponibilite :

```powershell
.\.venv\Scripts\python.exe -B -m backend.lancement_backend start --port 8001
.\.venv\Scripts\python.exe -B -m backend.lancement_backend status --port 8001
.\.venv\Scripts\python.exe -B -m backend.lancement_backend stop --port 8001
```

Les informations d'etat et journaux JSON expurges sont places sous
`%LOCALAPPDATA%\NOVATECH-RH\backend\<identifiant_du_projet>\port_<port>\`.
Ne jamais enregistrer le contenu de `.env.backend`, l'URL SQL complete ou les
reponses nominatives dans les journaux ou les arguments de commande.

`status` ne refait pas un audit SQL : il distingue l'instance geree et son
controle de demarrage, un processus externe et un port libre. Un serveur
externe donne un code de sortie 3, sans tentative de prise de controle.
`stop --timeout 30` attend au maximum trente secondes ; le code 4 signifie
que l'arret est encore en cours. Le serveur laisse finir ses requetes, sans
delai Uvicorn d'annulation automatique. Le controleur ne tue jamais le processus.
Le message de fin precise aussi si le port est libre ou repris par un autre
proprietaire, qui n'est jamais touche.

Un dossier d'etat distinct peut etre choisi pour des essais isoles. Il faut
utiliser la meme valeur pour les trois commandes :

```powershell
.\.venv\Scripts\python.exe -B -m backend.lancement_backend start --port 8001 --state-dir "$env:TEMP\novatech-etat-test"
.\.venv\Scripts\python.exe -B -m backend.lancement_backend status --port 8001 --state-dir "$env:TEMP\novatech-etat-test"
.\.venv\Scripts\python.exe -B -m backend.lancement_backend stop --port 8001 --state-dir "$env:TEMP\novatech-etat-test" --timeout 30
```

Ne pas lancer `start` ou le wrapper sur 8000 avant autorisation de bascule.

## Definition de la tache, sans installation

Ces commandes inspectent la definition ou simulent l'operation. Elles ne lancent
ni backend ni tache et n'ecrivent pas dans le Planificateur :

```powershell
.\scripts\windows\Installer-TacheBackend.ps1 -AfficherDefinition
.\scripts\windows\Installer-TacheBackend.ps1 -WhatIf
.\scripts\windows\Desinstaller-TacheBackend.ps1 -WhatIf
```

La definition depend du compte qui execute le script. Les simulations realisees
dans un environnement de diagnostic ne choisissent pas le futur compte autorise.
L'installation devra etre faite depuis la session Windows de cet utilisateur,
dans une console non elevee, apres son autorisation explicite.

## Installation future — nouvelle autorisation obligatoire

La commande suivante n'est pas autorisee a etre executee pendant la phase 1 :

```powershell
.\scripts\windows\Installer-TacheBackend.ps1
```

Le script demande confirmation, refuse une tache existante et utilise le mode
de creation seul du Planificateur. Il n'ecrase aucune definition et ne demande
aucun demarrage immediat. La tache est active pour la prochaine ouverture de
session : l'installation elle-meme exige donc l'accord explicite de l'utilisateur.

La tache `NOVATECH RH - Backend` est configuree pour :

- le compte Windows appelant, par SID, avec `InteractiveToken` et `LeastPrivilege` ;
- un declenchement a son ouverture de session, sans mot de passe stocke par le script ;
- `IgnoreNew`, en plus du verrou et du port exclusif du lanceur ;
- une duree illimitee (`PT0S`), sans arret force autorise par la definition ;
- trois nouvelles tentatives espacees d'une minute en cas d'echec ;
- aucun besoin de reseau externe et aucun arret lors du passage sur batterie.

L'action execute `Executer-Backend.ps1` dans une fenetre masquee. Ce script
appelle le Python du virtualenv avec `-B -m backend.lancement_backend start`,
attend sa terminaison et propage son code de sortie. La tache reste donc dans
l'etat Running pendant la vie du backend. Aucun secret n'apparait dans l'action.
La politique PowerShell de la machine reste respectee : aucun contournement
`ExecutionPolicy Bypass` ni changement de politique n'est ajoute.

Si Windows refuse la creation par le compte courant, le script s'arrete sans
demander d'elevation ou modifier les droits du Planificateur. Le diagnostic et
une autorisation distincte seront necessaires pour toute adaptation systeme.

Ce fonctionnement est lie a la session Windows ; il ne garantit pas une
disponibilite apres sa deconnexion. Une execution hors session ou un service
Windows demanderait une nouvelle conception et une autorisation distincte.

## Bascule future et retour arriere

Avant toute bascule, verifier l'identite de l'instance principale, mettre le
Desktop au repos et obtenir l'accord de son utilisateur. Ne jamais faire
`Stop-Process`, `taskkill`, `Stop-ScheduledTask` ou utiliser le bouton Terminer
du Planificateur comme arret normal.

Si la nouvelle instance ne demarre pas, conserver le diagnostic expurge,
verifier la liberation du port et ne pas retablir les identifiants PostgreSQL
privilegies. Ne pas tuer le proprietaire inconnu d'un port. Un test sur 8001
permet d'isoler le probleme sans changer les URL du Desktop.

Pour retirer une tache installee apres autorisation : arreter d'abord le backend
gere avec sa commande cooperative, attendre la fin du wrapper, puis executer :

```powershell
.\scripts\windows\Desinstaller-TacheBackend.ps1
```

La desinstallation demande confirmation, verifie le compte, la racine, l'action
et le marqueur descriptif de la definition. Elle refuse les taches Running,
Queued ou d'etat inconnu et n'arrete jamais un processus. Elle retire seulement
la definition : aucun code, secret, journal, configuration ou donnee RH n'est
supprime. Si une course de declenchement se produit, toute instance backend
continue d'etre geree exclusivement par son canal d'arret cooperatif.

Les phases 2 (authentification) et 3 (Desktop) ne commencent qu'apres validation
explicite de la phase precedente. L'API actuelle reste non authentifiee tant
que ces phases ne sont pas implementees et validees.

## Resultats de la phase 1, 30 octobre 2026

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -q
.\scripts\windows\Installer-TacheBackend.ps1 -WhatIf
.\scripts\windows\Desinstaller-TacheBackend.ps1 -WhatIf
```

- Suite complete : **105 tests reussis** en 16,003 s, dont les 83 tests
  precedents et 22 nouveaux tests dans `tests/test_lancement_backend.py`.
- Scenarios negatifs sur fixtures fictives : configuration absente/invalide,
  compte incorrect ou privilegie, privileges incompatibles, dependance absente,
  ecritures/grant-options interdits et absence de fuite du secret fictif.
- Tests Windows reels : verrou, evenement cooperatif, port exclusif,
  proprietaires, syntaxe PowerShell, contrat XML et `-WhatIf` sans appel COM.
- Controle reel PostgreSQL en lecture seule via le moteur importe par FastAPI :
  identite, structures et droits conformes.
- Integration sur **127.0.0.1:8001** : demarrage reussi, etat gere, double
  demarrage refuse et refus d'un second port detenu par un autre processus.
  Le processus proprietaire de ce second port est reste intact jusqu'a sa
  propre fermeture cooperative par le diagnostic.
- **14 controles HTTP reels reussis** sur le nouveau lanceur, avec les structures
  et resultats compares aux references SQL : sante, statistiques, suggestions,
  fiches simple/detaillee et six recherches multicriteres.
- Instance d'essai : PID serveur 46640, lanceur 40204. Arret par evenement local,
  sortie 0, et port 8001 libere. Aucun arret force ni signal envoye a 8000.
- Journaux inspectes : aucun secret runtime, URL SQL ou traceback brut.
- Empreintes des **27 tables** RH et securite, `.env` et `.env.backend`
  identiques avant/apres ; serveur principal toujours PID **43456**, meme date
  de creation et sante HTTP 200.

L'integration a utilise un dossier d'etat temporaire distinct, supprime apres
fermeture normale. Les seules simulations de Planificateur effectuees sont
`-WhatIf`, la generation XML et l'analyse des scripts. **Aucune tache n'a ete
installee, activee ou desinstallee.** Le declenchement reel a l'ouverture de
session reste a tester apres autorisation, depuis le compte Windows autorise.
Les tests n'ont pas tente une connexion applicative privilegiee : les refus de
roles incorrects sont testes sur configurations et fixtures, et le cas positif
reel utilise uniquement `novatech_runtime`.

Les essais ont aussi confirme que `status --port 8000` identifie le serveur
manuel comme **externe non gere** ; il ne lui attribue aucun canal STOP.
La phase 1 s'arrete ici. L'installation de la tache, la bascule du serveur
principal et toute implementation des phases 2/3 exigent une nouvelle
autorisation explicite. L'etape 78 n'est pas entierement validee.
