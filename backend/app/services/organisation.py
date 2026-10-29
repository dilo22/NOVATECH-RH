
from sqlalchemy import text
from sqlalchemy.orm import Session


def obtenir_sites(db: Session):
    resultats = db.execute(text("""
        SELECT
            s.code_site,
            s.ville,
            s.region,
            COUNT(DISTINCT a.salarie_id) AS salaries,
            (
                SELECT COUNT(*)
                FROM rh.postes_ouverts p
                WHERE p.code_site = s.code_site
            ) AS postes_total,
            (
                SELECT COUNT(*)
                FROM rh.postes_ouverts p
                WHERE p.code_site = s.code_site
                  AND p.statut = 'Ouvert'
            ) AS postes_ouverts
        FROM rh.sites s
        LEFT JOIN rh.affectations a
            ON a.code_site = s.code_site
        GROUP BY s.code_site, s.ville, s.region
        ORDER BY s.code_site
    """)).mappings().all()

    return [dict(row) for row in resultats]


def obtenir_departements(db: Session):
    resultats = db.execute(text("""
        SELECT
            d.code_departement,
            d.libelle,
            COUNT(DISTINCT a.salarie_id) AS salaries,
            (
                SELECT COUNT(*)
                FROM rh.postes_ouverts p
                WHERE p.code_departement = d.code_departement
            ) AS postes_total,
            (
                SELECT COUNT(*)
                FROM rh.postes_ouverts p
                WHERE p.code_departement = d.code_departement
                  AND p.statut = 'Ouvert'
            ) AS postes_ouverts
        FROM rh.departements d
        LEFT JOIN rh.affectations a
            ON a.code_departement = d.code_departement
        GROUP BY d.code_departement, d.libelle
        ORDER BY d.code_departement
    """)).mappings().all()

    return [dict(row) for row in resultats]


def obtenir_postes_ouverts(
    db: Session,
    statut: str | None = None,
    criticite: str | None = None,
    code_site: str | None = None,
):
    resultats = db.execute(
        text("""
            SELECT
                p.code_poste_source,
                p.intitule,
                p.code_departement,
                d.libelle AS departement,
                p.code_site,
                s.ville AS site,
                p.statut,
                p.criticite,
                p.date_cible,
                p.effectif_cible
            FROM rh.postes_ouverts p
            LEFT JOIN rh.sites s
                ON s.code_site = p.code_site
            LEFT JOIN rh.departements d
                ON d.code_departement = p.code_departement
            WHERE (
                CAST(:statut AS TEXT) IS NULL
                OR p.statut = :statut
            )
            AND (
                CAST(:criticite AS TEXT) IS NULL
                OR p.criticite = :criticite
            )
            AND (
                CAST(:code_site AS TEXT) IS NULL
                OR p.code_site = :code_site
            )
            ORDER BY p.code_poste_source
        """),
        {
            "statut": statut,
            "criticite": criticite,
            "code_site": code_site,
        },
    ).mappings().all()

    return [dict(row) for row in resultats]
