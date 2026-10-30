import asyncio
import csv
from dataclasses import replace
import io
import unittest
from unittest.mock import patch
from fastapi import FastAPI, HTTPException
from sqlalchemy import create_engine,text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from backend.app.services import explorateur as service
from backend.app.api import explorateur as api
from backend.app.db.session import get_db
from test_etape76_backend import requete_asgi


class ExplorateurBackendTests(unittest.TestCase):
    def setUp(self):
        self.m=create_engine('sqlite://',connect_args={'check_same_thread':False})
        self.addCleanup(self.m.dispose)
        self.c=self.m.connect();self.addCleanup(self.c.close)
        self.c.exec_driver_sql("ATTACH DATABASE ':memory:' AS rh")
        brute=self.c.connection.driver_connection
        brute.create_function('current_date',0,lambda:'2026-10-29')
        brute.create_function('concat_ws',-1,lambda sep,*v:sep.join(str(x) for x in v if x is not None))
        for ddl in (
            'salaries(id integer,matricule text,nom text,prenom text,date_embauche text,statut_source text,email text)',
            'sites(code_site text,ville text,region text)', 'departements(code_departement text,libelle text)',
            'metiers(code_metier text,intitule text)', 'postes(code_poste text,code_metier text)',
            'occupations_postes(salarie_id integer,code_poste text,date_debut text,date_fin text)',
            'affectations(id integer,salarie_id integer,code_site text,code_departement text,date_debut text,date_fin text)',
            'competences(id integer,libelle text)', 'salarie_competences(id integer,salarie_id integer,competence_id integer,niveau integer,validation text,date_evaluation text)',
            'catalogue_formations(id integer,intitule text)',
            'formations_suivies(id integer,salarie_id integer,formation_id integer,date_formation text,date_expiration text,resultat text,organisme text)',
            'lots_import(id integer,nom_fichier text,statut text)',
            'anomalies_import(id integer,lot_import_id integer,id_incident_source text,matricule_source text,type_anomalie text,statut text,date_signalement text,feuille_source text,numero_ligne integer,detectee_le text,details text)',
        ):self.c.exec_driver_sql('CREATE TABLE rh.'+ddl)
        for i in range(1,31):
            self.ins('salaries',(i,f'NV{i:06}','=FORMULE' if i==1 else f'Nom{i:02}','Test','2020-01-01','Actif','SECRET'))
        self.ins('sites',('T','Toulon','Sud'));self.ins('sites',('P','Paris','Nord'))
        self.ins('departements',('F','Finance'));self.ins('departements',('M','Maintenance'))
        self.ins('metiers',('ME','Analyste'));self.ins('postes',('PO','ME'))
        self.ins('occupations_postes',(1,'PO','2020-01-01',None))
        for ligne in ((1,1,'T','F','2020-01-01',None),(2,1,'T','F','2020-01-01',None),
                      (3,2,'P','F','2020-01-01',None),(4,2,'T','M','2020-01-01',None),
                      (5,3,'T','F','2010-01-01','2015-01-01')):self.ins('affectations',ligne)
        self.ins('competences',(1,'SQL'));self.ins('competences',(2,'Python'))
        self.ins('salarie_competences',(1,1,1,4,'Valide','2026-01-01'));self.ins('salarie_competences',(2,2,2,2,'En attente','2026-01-01'))
        self.ins('catalogue_formations',(1,'SQL analytique'))
        self.ins('formations_suivies',(1,1,1,'2026-01-01',None,'Reussie','Interne'))
        self.ins('lots_import',(1,'rapport.csv','historique_reconstitue'))
        self.ins('anomalies_import',(1,1,'INC','NV000001','rejet','a_analyser',None,'Personnel',2,'2026-01-01','SECRET'))
        self.c.commit()
        # Seule la projection PostgreSQL string_agg du salarié est remplacée
        # dans SQLite. Filtres EXISTS, compteurs, tri et pagination sont réels.
        spec=service.RUBRIQUES['salaries']
        source="SELECT s.id AS _id,s.matricule,s.nom,s.prenom,s.date_embauche,s.statut_source,'' AS sites_actuels,'' AS departements_actuels,'' AS metiers_actuels,'' AS affectations_actuelles FROM rh.salaries s"
        self.patch=patch.dict(service.RUBRIQUES,{'salaries':replace(spec,source=source)})
        self.patch.start();self.addCleanup(self.patch.stop)
        self.db=Session(self.c);self.addCleanup(self.db.close)

    def ins(self,table,valeurs):
        p={f'p{i}':v for i,v in enumerate(valeurs)}
        self.c.execute(text(f"INSERT INTO rh.{table} VALUES ({','.join(':'+k for k in p)})"),p)

    def test_six_rubriques_compteurs_et_confidentialite(self):
        for rubrique,total in zip(service.RUBRIQUES,(30,2,2,1,2,1)):
            with self.subTest(rubrique=rubrique):
                d=service.consulter(self.db,rubrique,taille=1)
                self.assertEqual(d['total'],total);self.assertEqual(d['filtres'],total)
                self.assertEqual(len(d['resultats']),1)
                self.assertNotIn('SECRET',str(d));self.assertNotIn('details',str(d['colonnes']))
                self.assertEqual(d['export_autorise'],rubrique!='anomalies')

    def test_pagination_tri_recherche_vide(self):
        a=service.consulter(self.db,'salaries',taille=10,tri='matricule',sens='desc')
        self.assertEqual(a['resultats'][0]['matricule'],'NV000030')
        b=service.consulter(self.db,'salaries',page=2,taille=10,tri='matricule',sens='desc')
        self.assertEqual(b['resultats'][0]['matricule'],'NV000020')
        self.assertEqual(service.consulter(self.db,'salaries',q='Nom10')['filtres'],1)
        vide=service.consulter(self.db,'salaries',q='introuvable')
        self.assertEqual(vide['total'],30);self.assertEqual(vide['filtres'],0);self.assertEqual(vide['resultats'],[])
        self.assertEqual(service.consulter(self.db,'salaries',page=100)['resultats'],[])

    def test_filtres_multicriteres_meme_affectation_et_metier(self):
        d=service.consulter(self.db,'salaries',filtres={'site':'T','departement':'F'})
        self.assertEqual(d['filtres'],1)
        d=service.consulter(self.db,'salaries',filtres={'site':'T','departement':'F','periode':'historique'})
        self.assertEqual(d['filtres'],2)
        self.assertEqual(service.consulter(self.db,'salaries',filtres={'metier':'ME'})['filtres'],1)
        self.assertEqual(service.consulter(self.db,'competences',filtres={'competence':1,'niveau':4,'validation':'Valide'})['filtres'],1)
        self.assertEqual(service.consulter(self.db,'formations',filtres={'resultat':'Reussie','organisme':'Interne'})['filtres'],1)
        self.assertEqual(service.consulter(self.db,'anomalies',filtres={'statut':'a_analyser','feuille':'Personnel'})['filtres'],1)

    def test_endpoints_validation_et_injection(self):
        app=FastAPI();app.include_router(api.router);app.dependency_overrides[get_db]=lambda:self.db
        for chemin,code in (
            ('/api/explorateur/salaries?taille=2',200),('/api/explorateur/competences?niveau=4',200),
            ('/api/explorateur/salaries?page=0',422),('/api/explorateur/salaries?taille=101',422),
            ('/api/explorateur/salaries?tri=email',422),('/api/explorateur/salaries?inconnu=1',422),
            ('/api/explorateur/sites?metier=ME',422),('/api/explorateur/competences?niveau=8',422),
            ('/api/explorateur/salaries?q=a&q=b',422),('/api/explorateur/inconnue',422),
        ):
            with self.subTest(chemin=chemin):self.assertEqual(asyncio.run(requete_asgi(app,chemin))[0],code)
        with self.assertRaises(ValueError):service.preparer('salaries',tri='nom; DROP TABLE rh.salaries')

    def test_exports_csv_xlsx_et_formules(self):
        async def lire(reponse):
            return b''.join([bloc async for bloc in reponse.body_iterator])
        p=dict(page=1,taille=1,q='',tri='matricule',sens='asc',filtres={})
        for format in ('csv','xlsx'):
            with self.subTest(format=format):
                reponse=api.exporter('salaries',format,p,self.db)
                contenu=asyncio.run(lire(reponse))
                if format=='csv':lignes=list(csv.reader(io.StringIO(contenu.decode('utf-8-sig')),delimiter=';'))
                else:
                    from openpyxl import load_workbook
                    classeur=load_workbook(io.BytesIO(contenu),read_only=True)
                    lignes=list(classeur.active.values);classeur.close()
                self.assertEqual(len(lignes),31)
                self.assertEqual(lignes[1][1],"'=FORMULE")
                self.assertNotIn('SECRET',str(lignes));self.assertNotIn('email',str(lignes[0]))
        with self.assertRaises(HTTPException) as e:api.exporter('anomalies','csv',p,self.db)
        self.assertEqual(e.exception.status_code,403)
        for valeur in ('=1+1',' +CMD','@A','\t=1'):
            self.assertTrue(str(api.cellule_export(valeur)).startswith("'"))

    def test_erreur_backend_explicitement_503(self):
        app=FastAPI();app.include_router(api.router);app.dependency_overrides[get_db]=lambda:self.db
        with patch.object(api,'consulter',side_effect=SQLAlchemyError('DONNEES_CONFIDENTIELLES')):
            code,corps=asyncio.run(requete_asgi(app,'/api/explorateur/salaries'))
        self.assertEqual(code,503);self.assertNotIn('CONFIDENTIELLES',str(corps))
