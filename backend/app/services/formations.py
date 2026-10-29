
from sqlalchemy import text
from sqlalchemy.orm import Session


def obtenir_catalogue(db: Session):
    lignes = db.execute(text("""
        SELECT
            c.id,
            c.intitule,
            COUNT(f.id) AS participations,
            COUNT(DISTINCT f.salarie_id) AS salaries,
            COALESCE(SUM(f.cout_eur), 0) AS cout_total_eur
        FROM rh.catalogue_formations c
        LEFT JOIN rh.formations_suivies f
            ON f.formation_id = c.id
        GROUP BY c.id, c.intitule
        ORDER BY c.intitule
    """)).mappings().all()

    return [dict(ligne) for ligne in lignes]


def obtenir_formations_suivies(
    db: Session,
    matricule: str | None = None,
    resultat: str | None = None,
    organisme: str | None = None,
):
    conditions = []
    parametres = {}

    if matricule:
        conditions.append("s.matricule = :matricule")
        parametres["matricule"] = matricule

    if resultat:
        conditions.append("f.resultat = :resultat")
        parametres["resultat"] = resultat

    if organisme:
        conditions.append("f.organisme = :organisme")
        parametres["organisme"] = organisme

    where_sql = (
        "WHERE " + " AND ".join(conditions)
        if conditions else ""
    )

    requete = text(f"""
        SELECT
            f.id_formation_source,
            s.matricule,
            s.nom,
            s.prenom,
            c.intitule AS formation,
            f.date_formation,
            f.date_expiration,
            f.resultat,
            f.cout_eur,
            f.organisme
        FROM rh.formations_suivies f
        JOIN rh.salaries s
            ON s.id = f.salarie_id
        JOIN rh.catalogue_formations c
            ON c.id = f.formation_id
        {where_sql}
        ORDER BY f.date_formation DESC NULLS LAST,
                 f.id DESC
    """)

    lignes = db.execute(
        requete, parametres
    ).mappings().all()

    return [dict(ligne) for ligne in lignes]


def obtenir_statistiques_formations(db: Session):
    generales = db.execute(text("""
        SELECT
            COUNT(*) AS total_formations,
            COUNT(DISTINCT salarie_id) AS salaries_distincts,
            COUNT(DISTINCT formation_id) AS types_formations,
            COALESCE(SUM(cout_eur), 0) AS cout_total_eur
        FROM rh.formations_suivies
    """)).mappings().one()

    resultats = db.execute(text("""
        SELECT
            resultat,
            COUNT(*) AS nombre
        FROM rh.formations_suivies
        GROUP BY resultat
        ORDER BY nombre DESC
    """)).mappings().all()

    organismes = db.execute(text("""
        SELECT
            organisme,
            COUNT(*) AS nombre
        FROM rh.formations_suivies
        GROUP BY organisme
        ORDER BY nombre DESC
    """)).mappings().all()

    return {
        "generales": dict(generales),
        "resultats": [dict(ligne) for ligne in resultats],
        "organismes": [dict(ligne) for ligne in organismes],
    }
