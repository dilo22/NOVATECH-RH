"""Captures reproductibles avec réseau et données exclusivement fictifs."""
import os
import sys
import json
import io
from urllib.parse import urlparse,parse_qs
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtGui import QFont,QFontDatabase
from test_etape77_desktop import ExplorateurDesktopTests,donnees
from backend.app.services.explorateur import RUBRIQUES


def visuel(url,timeout):
    parsed=urlparse(url);rubrique=parsed.path.split('/')[3]
    params={k:v[0] for k,v in parse_qs(parsed.query).items()}
    d=donnees(rubrique,params)
    total={'sites':8,'departements':10}.get(rubrique,60)
    d['total']=d['filtres']=total;d['resultats']=d['resultats'][:total]
    villes=['Toulon','Brest','Paris','Lyon','Nantes','Bordeaux','Lille','Marseille']
    departements=['Production','Maintenance','Informatique','Logistique','Ressources humaines','Finance','Qualité','Sécurité','Ingénierie','Achats']
    for i,ligne in enumerate(d['resultats']):
        valeurs={'nom':f'Exemple {i+1:02}','prenom':'Camille','sites_actuels':'S01',
            'departements_actuels':'Finance','metiers_actuels':'Analyste',
            'affectations_actuelles':'S01 / Finance : 2025-01-01 → sans fin renseignée',
            'statut_source':'Actif','date_embauche':'2025-01-01','code_site':f'S{i+1:02}',
            'ville':villes[i%8],'region':'Région de démonstration','code_departement':f'D{i+1:02}',
            'libelle':departements[i%10],'salaries_actuels':12+i,'salaries_historiques':15+i,
            'formation':'Analyse de données','date_formation':'2026-01-15','date_expiration':'2028-01-15',
            'resultat':'Reussie','organisme':'Interne','competence':'SQL' if i%2==0 else 'Python',
            'niveau':4,'validation':'Valide','date_evaluation':'2026-01-15',
            'id_incident_source':f'DEMO-{i+1:03}','type_anomalie':'matricule_inconnu','statut':'a_analyser',
            'date_signalement':None,'feuille_source':'Affectations','numero_ligne':i+2,
            'rapport_source':'rejets_affectations.csv','statut_lot':'historique_reconstitue',
            'detectee_le':'2026-10-26 19:00:00'}
        for cle in ligne:
            if cle in valeurs:ligne[cle]=valeurs[cle]
    return io.BytesIO(json.dumps(d,ensure_ascii=False).encode('utf-8'))


def capturer():
    ExplorateurDesktopTests.setUpClass()
    for nom in ('segoeui.ttf','segoeuib.ttf','seguisb.ttf'):
        chemin=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'/nom
        if chemin.exists():QFontDatabase.addApplicationFont(str(chemin))
    ExplorateurDesktopTests.app.setFont(QFont('Segoe UI',10))
    test=ExplorateurDesktopTests();test.setUp()
    test.stack.enter_context(patch('desktop.ui.explorateur.urlopen',side_effect=visuel))
    try:
        destination=Path(__file__).resolve().parents[1]/'docs'/'ui'
        destination.mkdir(parents=True,exist_ok=True)
        test.main.resize(1280,800);test.app.processEvents()
        for carte,valeur in zip(test.main.dashboard.cartes.values(),(60,8,10,60,60,60)):
            carte.definir_valeur(valeur)
        test.main.grab().save(str(destination/'etape77_dashboard.png'))
        for rubrique in RUBRIQUES:
            test.ouvrir(rubrique);test.app.processEvents()
            test.main.grab().save(str(destination/f'etape77_{rubrique}.png'))
    finally:test.tearDown()


if __name__=='__main__':capturer()
