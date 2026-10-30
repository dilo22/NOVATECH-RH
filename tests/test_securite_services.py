"""Services 2A sur un schema SQLite exclusivement en memoire.

Ces tests ne contactent pas PostgreSQL et ne pretendent pas verifier ses verrous
ou permissions. Les tests PostgreSQL isoles couvrent ces proprietes separement.
"""
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import io
import unittest

from sqlalchemy import create_engine, event, func, insert, select, update

from backend.app.securite.commun import ErreurSecurite, PolitiqueSecurite
from backend.app.securite.evenements import journaliser_evenement
from backend.app.securite.modeles import (
    evenements, metadata, permissions, profil_permissions, profils, sessions,
    tentatives, utilisateurs,
)
from backend.app.securite.sessions import (
    creer_session, empreinte_jeton, revoquer_session,
    revoquer_sessions_utilisateur, valider_session,
)
from backend.app.securite.tentatives import (
    cle_compte, cle_origine, enregistrer_echec, reinitialiser_tentatives,
    verifier_tentative,
)


class ServicesSecuriteTests(unittest.TestCase):
    def setUp(self):
        self.reference = datetime(2026, 10, 30, 12, tzinfo=timezone.utc)
        self.politique = PolitiqueSecurite(
            inactivite=timedelta(minutes=30), duree_maximale=timedelta(hours=8),
            max_echecs=5, fenetre_echecs=timedelta(minutes=15),
        )
        self.engine = create_engine("sqlite+pysqlite:///:memory:", hide_parameters=True)

        @event.listens_for(self.engine, "connect")
        def preparer(connexion, _):
            connexion.isolation_level = None
            connexion.execute("ATTACH DATABASE ':memory:' AS securite")
            connexion.execute("PRAGMA foreign_keys=ON")
            connexion.create_function("clock_timestamp", 0, lambda: self.reference.isoformat())

        @event.listens_for(self.engine, "begin")
        def commencer(connexion):
            connexion.exec_driver_sql("BEGIN")

        metadata.create_all(self.engine)
        self.connexion = self.engine.connect()
        self.transaction = self.connexion.begin()
        self.connexion.execute(insert(profils), [{"code": "administrateur"}, {"code": "lecture"}])
        self.connexion.execute(insert(permissions), [{"code": "rh.consulter"}, {"code": "utilisateurs.gerer"}])
        self.connexion.execute(insert(profil_permissions), [
            {"profil": "lecture", "permission": "rh.consulter"},
            {"profil": "administrateur", "permission": "rh.consulter"},
            {"profil": "administrateur", "permission": "utilisateurs.gerer"},
        ])
        self.connexion.execute(insert(utilisateurs), [
            {"id": 1, "identifiant": "fictif.un", "mot_de_passe": "empreinte_fictive",
             "profil": "lecture", "actif": True, "changement_requis": True, "cree_le": self.reference},
            {"id": 2, "identifiant": "fictif.deux", "mot_de_passe": "empreinte_fictive",
             "profil": "administrateur", "actif": True, "changement_requis": False, "cree_le": self.reference},
        ])

    def tearDown(self):
        if self.transaction.is_active:
            self.transaction.rollback()
        self.connexion.close()
        self.engine.dispose()

    def creer(self, identifiant=1):
        return creer_session(self.connexion, identifiant, self.politique)

    def test_jeton_aleatoire_uniquement_empreinte_en_base(self):
        premiere, seconde = self.creer(), self.creer()
        self.assertNotEqual(premiere.jeton, seconde.jeton)
        lignes = list(self.connexion.scalars(select(sessions.c.empreinte)))
        self.assertIn(sha256(premiere.jeton.encode("ascii")).hexdigest(), lignes)
        self.assertNotIn(premiere.jeton, lignes)
        self.assertNotIn(premiere.jeton, repr(premiere))
        self.assertEqual(premiere.expiration, self.reference + timedelta(hours=8))

    def test_session_valide_et_changement_obligatoire_conserve(self):
        identite = valider_session(self.connexion, self.creer().jeton, self.politique)
        self.assertEqual(identite.utilisateur_id, 1)
        self.assertEqual(identite.permissions, frozenset({"rh.consulter"}))
        self.assertTrue(identite.changement_requis)

    def test_jetons_invalides_et_inconnus_refuses(self):
        for jeton in (None, "", "NV000005", "a" * 42, "!" * 43, "_" * 43):
            with self.subTest(format=type(jeton).__name__), self.assertRaises(ErreurSecurite):
                valider_session(self.connexion, jeton, self.politique)
        with self.assertRaises(ErreurSecurite):
            valider_session(self.connexion, "A" * 43, self.politique)

    def test_inactivite_expire_exactement_a_30_minutes(self):
        creee = self.creer()
        self.reference += timedelta(minutes=30)
        with self.assertRaisesRegex(ErreurSecurite, "session_invalide"):
            valider_session(self.connexion, creee.jeton, self.politique)

    def test_activite_prolonge_inactivite_sans_prolonger_maximum(self):
        creee = self.creer()
        for _ in range(16):
            self.reference += timedelta(minutes=29)
            valider_session(self.connexion, creee.jeton, self.politique)
        self.reference = creee.expiration
        with self.assertRaises(ErreurSecurite):
            valider_session(self.connexion, creee.jeton, self.politique)
        self.assertEqual(self.connexion.scalar(select(sessions.c.expire_le)), creee.expiration.replace(tzinfo=None))

    def test_validation_sans_actualisation_n_eteint_pas_expiration(self):
        creee = self.creer()
        self.reference += timedelta(minutes=20)
        valider_session(self.connexion, creee.jeton, self.politique, actualiser=False)
        self.reference += timedelta(minutes=10)
        with self.assertRaises(ErreurSecurite):
            valider_session(self.connexion, creee.jeton, self.politique)

    def test_compte_desactive_refuse_creation_et_validation(self):
        creee = self.creer()
        self.connexion.execute(update(utilisateurs).where(utilisateurs.c.id == 1).values(actif=False))
        with self.assertRaises(ErreurSecurite):
            valider_session(self.connexion, creee.jeton, self.politique)
        with self.assertRaises(ErreurSecurite):
            self.creer()

    def test_permissions_et_profil_relus_sans_reconnexion(self):
        creee = self.creer()
        self.connexion.execute(update(utilisateurs).where(utilisateurs.c.id == 1).values(
            profil="administrateur", changement_requis=False))
        identite = valider_session(self.connexion, creee.jeton, self.politique)
        self.assertEqual(identite.profil, "administrateur")
        self.assertIn("utilisateurs.gerer", identite.permissions)
        self.assertFalse(identite.changement_requis)

    def test_revocation_individuelle_et_sessions_simultanees(self):
        premiere, seconde = self.creer(), self.creer()
        self.assertTrue(revoquer_session(self.connexion, premiere.jeton))
        self.assertFalse(revoquer_session(self.connexion, premiere.jeton))
        with self.assertRaises(ErreurSecurite):
            valider_session(self.connexion, premiere.jeton, self.politique)
        self.assertEqual(valider_session(self.connexion, seconde.jeton, self.politique).utilisateur_id, 1)
        self.assertFalse(revoquer_session(self.connexion, "A" * 43))

    def test_revocation_globale_ne_touche_pas_autre_compte(self):
        premiere, seconde, autre = self.creer(), self.creer(), self.creer(2)
        self.assertEqual(revoquer_sessions_utilisateur(self.connexion, 1, auteur_id=2), 2)
        for creee in (premiere, seconde):
            with self.assertRaises(ErreurSecurite):
                valider_session(self.connexion, creee.jeton, self.politique)
        self.assertEqual(valider_session(self.connexion, autre.jeton, self.politique).utilisateur_id, 2)

    def test_dates_incoherentes_refusees(self):
        creee = self.creer()
        self.connexion.execute(update(sessions).values(dernier_acces=self.reference + timedelta(minutes=1)))
        with self.assertRaises(ErreurSecurite):
            valider_session(self.connexion, creee.jeton, self.politique)

    def test_echec_journal_annule_creation_meme_exception_capturee(self):
        self.connexion.exec_driver_sql("CREATE TRIGGER securite.refuser_journal BEFORE INSERT ON evenements "
                                     "BEGIN SELECT RAISE(ABORT, 'journal indisponible'); END")
        with self.assertRaisesRegex(ErreurSecurite, "journal_indisponible"):
            self.creer()
        self.assertEqual(self.connexion.scalar(select(func.count()).select_from(sessions)), 0)
        self.connexion.execute(update(utilisateurs).where(utilisateurs.c.id == 1).values(changement_requis=False))
        self.assertFalse(self.connexion.scalar(select(utilisateurs.c.changement_requis).where(utilisateurs.c.id == 1)))

    def test_echec_journal_annule_revocation(self):
        creee = self.creer()
        self.connexion.exec_driver_sql("CREATE TRIGGER securite.refuser_journal BEFORE INSERT ON evenements "
                                     "BEGIN SELECT RAISE(ABORT, 'journal indisponible'); END")
        with self.assertRaises(ErreurSecurite):
            revoquer_session(self.connexion, creee.jeton)
        self.assertFalse(self.connexion.scalar(select(sessions.c.revoquee)))
        self.assertEqual(valider_session(self.connexion, creee.jeton, self.politique).utilisateur_id, 1)

    def test_journal_refuse_champs_et_valeurs_libres(self):
        demandes = [
            ("requete.RH", {}), ("session.creee", {"jeton": "secret_fictif"}),
            ("connexion.echec", {"motif": "NV000005"}),
            ("compte.initialise", {"profil": "nom_fictif"}),
            ("sessions.revoquees", {"nombre": True}),
            ("connexion.echec", {"motif": ["identifiants_invalides"]}),
        ]
        for action, changements in demandes:
            with self.subTest(action=action), self.assertRaises(ErreurSecurite):
                journaliser_evenement(self.connexion, action, changements=changements)
        self.assertEqual(self.connexion.scalar(select(func.count()).select_from(evenements)), 0)

    def test_journal_fixe_horloge_auteur_et_cible(self):
        journaliser_evenement(self.connexion, "compte.initialise", auteur_id=2, cible_id=2,
                             changements={"profil": "administrateur", "changement_requis": True})
        ligne = self.connexion.execute(select(evenements)).mappings().one()
        self.assertEqual((ligne["auteur_id"], ligne["cible_id"]), (2, 2))
        self.assertEqual(ligne["date_evenement"], self.reference.replace(tzinfo=None))

    def test_limite_cinq_echecs_et_expiration_fenetre(self):
        self.assertFalse(verifier_tentative(self.connexion, "fictif.un", self.politique).bloquee)
        for nombre in range(1, 6):
            etat = enregistrer_echec(self.connexion, "fictif.un", self.politique)
            self.assertEqual(etat.echecs, nombre)
            self.assertEqual(etat.bloquee, nombre == 5)
        self.assertEqual(enregistrer_echec(self.connexion, "fictif.un", self.politique).echecs, 5)
        self.assertTrue(verifier_tentative(self.connexion, "fictif.un", self.politique).bloquee)
        self.reference += timedelta(minutes=15)
        self.assertFalse(verifier_tentative(self.connexion, "fictif.un", self.politique).bloquee)
        self.assertEqual(enregistrer_echec(self.connexion, "fictif.un", self.politique).echecs, 1)

    def test_compteur_compte_et_origine_distincts_sans_identifiants_en_base(self):
        enregistrer_echec(self.connexion, " FICTIF.UN ", self.politique)
        self.assertEqual(verifier_tentative(self.connexion, "fictif.un", self.politique).echecs, 1)
        self.assertEqual(verifier_tentative(self.connexion, "fictif.deux", self.politique).echecs, 0)
        self.assertEqual(cle_origine("::1"), cle_origine("0:0:0:0:0:0:0:1"))
        self.assertNotEqual(cle_compte("fictif.un"), cle_origine("127.0.0.1"))
        self.assertEqual(list(self.connexion.scalars(select(tentatives.c.cle))), [cle_compte("fictif.un")])

    def test_reinitialisation_tentatives_et_compteur_incoherent(self):
        enregistrer_echec(self.connexion, "fictif.un", self.politique)
        reinitialiser_tentatives(self.connexion, "fictif.un")
        self.assertEqual(verifier_tentative(self.connexion, "fictif.un", self.politique).echecs, 0)
        enregistrer_echec(self.connexion, "fictif.un", self.politique)
        self.connexion.execute(update(tentatives).values(echecs=-1))
        with self.assertRaisesRegex(ErreurSecurite, "compteur_incoherent"):
            verifier_tentative(self.connexion, "fictif.un", self.politique)

    def test_transaction_exigee_et_absence_commit_implicite(self):
        self.creer()
        self.transaction.rollback()
        with self.assertRaisesRegex(ErreurSecurite, "TRANSACTION_REQUISE"):
            creer_session(self.connexion, 1, self.politique)
        self.assertEqual(self.connexion.scalar(select(func.count()).select_from(sessions)), 0)

    def test_aucun_secret_ou_identifiant_individuel_dans_sorties(self):
        sortie = io.StringIO()
        with redirect_stdout(sortie), redirect_stderr(sortie):
            creee = self.creer()
            valider_session(self.connexion, creee.jeton, self.politique)
            enregistrer_echec(self.connexion, "fictif.un", self.politique)
            try:
                journaliser_evenement(self.connexion, "session.creee", changements={"jeton": creee.jeton})
            except ErreurSecurite as erreur:
                self.assertNotIn(creee.jeton, str(erreur))
        self.assertEqual(sortie.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
