import io
import logging
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from backend.app.securite import mots_de_passe as service


class MotsDePasseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.secret = "Secret-fictif-uniquement-2A!"
        cls.empreinte = service.hacher_mot_de_passe(cls.secret)

    def test_hachage_reel_verification_et_mauvais_secret(self):
        self.assertTrue(service.verifier_mot_de_passe(self.secret, self.empreinte))
        self.assertFalse(service.verifier_mot_de_passe(self.secret + "x", self.empreinte))
        self.assertFalse(service.verifier_mot_de_passe(self.secret.lower(), self.empreinte))
        self.assertNotIn(self.secret, self.empreinte)

    def test_sel_individuel_et_parametres_enregistres(self):
        seconde = service.hacher_mot_de_passe(self.secret)
        self.assertNotEqual(seconde, self.empreinte)
        premiere_parties = self.empreinte.split("$")
        seconde_parties = seconde.split("$")
        self.assertEqual(premiere_parties[:6], ["scrypt", "v1", "131072", "8", "1", "32"])
        self.assertNotEqual(premiere_parties[6], seconde_parties[6])
        self.assertEqual(len(service._decoder_base64url(premiere_parties[6], 16)), 16)
        self.assertTrue(service.verifier_mot_de_passe(self.secret, seconde))

    def test_longueur_minimale_et_limite_avant_calcul(self):
        with patch.object(service.hashlib, "scrypt") as calcul:
            for secret in ("a" * 11, "a" * 1025, "\ud800" * 12, None, b"a" * 12):
                with self.subTest(type_secret=type(secret).__name__):
                    with self.assertRaises(service.ErreurMotDePasse):
                        service.hacher_mot_de_passe(secret)
            for limite in (None, True, 0, 11, 1025, "12"):
                with self.subTest(limite=limite):
                    with self.assertRaisesRegex(service.ErreurMotDePasse, "POLITIQUE"):
                        service.hacher_mot_de_passe(self.secret, min_longueur=limite)
            calcul.assert_not_called()

    def test_douze_caracteres_acceptes_et_aucune_normalisation(self):
        with patch.object(service.hashlib, "scrypt", return_value=b"x" * 32) as calcul:
            service.hacher_mot_de_passe("\u00e9" * 12)
            self.assertEqual(calcul.call_args.args[0], ("\u00e9" * 12).encode("utf-8"))
            service.hacher_mot_de_passe(" " * 12)
            self.assertEqual(calcul.call_args.args[0], b" " * 12)

    def test_empreintes_malformees_et_parametres_abusifs_refuses_sans_calcul(self):
        parties = self.empreinte.split("$")
        invalides = [None, b"hash", "", "x" * 129, self.empreinte + "$extra"]
        for position, valeur in ((0, "argon2"), (1, "v2"), (2, "1073741824"),
                                 (2, "0131072"), (2, "-1"), (3, "999999999"),
                                 (4, "1024"), (5, "65536"), (6, "!" * 22),
                                 (6, "A" * 21 + "B"), (7, "A" * 42 + "B"),
                                 (7, "A" * 43 + "=")):
            variante = parties.copy()
            variante[position] = valeur
            invalides.append("$".join(variante))
        with patch.object(service.hashlib, "scrypt") as calcul:
            for index, empreinte in enumerate(invalides):
                with self.subTest(cas=index):
                    self.assertFalse(service.verifier_mot_de_passe(self.secret, empreinte))
            calcul.assert_not_called()

    def test_secret_invalide_refuse_sans_calcul(self):
        with patch.object(service.hashlib, "scrypt") as calcul:
            for secret in (None, 42, b"secret", "x" * 1025, "\ud800"):
                with self.subTest(type_secret=type(secret).__name__):
                    self.assertFalse(service.verifier_mot_de_passe(secret, self.empreinte))
            calcul.assert_not_called()

    def test_comparaison_constante_et_limites_memoire(self):
        with patch.object(service.hmac, "compare_digest", wraps=service.hmac.compare_digest) as comparer:
            with patch.object(service.hashlib, "scrypt", return_value=b"x" * 32) as calcul:
                self.assertFalse(service.verifier_mot_de_passe(self.secret, self.empreinte))
            comparer.assert_called_once()
            self.assertEqual(len(comparer.call_args.args[0]), 32)
            self.assertEqual(len(comparer.call_args.args[1]), 32)
            self.assertEqual(calcul.call_args.kwargs["maxmem"], 256 * 1024 * 1024)

    def test_echecs_cryptographiques_fermes_sans_secret_dans_les_logs(self):
        sortie = io.StringIO()
        gestionnaire = logging.StreamHandler(sortie)
        journal = logging.getLogger()
        journal.addHandler(gestionnaire)
        try:
            for erreur in (ValueError, MemoryError, OverflowError):
                with self.subTest(erreur=erreur.__name__):
                    with patch.object(service.hashlib, "scrypt", side_effect=erreur(self.secret)):
                        with self.assertRaisesRegex(service.ErreurMotDePasse, "^HACHAGE_INDISPONIBLE$") as capture:
                            service.hacher_mot_de_passe(self.secret)
                        self.assertNotIn(self.secret, str(capture.exception))
                        self.assertFalse(service.verifier_mot_de_passe(self.secret, self.empreinte))
        finally:
            journal.removeHandler(gestionnaire)
        self.assertNotIn(self.secret, sortie.getvalue())
        self.assertNotIn(self.empreinte, sortie.getvalue())

    def test_deux_calculs_simultanes_maximum(self):
        verrou = threading.Lock()
        actifs = 0
        maximum = 0

        def calcul_fictif(*args, **kwargs):
            nonlocal actifs, maximum
            with verrou:
                actifs += 1
                maximum = max(maximum, actifs)
            try:
                time.sleep(0.03)
                return b"x" * 32
            finally:
                with verrou:
                    actifs -= 1

        with patch.object(service.hashlib, "scrypt", side_effect=calcul_fictif):
            with ThreadPoolExecutor(max_workers=5) as executeur:
                resultats = list(executeur.map(service.hacher_mot_de_passe, [self.secret] * 5))
        self.assertEqual(len(resultats), 5)
        self.assertEqual(maximum, 2)
        self.assertEqual(actifs, 0)


if __name__ == "__main__":
    unittest.main()
