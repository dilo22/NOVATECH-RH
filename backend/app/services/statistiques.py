
from sqlalchemy import text
from sqlalchemy.orm import Session


def obtenir_statistiques(db: Session):
    requete = text("""
        SELECT
            (SELECT COUNT(*) FROM rh.salaries)
                AS salaries,
            (SELECT COUNT(*) FROM rh.sites)
                AS sites,
            (SELECT COUNT(*) FROM rh.departements)
                AS departements,
            (SELECT COUNT(*) FROM rh.formations_suivies)
                AS formations_suivies,
            (SELECT COUNT(*) FROM rh.salarie_competences)
                AS competences_attribuees,
            (SELECT COUNT(*) FROM rh.anomalies_import)
                AS anomalies
    """)

    resultat = db.execute(requete).mappings().one()

    return dict(resultat)



def repartition_par_site(db: Session):
    resultat = db.execute(text("""
        SELECT
            s.code_site,
            s.ville,
            COUNT(DISTINCT a.salarie_id) AS salaries
        FROM rh.sites s
        LEFT JOIN rh.affectations a
            ON a.code_site = s.code_site
        GROUP BY s.code_site, s.ville
        ORDER BY salaries DESC, s.code_site
    """)).mappings().all()

    return [dict(row) for row in resultat]


def repartition_par_departement(db: Session):
    resultat = db.execute(text("""
        SELECT
            d.code_departement,
            d.libelle,
            COUNT(DISTINCT a.salarie_id) AS salaries
        FROM rh.departements d
        LEFT JOIN rh.affectations a
            ON a.code_departement = d.code_departement
        GROUP BY d.code_departement, d.libelle
        ORDER BY salaries DESC, d.code_departement
    """)).mappings().all()

    return [dict(row) for row in resultat]
