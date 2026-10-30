"""Tests non destructifs du lancement : aucune installation ni écriture PostgreSQL."""
import json
import importlib
import io
import os
from pathlib import Path
import shutil
import socket
import subprocess
from types import SimpleNamespace
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from contextlib import redirect_stdout, redirect_stderr
import uuid
import xml.etree.ElementTree as ET

from backend.app.db import controle_runtime as control
from backend.controle_windows import ErreurWindows


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts' / 'windows'


def powershell(script):
    return subprocess.run(
        ['powershell.exe', '-NoLogo', '-NoProfile', '-NonInteractive', '-Command', script],
        capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=15,
    )


def etat_fictif_valide():
    return {
        'identity': {'database': 'novatech', 'port': 5432,
                     'server_address': '::1',
                     'username': 'novatech_runtime', 'version': 180006,
                     'read_only': 'on', 'superuser': False, 'createdb': False,
                     'createrole': False, 'replication': False, 'bypassrls': False},
        'memberships': ['novatech_runtime'],
        'database_rights': {'connect': True, 'create': False},
        'schemas': [dict(name=name, owner='novatech_migration' if name == 'securite' else 'postgres',
                         usage=True, create=False) for name in ('public', 'rh', 'securite')],
        'tables': [dict(schema=schema, name=table, owner='postgres',
                        rights=sorted(control.droits_attendus(schema, table)), grants=[], column_grants=[],
                        column_rights=['INSERT', 'UPDATE'] if table in ('utilisateurs', 'sessions', 'tentatives')
                        else ['INSERT'] if table == 'evenements' else [])
                   for schema, names in (('rh', control.TABLES_RH),
                                         ('securite', control.COLONNES_SECURITE)) for table in names],
        'columns': [dict(table_name=table, column_name=column)
                    for table, columns in control.COLONNES_SECURITE.items() for column in columns],
        'sequences': [dict(name=name, owner='novatech_migration', rights=['USAGE', 'SELECT'], grants=[])
                      for name in ('utilisateurs_id_seq', 'evenements_id_seq')],
        'rh_sequences': [],
        'migrations': [2], 'profiles': list(control.PROFILS),
        'permissions': list(control.PERMISSIONS), 'assignments': list(control.ATTRIBUTIONS),
    }


class ControleRuntimeTests(unittest.TestCase):
    def test_etat_conforme_accepte_sans_contenu_rh_ni_secret(self):
        result = control.valider_etat_runtime(etat_fictif_valide())
        self.assertEqual(result['compte'], 'novatech_runtime')
        self.assertEqual(result['tables_rh'], 19)
        self.assertEqual(result['tables_securite'], 8)
        self.assertEqual(result['migration'], 2)
        self.assertNotIn('mot_de_passe', json.dumps(result))

    def test_mauvaise_cible_ou_transaction_ecriture_refusee(self):
        for key, value in (('database', 'autre'), ('port', 5433), ('username', 'postgres'),
                           ('version', 140000), ('read_only', 'off')):
            with self.subTest(key=key):
                state = etat_fictif_valide()
                state['identity'][key] = value
                with self.assertRaisesRegex(control.ErreurControleRuntime, 'IDENTITE_SQL_INCORRECTE'):
                    control.valider_etat_runtime(state)

    def test_attributs_privilegies_et_appartenance_interdits(self):
        for key in ('superuser', 'createdb', 'createrole', 'replication', 'bypassrls'):
            with self.subTest(attribute=key):
                state = etat_fictif_valide()
                state['identity'][key] = True
                with self.assertRaisesRegex(control.ErreurControleRuntime, 'ROLE_PRIVILEGIE'):
                    control.valider_etat_runtime(state)
        state = etat_fictif_valide()
        state['memberships'].append('pg_read_all_data')
        with self.assertRaisesRegex(control.ErreurControleRuntime, 'APPARTENANCE_INTERDITE'):
            control.valider_etat_runtime(state)

    def test_serveur_postgresql_non_local_et_sequences_rh_refuses(self):
        for address in ('192.0.2.1', 'invalide', None):
            with self.subTest(address=address):
                state = etat_fictif_valide()
                state['identity']['server_address'] = address
                with self.assertRaisesRegex(control.ErreurControleRuntime, 'HOTE_POSTGRESQL_NON_LOCAL'):
                    control.valider_etat_runtime(state)
        state = etat_fictif_valide()
        state['rh_sequences'] = [{'name': 'salaries_id_seq'}]
        with self.assertRaisesRegex(control.ErreurControleRuntime, 'DROITS_SEQUENCES_RH_INTERDITS'):
            control.valider_etat_runtime(state)

    def test_create_base_et_schemas_refuses(self):
        state = etat_fictif_valide()
        state['database_rights']['create'] = True
        with self.assertRaisesRegex(control.ErreurControleRuntime, 'DROITS_BASE_INCORRECTS'):
            control.valider_etat_runtime(state)
        for schema in ('public', 'rh', 'securite'):
            with self.subTest(schema=schema):
                state = etat_fictif_valide()
                next(r for r in state['schemas'] if r['name'] == schema)['create'] = True
                with self.assertRaisesRegex(control.ErreurControleRuntime, 'DROITS_SCHEMAS_INCORRECTS'):
                    control.valider_etat_runtime(state)

    def test_ecritures_rh_colonnes_grant_option_et_propriete_refusees(self):
        original = next(r for r in etat_fictif_valide()['tables'] if r['name'] == 'salaries')
        for column, value in (('rights', ['SELECT', 'UPDATE']), ('column_rights', ['UPDATE']),
                              ('column_grants', ['SELECT']),
                              ('grants', ['SELECT']), ('owner', 'novatech_runtime')):
            with self.subTest(privilege=column):
                state = etat_fictif_valide()
                row = next(r for r in state['tables'] if r['name'] == 'salaries')
                row[column] = value
                with self.assertRaisesRegex(control.ErreurControleRuntime, 'PRIVILEGES_RH_INCORRECTS'):
                    control.valider_etat_runtime(state)
        self.assertEqual(original['rights'], ['SELECT'])

    def test_catalogue_et_audit_non_modifiables(self):
        for table in ('evenements', 'permissions', 'profils', 'profil_permissions', 'migrations'):
            with self.subTest(table=table):
                state = etat_fictif_valide()
                next(r for r in state['tables'] if r['name'] == table)['rights'].append('UPDATE')
                with self.assertRaisesRegex(control.ErreurControleRuntime, 'PRIVILEGES_TECHNIQUES_INCORRECTS'):
                    control.valider_etat_runtime(state)
        state = etat_fictif_valide()
        next(r for r in state['tables'] if r['name'] == 'sessions')['rights'].remove('INSERT')
        with self.assertRaisesRegex(control.ErreurControleRuntime, 'PRIVILEGES_TECHNIQUES_INCORRECTS'):
            control.valider_etat_runtime(state)

    def test_sequences_setval_et_grant_option_refuses(self):
        for column, value in (('rights', ['USAGE', 'SELECT', 'UPDATE']), ('grants', ['USAGE'])):
            with self.subTest(privilege=column):
                state = etat_fictif_valide()
                state['sequences'][0][column] = value
                with self.assertRaisesRegex(control.ErreurControleRuntime, 'DROITS_SEQUENCES_INCORRECTS'):
                    control.valider_etat_runtime(state)

    def test_tables_colonnes_migration_et_referentiel_exacts(self):
        for change, code in (
            (lambda s: s['tables'].pop(), 'TABLES_INCOMPLETES'),
            (lambda s: s['columns'].pop(), 'STRUCTURES_SECURITE_INCOMPLETES'),
            (lambda s: s['migrations'].append(3), 'MIGRATION_INCOMPATIBLE'),
            (lambda s: s['assignments'].append(('lecture', 'utilisateurs.gerer')), 'REFERENTIEL_SECURITE_INCORRECT'),
        ):
            state = etat_fictif_valide()
            change(state)
            with self.assertRaisesRegex(control.ErreurControleRuntime, code):
                control.valider_etat_runtime(state)


class LancementBackendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.launcher = importlib.import_module('backend.lancement_backend')

    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.secret = 'SECRET_FICTIF_JAMAIS_AFFICHER'

    def configuration(self, **changes):
        fields = dict(DB_HOST='localhost', DB_PORT='5432', DB_NAME='novatech',
                      DB_USER='novatech_runtime', DB_PASSWORD=self.secret)
        fields.update(changes)
        (self.root / '.env.backend').write_text(
            ''.join(f'{name}={value}\n' for name, value in fields.items()), encoding='utf-8')

    def test_configuration_absente_sans_repli_etl_ou_environnement(self):
        # Les identifiants historiques ne doivent jamais secourir le backend.
        (self.root / '.env').write_text('DB_USER=postgres\nDB_PASSWORD=' + self.secret)
        with patch.dict(os.environ, {'DB_USER': 'postgres', 'DB_PASSWORD': self.secret}):
            with self.assertRaises(self.launcher.ErreurLancement) as caught:
                self.launcher.charger_configuration(self.root)
        self.assertNotIn(self.secret, str(caught.exception))

    def test_configuration_runtime_valide_sans_secret_affiche(self):
        self.configuration()
        with patch.dict(os.environ, {'DB_USER': 'postgres', 'DB_PASSWORD': 'secret_etl_fictif'}):
            url = self.launcher.charger_configuration(self.root)
        self.assertEqual(url.username, 'novatech_runtime')
        self.assertEqual(url.database, 'novatech')
        self.assertEqual(url.port, 5432)
        self.assertEqual(url.password, self.secret)
        self.assertNotIn(self.secret, str(url))

    def test_configuration_invalide_ou_privilegiee_refusee(self):
        for fields in ({'DB_USER': 'postgres'}, {'DB_NAME': 'autre_base'},
                       {'DB_PORT': '5433'}, {'DB_PORT': 'invalide'},
                       {'DB_HOST': 'serveur-externe.invalid'}, {'DB_PASSWORD': ''}):
            with self.subTest(fields=list(fields)):
                self.configuration(**fields)
                with self.assertRaises(self.launcher.ErreurLancement) as caught:
                    self.launcher.charger_configuration(self.root)
                self.assertNotIn(self.secret, str(caught.exception))

    def test_prerequis_virtualenv_absent_refuse(self):
        with self.assertRaises(self.launcher.ErreurLancement):
            self.launcher.verifier_prerequis(self.root)

    @unittest.skipUnless(os.name == 'nt', 'Prérequis Windows')
    def test_prerequis_dependance_absente_refuse(self):
        interpreter = self.root / '.venv' / 'Scripts' / 'python.exe'
        interpreter.parent.mkdir(parents=True)
        interpreter.touch()
        with patch.object(self.launcher.sys, 'prefix', str(self.root / '.venv')), \
                patch.object(self.launcher.importlib.util, 'find_spec', return_value=None):
            with self.assertRaisesRegex(self.launcher.ErreurLancement, 'DEPENDANCE_ABSENTE'):
                self.launcher.verifier_prerequis(self.root)

    def test_reservation_exclusive_et_port_d_un_autre_processus(self):
        # Port choisi par l'OS et conservé pendant le refus : aucun contact 8000.
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as occupied:
            occupied.bind(('127.0.0.1', 0))
            occupied.listen(2)
            port = occupied.getsockname()[1]
            with self.assertRaises(self.launcher.ErreurLancement):
                self.launcher.reserver_port(port)
            self.assertEqual(occupied.getsockname(), ('127.0.0.1', port))
            if os.name == 'nt':
                owners = self.launcher.proprietaires_port(port)
                self.assertTrue(any(owner['pid'] == os.getpid() for owner in owners))
        # Le même port redevient disponible après la fermeture de notre socket.
        with self.launcher.reserver_port(port) as reserved:
            self.assertEqual(reserved.getsockname(), ('127.0.0.1', port))
            with self.assertRaises(self.launcher.ErreurLancement):
                self.launcher.reserver_port(port)

    @unittest.skipUnless(os.name == 'nt', 'Verrou local Windows')
    def test_verrou_instance_refuse_double_demarrage_et_se_libere(self):
        with self.launcher.VerrouInstance(self.root, 48913):
            with self.assertRaises(ErreurWindows):
                with self.launcher.VerrouInstance(self.root, 48913):
                    self.fail('Verrou dupliqué acquis')
        with self.launcher.VerrouInstance(self.root, 48913):
            pass

    @unittest.skipUnless(os.name == 'nt', 'Canal coopératif Windows')
    def test_evenement_local_transmet_uniquement_la_demande_cooperative(self):
        from backend.controle_windows import EvenementLocal
        # Nom aléatoire distinct de tous les événements d'instances réelles.
        name = 'Local\\NOVATECH_RH_Test_' + uuid.uuid4().hex
        with EvenementLocal(name, creer=True) as receiver:
            self.assertFalse(receiver.attendre(0))
            with EvenementLocal(name) as sender:
                sender.demander()
            self.assertTrue(receiver.attendre(0))

    def test_arret_instance_non_geree_refuse_avant_ouverture_canal(self):
        with patch.object(self.launcher, 'examiner_instance',
                          return_value=(None, [{'pid': 12345, 'adresse': '127.0.0.1:48915'}], False)), \
                patch('backend.controle_windows.EvenementLocal',
                      side_effect=AssertionError('Canal externe touché')):
            with self.assertRaisesRegex(self.launcher.ErreurLancement, 'ARRET_REFUSE_INSTANCE_NON_GEREE'):
                self.launcher.arreter(SimpleNamespace(port=48915), 0.1)

    def test_cli_erreur_inattendue_expurgee_sans_traceback(self):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(self.launcher, 'verifier_prerequis', return_value=None), \
                patch.object(self.launcher, 'charger_configuration',
                             side_effect=ValueError(self.secret)), \
                patch.object(self.launcher.EtatLocal, 'preparer', return_value=None), \
                patch.object(self.launcher, 'preparer_journal', return_value=None), \
                patch.object(self.launcher, '_journal', None), \
                redirect_stdout(out), redirect_stderr(err):
            code = self.launcher.main(['start', '--port', '48914', '--state-dir', str(self.root / 'etat')])
        self.assertNotEqual(code, 0)
        output = out.getvalue() + err.getvalue()
        self.assertNotIn(self.secret, output)
        self.assertNotIn('Traceback', output)


@unittest.skipUnless(os.name == 'nt', 'Scripts du Planificateur Windows')
class TacheWindowsTests(unittest.TestCase):
    def test_syntaxe_des_scripts_sans_execution(self):
        script = r'''
        $errorsFound = @()
        Get-ChildItem -LiteralPath 'scripts/windows' -Filter '*.ps1' | ForEach-Object {
            $tokens = $null
            $parseErrors = $null
            $null = [System.Management.Automation.Language.Parser]::ParseFile(
                $_.FullName, [ref]$tokens, [ref]$parseErrors)
            foreach ($problem in $parseErrors) { $errorsFound += $_.Name }
        }
        ConvertTo-Json -InputObject @($errorsFound)
        '''
        result = powershell(script)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout), [])

    def test_definition_utilisateur_courant_sans_arret_force(self):
        result = powershell(r'''
        . './scripts/windows/TacheBackend.Commun.ps1'
        $definition = Get-NovaTaskDefinition -TaskName 'NOVATECH RH - Test sans installation'
        [Console]::Out.Write($definition.Xml)
        ''')
        self.assertEqual(result.returncode, 0)
        document = ET.fromstring(result.stdout)
        ns = {'t': 'http://schemas.microsoft.com/windows/2004/02/mit/task'}
        def value(path):
            return document.find(path, ns).text
        self.assertEqual(value('t:Settings/t:MultipleInstancesPolicy'), 'IgnoreNew')
        self.assertEqual(value('t:Settings/t:ExecutionTimeLimit'), 'PT0S')
        self.assertEqual(value('t:Settings/t:AllowHardTerminate'), 'false')
        self.assertEqual(value('t:Settings/t:RunOnlyIfNetworkAvailable'), 'false')
        self.assertEqual(value('t:Principals/t:Principal/t:RunLevel'), 'LeastPrivilege')
        self.assertEqual(value('t:Principals/t:Principal/t:LogonType'), 'InteractiveToken')
        sid = value('t:Principals/t:Principal/t:UserId')
        self.assertRegex(sid, r'^S-1-5-')
        self.assertEqual(value('t:Triggers/t:LogonTrigger/t:UserId'), sid)
        self.assertEqual(Path(value('t:Actions/t:Exec/t:WorkingDirectory')), ROOT)
        arguments = value('t:Actions/t:Exec/t:Arguments')
        self.assertIn('Executer-Backend.ps1', arguments)
        self.assertIn('-WindowStyle Hidden', arguments)
        self.assertNotIn('--reload', arguments)
        self.assertNotIn('DB_PASSWORD', arguments)
        self.assertNotIn('DB_USER', arguments)

    def test_whatif_installation_desinstallation_sans_acces_planificateur(self):
        # Une copie fictive évite toute dépendance aux identifiants locaux et
        # interdit explicitement l'accès COM du Planificateur dans ce processus.
        with TemporaryDirectory() as directory:
            root = Path(directory)
            scripts = root / 'scripts' / 'windows'
            scripts.mkdir(parents=True)
            for source in SCRIPTS.glob('*.ps1'):
                shutil.copyfile(source, scripts / source.name)
            (root / '.venv' / 'Scripts').mkdir(parents=True)
            (root / '.venv' / 'Scripts' / 'python.exe').touch()
            (root / 'backend').mkdir()
            (root / 'backend' / 'lancement_backend.py').touch()
            sentinel = 'SECRET_FICTIF_JAMAIS_AFFICHER'
            (root / '.env.backend').write_text(sentinel)
            # Les chemins proviennent exclusivement du TemporaryDirectory.
            quoted = str(scripts).replace("'", "''")
            result = powershell(r'''
            function global:New-Object { throw 'ACCES_COM_INTERDIT_DANS_CE_TEST' }
            & (Join-Path 'REPLACE_PATH' 'Installer-TacheBackend.ps1') -WhatIf
            & (Join-Path 'REPLACE_PATH' 'Desinstaller-TacheBackend.ps1') -WhatIf
            '''.replace('REPLACE_PATH', quoted))
            self.assertEqual(result.returncode, 0)
            self.assertNotIn('ACCES_COM_INTERDIT_DANS_CE_TEST', result.stdout + result.stderr)
            self.assertNotIn(sentinel, result.stdout + result.stderr)
            self.assertEqual((root / '.env.backend').read_text(), sentinel)
