"""Recherche sur fixture SQLite en mémoire et contrats ASGI sans serveur réel."""
import asyncio
from copy import deepcopy
from datetime import date
import json
import logging
import re
import unicodedata
import unittest
from unittest.mock import MagicMock, patch

from fastapi import FastAPI
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from backend.app.api import salaries, fiches
from backend.app.db.session import get_db
from backend.app.services.recherche_salaries import chercher_suggestions, normaliser
from backend.app.services.fiche_detaillee import obtenir_fiche_detaillee
from backend.app.schemas.fiche_detaillee import FicheDetaillee
from backend.app.privacy import FiltreAccesRH


async def requete_asgi(app, chemin):
    messages = []
    async def recevoir():
        return {'type':'http.request','body':b'', 'more_body':False}
    async def envoyer(message):
        messages.append(message)
    path,_,query = chemin.partition('?')
    await app({'type':'http','asgi':{'version':'3.0'},'http_version':'1.1',
               'method':'GET','scheme':'http','path':path,'query_string':query.encode(),
               'headers':[], 'root_path':'','server':('test',80),'client':('127.0.0.1',1)}, recevoir,envoyer)
    return (next(m['status'] for m in messages if m['type']=='http.response.start'),
            json.loads(b''.join(m.get('body',b'') for m in messages if m['type']=='http.response.body')))


class AdaptateurSQLite:
    """Adapter uniquement les primitives PostgreSQL pour la fixture locale.

    Le CTE, les paramètres, les combinaisons et le total/limite restent ceux
    du service de production. La syntaxe PostgreSQL est contrôlée séparément.
    """
    def __init__(self, connexion):
        self.connexion = connexion
    def execute(self, requete, parametres):
        sql = str(requete).replace(', NFD)', ", 'NFD')")
        sql = sql.replace("U&'[\\0300-\\036f]'", "'marques'")
        sql = sql.replace(' ~ ', ' REGEXP ')
        return self.connexion.execute(text(sql),parametres)


class SuggestionsBackendTests(unittest.TestCase):
    def setUp(self):
        self.moteur = create_engine('sqlite://',connect_args={'check_same_thread':False})
        self.addCleanup(self.moteur.dispose)
        self.c = self.moteur.connect()
        self.addCleanup(self.c.close)
        brute = self.c.connection.driver_connection
        brute.create_function('lower',1,lambda s:s.lower() if s else s)
        brute.create_function('normalize',2,lambda s,mode:unicodedata.normalize('NFD',s) if s else s)
        brute.create_function('regexp_replace',4,lambda s,p,r,f:re.sub('[\u0300-\u036f]','',s) if s else s)
        brute.create_function('regexp',2,lambda p,s:bool(re.search(p.replace('[^[:alnum:]]',r'[\W_]'),s or '')))
        self.c.exec_driver_sql("ATTACH DATABASE ':memory:' AS rh")
        self.c.exec_driver_sql('CREATE TABLE rh.salaries (matricule TEXT, nom TEXT, prenom TEXT)')
        self.c.execute(text('INSERT INTO rh.salaries VALUES (:m,:n,:p)'),[
            {'m':'NV000001','n':'Jacquet','p':'Élodie'},
            {'m':'NV000002','n':'Dupont','p':'Jacques'},
            {'m':'NV000003','n':'D’Arcy','p':'Jean-Pierre'},
            {'m':'NV000004','n':'Dupont-Jacques','p':'Anne'},
            {'m':'NV000005','n':'Majac','p':'Solène'},
        ])
        self.db = AdaptateurSQLite(self.c)

    def test_prefixes_nom_prenom_matricule_accents(self):
        for q,attendu in (
            ('JA',{'NV000001','NV000002','NV000004'}),
            ('éLo',{'NV000001'}),('ELO',{'NV000001'}),
            ('NV0000',{f'NV{i:06}' for i in range(1,6)}),
            ('jac',{'NV000001','NV000002','NV000004'}),
            ('PI',{'NV000003'}),('ar',{'NV000003'}),
            ('jean pi',{'NV000003'}),('dup ja',{'NV000002','NV000004'}),
            ('ja elo',{'NV000001'}),('ac',set()),('',set()),('   ',set()),('%_',set()),
        ):
            with self.subTest(q=q):
                resultat=chercher_suggestions(self.db,q)
                self.assertEqual(resultat['total'],len(attendu))
                self.assertEqual({l['matricule'] for l in resultat['resultats']},attendu)
        self.assertEqual(normaliser('ÉLODIE'), 'elodie')

    def test_limite_total_et_tri(self):
        self.c.execute(text('INSERT INTO rh.salaries VALUES (:m,:n,:p)'),[
            {'m':f'NV{i:06}','n':'Jacquet','p':f'Test{i:03}'} for i in reversed(range(100,130))])
        resultat=chercher_suggestions(self.db,'ja',15)
        self.assertEqual(resultat['total'],33)
        self.assertEqual(len(resultat['resultats']),15)
        self.assertEqual(resultat['resultats'],chercher_suggestions(self.db,'ja',15)['resultats'])

    def test_endpoint_suggestions_et_validation(self):
        app=FastAPI()
        app.include_router(salaries.router)
        app.dependency_overrides[get_db]=lambda:self.db
        for chemin,code,total in (
            ('/api/salaries/suggestions?q=JA',200,3),
            ('/api/salaries/suggestions',200,0),
            ('/api/salaries/suggestions?q=inconnu',200,0),
            ('/api/salaries/suggestions?q=JA&limite=1',200,3),
            ('/api/salaries/suggestions?q=JA&limite=16',422,None),
            ('/api/salaries/suggestions?q='+('a'*101),422,None),
        ):
            with self.subTest(chemin=chemin):
                statut,corps=asyncio.run(requete_asgi(app,chemin))
                self.assertEqual(statut,code)
                if total is not None:self.assertEqual(corps['total'],total)


class FicheDetailleeBackendTests(unittest.TestCase):
    def test_service_reutilise_fiche_et_filtre_affectations(self):
        fiche={'salarie':{'id':7,'matricule':'NV000007','nom':'Exemple','prenom':'Test'},
               'affectations':[{'date_debut':date(2026,1,1),'date_fin':None},
                               {'date_debut':date(2026,10,29),'date_fin':date(2026,10,29)},
                               {'date_debut':date(2027,1,1),'date_fin':None},
                               {'date_debut':date(2020,1,1),'date_fin':date(2025,1,1)}],
               'competences':[],'formations':[]}
        db=MagicMock()
        db.scalar.return_value=date(2026,10,29)
        db.execute.return_value.mappings.return_value.one.return_value={
            'genre':None,'email':None,'date_naissance':None,'temps_travail_source':None}
        db.execute.return_value.mappings.return_value.all.return_value=[]
        with patch('backend.app.services.fiche_detaillee.obtenir_fiche_salarie',return_value=deepcopy(fiche)) as lire:
            resultat=obtenir_fiche_detaillee(db,'NV000007')
        lire.assert_called_once_with(db,'NV000007')
        self.assertEqual(len(resultat['affectations_actuelles']),2)
        for call in db.execute.call_args_list:
            self.assertEqual(call.args[1],{'id':7})
            self.assertNotIn('NV000007',str(call.args[0]))
        self.assertNotIn('certifications',resultat)

    def test_inexistant_sans_requetes_supplementaires(self):
        db=MagicMock()
        with patch('backend.app.services.fiche_detaillee.obtenir_fiche_salarie',return_value=None):
            self.assertIsNone(obtenir_fiche_detaillee(db,'NV999999'))
        db.execute.assert_not_called()

    def test_endpoint_detail_et_contrat_historique(self):
        app=FastAPI();app.include_router(fiches.router)
        app.dependency_overrides[get_db]=lambda:MagicMock()
        ancien={'salarie':{'id':7,'matricule':'NV000007','nom':'Exemple','prenom':'Test'},
                'affectations':[],'competences':[],'formations':[]}
        detail=deepcopy(ancien)
        detail['salarie'].update(date_naissance=None,genre=None,email=None,temps_travail_source=None)
        detail.update(date_reference=date(2026,10,29),affectations_actuelles=[],contrats=[],absences=[],evaluations=[],remunerations=[])
        FicheDetaillee.model_validate(detail)
        with patch.object(fiches,'obtenir_fiche_salarie',return_value=ancien),patch.object(fiches,'obtenir_fiche_detaillee',return_value=detail):
            statut,corps=asyncio.run(requete_asgi(app,'/api/fiches/NV000007'))
            self.assertEqual(statut,200)
            self.assertEqual(set(corps),{'salarie','affectations','competences','formations'})
            statut,corps=asyncio.run(requete_asgi(app,'/api/fiches/NV000007/detail'))
            self.assertEqual(statut,200)
            self.assertEqual(corps['date_reference'],'2026-10-29')
        with patch.object(fiches,'obtenir_fiche_detaillee',return_value=None):
            self.assertEqual(asyncio.run(requete_asgi(app,'/api/fiches/NV999999/detail'))[0],404)
            self.assertEqual(asyncio.run(requete_asgi(app,'/api/fiches/INVALIDE/detail'))[0],422)

    def test_erreurs_sql_ne_divulguent_pas_parametres(self):
        app=FastAPI();app.include_router(fiches.router);app.include_router(salaries.router)
        app.dependency_overrides[get_db]=lambda:MagicMock()
        with (patch.object(fiches,'obtenir_fiche_detaillee',side_effect=SQLAlchemyError('CONFIDENTIEL')),
              patch.object(salaries,'chercher_suggestions',side_effect=SQLAlchemyError('CONFIDENTIEL'))):
            for chemin in ('/api/fiches/NV000007/detail','/api/salaries/suggestions?q=JA'):
                statut,corps=asyncio.run(requete_asgi(app,chemin))
                self.assertEqual(statut,503)
                self.assertNotIn('CONFIDENTIEL',str(corps))

    def test_journal_acces_nominatif_filtre(self):
        filtre=FiltreAccesRH()
        for chemin,autorise in (('/api/salaries/suggestions?q=Jacques',False),
                                ('/api/fiches/NV000007/detail',False),('/api/health',True)):
            record=logging.LogRecord('uvicorn.access',logging.INFO,'',0,'%s %s %s %s %s',
                                     ('local','GET',chemin,'1.1',200),None)
            self.assertEqual(filtre.filter(record),autorise)
