import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from backend.app.db.configuration import charger_url_backend


class ConfigurationBackendTests(unittest.TestCase):
    def test_configuration_independante_des_identifiants_etl(self):
        with TemporaryDirectory() as repertoire:
            fichier = Path(repertoire) / '.env.backend'
            fichier.write_text('DB_HOST=localhost\nDB_PORT=5432\nDB_NAME=novatech\n'
                               'DB_USER=novatech_runtime\nDB_PASSWORD=secret_fictif\n')
            with patch.dict(os.environ, {'DB_USER': 'postgres', 'DB_PASSWORD': 'etl_fictif'}):
                url = charger_url_backend(fichier)
                self.assertEqual(url.username, 'novatech_runtime')
                self.assertEqual(url.password, 'secret_fictif')
                self.assertEqual(os.environ['DB_USER'], 'postgres')
                self.assertNotIn('secret_fictif', str(url))

    def test_configuration_absente_sans_repli(self):
        with TemporaryDirectory() as repertoire:
            with self.assertRaisesRegex(RuntimeError, 'manquante'):
                charger_url_backend(Path(repertoire) / 'absent')

    def test_compte_privilegie_refuse(self):
        with TemporaryDirectory() as repertoire:
            fichier = Path(repertoire) / 'config'
            fichier.write_text('DB_HOST=localhost\nDB_PORT=5432\nDB_NAME=novatech\n'
                               'DB_USER=postgres\nDB_PASSWORD=secret_fictif\n')
            with self.assertRaisesRegex(RuntimeError, 'novatech_runtime'):
                charger_url_backend(fichier)
