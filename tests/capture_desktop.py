"""Captures reproductibles avec données fictives, sans appel API réel."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys
from pathlib import Path
from contextlib import ExitStack
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFontDatabase, QFont
from desktop.main import FenetrePrincipale
from test_desktop_workers import ReseauSimule, attendre_qt


def capturer(prefixe, tailles=((1280, 800),)):
    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    # Le plugin offscreen Windows n'énumère pas toujours les polices système.
    polices = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    for nom in ("segoeui.ttf", "segoeuib.ttf", "seguisb.ttf"):
        if (polices / nom).exists():
            QFontDatabase.addApplicationFont(str(polices / nom))
    app.setFont(QFont("Segoe UI", 10))
    app.setQuitOnLastWindowClosed(False)
    destination = Path(__file__).resolve().parents[1] / "docs" / "ui"
    destination.mkdir(parents=True, exist_ok=True)
    with ExitStack() as stack:
        ReseauSimule().installer(stack)
        fenetre = FenetrePrincipale()
        fenetre.show()
        attendre_qt(lambda: all(p.worker is None for p in (
            fenetre.dashboard, fenetre.page_organisation, fenetre.page_formations)))
        fenetre.afficher_fiche({
            "salarie": {"prenom": "Camille", "nom": "Exemple", "matricule": "DEMO001"},
            "affectations": [{"code_site": "DEMO", "code_departement": "Finance",
                              "date_debut": "2025-01-01", "date_fin": None,
                              "type_affectation": "Principale"}],
            "competences": [{"competence": "Analyse financière", "niveau": 4,
                              "validation": "Validée", "date_evaluation": "2026-06-01"}],
            "formations": [],
        })
        fenetre.dashboard.afficher_statistiques({
            "globales": dict(zip(fenetre.dashboard.cartes, (600, 8, 10, 1216, 1741, 223))),
            "sites": [{"ville": ville, "salaries": n} for ville,n in
                      (("Paris", 128), ("Lyon", 96), ("Brest", 82), ("Toulon", 71))],
            "departements": [{"libelle": nom, "salaries": n} for nom,n in
                             (("Finance", 58), ("Logistique", 92), ("Production", 145))],
        })
        fenetre.page_organisation.afficher_donnees({
            "sites": [{"code_site": "DEMO", "ville": "Paris", "region": "Île-de-France",
                       "salaries": 128, "postes_total": 12, "postes_ouverts": 3}],
            "departements": [{"code_departement": "FIN", "libelle": "Finance",
                              "salaries": 58, "postes_total": 8, "postes_ouverts": 2}],
            "postes": [{"code_poste_source": "DEMO-P01", "intitule": "Responsable RH",
                        "departement": "Ressources humaines", "site": "Paris", "code_site": "DEMO",
                        "statut": "Ouvert", "criticite": "Haute", "date_cible": "2026-12-01",
                        "effectif_cible": 1}],
        })
        fenetre.page_formations.afficher_donnees({
            "catalogue": [{"id": 1, "intitule": "Management et communication",
                           "participations": 24, "salaries": 22, "cout_total_eur": 14400},
                          {"id": 2, "intitule": "Analyse de données",
                           "participations": 18, "salaries": 18, "cout_total_eur": 10800}],
            "suivies": [],
            "statistiques": {"generales": {"total_formations": 42, "salaries_distincts": 40,
                                            "types_formations": 2, "cout_total_eur": 25200},
                             "resultats": [{"resultat": "Reussie", "nombre": 42}],
                             "organismes": [{"organisme": "Externe", "nombre": 42}]},
        })
        fenetre.page_assistant.ajouter_message("Vous", "Combien de salariés travaillent en Finance ?")
        fenetre.page_assistant.ajouter_message("Assistant IA", "Exemple de réponse : 58 salariés sont actuellement affectés au département Finance.", "PostgreSQL · Données fictives")
        for largeur, hauteur in tailles:
            fenetre.resize(largeur, hauteur)
            for cle in fenetre.page_ids:
                fenetre.changer_page(cle)
                app.processEvents()
                fenetre.grab().save(str(destination / f"{prefixe}_{cle}_{largeur}x{hauteur}.png"))
        fenetre.close()
        fenetre.deleteLater()
        app.processEvents()
    print(destination)


if __name__ == "__main__":
    capturer(sys.argv[1], ((960, 620), (1280, 800), (1600, 900))
             if len(sys.argv) > 2 else ((1280, 800),))
