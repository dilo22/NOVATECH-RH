"""Contrôles réels explicites : python -B -m tools.controler_runtime_pg.

Aucune donnée RH écrite. Les écritures techniques fictives sont annulées.
Les séquences techniques peuvent avancer malgré l'annulation PostgreSQL.
Aucun contenu de fiche, mot de passe ou jeton n'est affiché.
"""
import asyncio
import json
import uuid
from unittest.mock import patch

from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from backend.app.db.session import DATABASE_URL, engine
from backend.app.main import app
from tools.verifier_securite_pg import verifier


async def requete(chemin, methode='GET', question=None):
    messages = []
    corps = json.dumps({'question': question}).encode() if question else b''

    async def recevoir():
        return {'type': 'http.request', 'body': corps, 'more_body': False}

    async def envoyer(message):
        messages.append(message)

    path, _, query = chemin.partition('?')
    await app({'type': 'http', 'asgi': {'version': '3.0', 'spec_version': '2.4'},
               'http_version': '1.1', 'method': methode, 'scheme': 'http',
               'path': path, 'query_string': query.encode(),
               'headers': [(b'content-type', b'application/json')], 'root_path': '',
               'server': ('127.0.0.1', 8000), 'client': ('127.0.0.1', 1)}, recevoir, envoyer)
    statut = next(m['status'] for m in messages if m['type'] == 'http.response.start')
    contenu = json.loads(b''.join(m.get('body', b'') for m in messages
                                 if m['type'] == 'http.response.body'))
    return statut, contenu


def controler():
    with engine.connect() as c:
        identite = tuple(c.execute(text("SELECT current_database(),inet_server_port(),current_user,current_setting('transaction_read_only')")).one())
        assert identite == ('novatech', 5432, 'novatech_runtime', 'on')
        rapport = verifier(c.connection.driver_connection)
        matricule = c.execute(text('SELECT matricule FROM rh.salaries ORDER BY matricule LIMIT 1')).scalar_one()
    # Connexion ponctuelle au même compte, sans mode readonly : les droits réels
    # doivent suffire à bloquer RH/DDL, indépendamment du garde-fou du moteur RH.
    technique = create_engine(DATABASE_URL, hide_parameters=True)
    refus = []
    try:
        with technique.connect() as c:
            transaction = c.begin()
            try:
                for instruction in (
                    'UPDATE rh.salaries SET nom=nom WHERE false',
                    'DELETE FROM rh.salaries WHERE false',
                    'UPDATE securite.evenements SET action=action WHERE false',
                    'DELETE FROM securite.evenements WHERE false',
                    'UPDATE securite.permissions SET code=code WHERE false',
                    'CREATE TABLE public.controle_runtime_interdit(id integer)',
                    'CREATE TABLE rh.controle_runtime_interdit(id integer)',
                    'CREATE TABLE securite.controle_runtime_interdit(id integer)',
                    'CREATE SCHEMA controle_runtime_interdit',
                ):
                    try:
                        with c.begin_nested():
                            c.execute(text(instruction))
                    except DBAPIError as erreur:
                        assert getattr(erreur.orig, 'sqlstate', None) == '42501'
                        refus.append(instruction.split()[0] + ' ' + instruction.split()[2 if instruction.startswith('CREATE') else 1])
                    else:
                        raise AssertionError('Opération interdite acceptée : ' + instruction.split()[0])
                nom = 'controle_' + uuid.uuid4().hex[:16]
                uid = c.execute(text("INSERT INTO securite.utilisateurs(identifiant,mot_de_passe,profil) VALUES (:nom,'fictif_non_utilisable','lecture') RETURNING id"), {'nom': nom}).scalar_one()
                c.execute(text("UPDATE securite.utilisateurs SET profil='lecture_ecriture' WHERE id=:id"), {'id': uid})
                empreinte = uuid.uuid4().hex + uuid.uuid4().hex
                c.execute(text("INSERT INTO securite.sessions(empreinte,utilisateur_id,expire_le) VALUES (:empreinte,:id,clock_timestamp()+interval '1 minute')"), {'empreinte': empreinte, 'id': uid})
                c.execute(text('UPDATE securite.sessions SET revoquee=true WHERE utilisateur_id=:id'), {'id': uid})
                assert c.execute(text('SELECT revoquee FROM securite.sessions WHERE utilisateur_id=:id'), {'id': uid}).scalar_one()
                c.execute(text("INSERT INTO securite.tentatives(cle,echecs) VALUES (:nom,1)"), {'nom': nom})
                c.execute(text('UPDATE securite.tentatives SET echecs=2 WHERE cle=:nom'), {'nom': nom})
                c.execute(text("INSERT INTO securite.evenements(auteur_id,action,cible_id) VALUES (:id,'controle_transaction_annulee',:id)"), {'id': uid})
                assert c.execute(text('SELECT count(*) FROM securite.profil_permissions')).scalar_one() == 5
                c.execute(text('DELETE FROM securite.tentatives WHERE cle=:nom'), {'nom': nom})
                c.execute(text('DELETE FROM securite.sessions WHERE utilisateur_id=:id'), {'id': uid})
            finally:
                transaction.rollback()
            assert c.execute(text('SELECT count(*) FROM securite.utilisateurs WHERE identifiant=:nom'), {'nom': nom}).scalar_one() == 0
            assert c.execute(text('SELECT count(*) FROM securite.evenements WHERE auteur_id=:id'), {'id': uid}).scalar_one() == 0
    finally:
        technique.dispose()
    endpoints = [
        '/api/health', '/api/salaries?taille=1', '/api/salaries/suggestions?q=NV&limite=1',
        '/api/fiches/' + matricule, '/api/fiches/' + matricule + '/detail',
        '/api/statistiques', '/api/statistiques/sites', '/api/statistiques/departements',
        '/api/organisation/sites', '/api/organisation/departements', '/api/organisation/postes',
        '/api/formations/catalogue', '/api/formations/suivies', '/api/formations/statistiques',
    ] + ['/api/explorateur/' + r + '?taille=1' for r in
         ('salaries', 'sites', 'departements', 'formations', 'competences', 'anomalies')]
    for chemin in endpoints:
        statut, _ = asyncio.run(requete(chemin))
        assert statut == 200, 'Endpoint en échec : ' + chemin.split('?')[0]
    statut, _ = asyncio.run(requete('/api/explorateur/anomalies/export?format=csv'))
    assert statut == 403, 'Export anomalies non refusé'
    questions = (
        'Quels salariés travaillent en Informatique et possèdent la compétence SQL ?',
        'Combien de salariés en CDI travaillent en Finance ?',
        'Quels salariés possèdent SQL au niveau 4 ou supérieur ?',
        'Combien de salariés du département Maintenance ont suivi une formation ?',
        'Quels salariés travaillent à Toulon et possèdent Python ?',
        'Combien de salariés en CDI possèdent la compétence Logistique ?',
    )
    with patch('backend.app.api.assistant.poser_question', side_effect=AssertionError('Ollama interdit')), patch('backend.app.services.assistant_execution.classifier_question', side_effect=AssertionError('Classificateur interdit')):
        for question in questions:
            statut, resultat = asyncio.run(requete('/api/assistant/question', 'POST', question))
            assert statut == 200 and resultat['modele'] == 'PostgreSQL', 'Recherche multicritère en échec'
    with engine.connect() as c:
        verifier(c.connection.driver_connection)
    return {'identite_backend': identite, 'schemas': rapport['schemas'],
            'controles_refus_reels': len(refus), 'ecritures_techniques_annulees': True,
            'endpoints_rh_reussis': len(endpoints), 'export_anomalies_refuse': True,
            'recherches_multicriteres_postgresql': len(questions), 'ollama_appele': False,
            'empreintes_rh_inchangees': True}


if __name__ == '__main__':
    print(json.dumps(controler(), ensure_ascii=True, indent=2))
