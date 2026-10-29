
from sqlalchemy import text
from sqlalchemy.orm import Session


def obtenir_fiche_salarie(
    db: Session,
    matricule: str,
):
    salarie = db.execute(
        text("""
            SELECT
                id,
                matricule,
                nom,
                prenom,
                date_embauche,
                statut_source
            FROM rh.salaries
            WHERE matricule = :matricule
        """),
        {"matricule": matricule},
    ).mappings().first()

    if salarie is None:
        return None

    salarie_id = salarie["id"]

    affectations = db.execute(
        text("""
            SELECT
                a.id_affectation_source,
                a.code_site,
                a.code_departement,
                a.date_debut,
                a.date_fin,
                a.type_affectation
            FROM rh.affectations a
            WHERE a.salarie_id = :salarie_id
            ORDER BY a.date_debut DESC
        """),
        {"salarie_id": salarie_id},
    ).mappings().all()

    competences = db.execute(
        text("""
            SELECT
                c.libelle AS competence,
                sc.niveau,
                sc.validation,
                sc.date_evaluation
            FROM rh.salarie_competences sc
            JOIN rh.competences c
              ON c.id = sc.competence_id
            WHERE sc.salarie_id = :salarie_id
            ORDER BY c.libelle
        """),
        {"salarie_id": salarie_id},
    ).mappings().all()

    formations = db.execute(
        text("""
            SELECT
                cf.intitule AS formation,
                fs.date_formation,
                fs.date_expiration,
                fs.resultat,
                fs.organisme
            FROM rh.formations_suivies fs
            JOIN rh.catalogue_formations cf
              ON cf.id = fs.formation_id
            WHERE fs.salarie_id = :salarie_id
            ORDER BY fs.date_formation DESC NULLS LAST
        """),
        {"salarie_id": salarie_id},
    ).mappings().all()

    return {
        "salarie": dict(salarie),
        "affectations": [
            dict(row) for row in affectations
        ],
        "competences": [
            dict(row) for row in competences
        ],
        "formations": [
            dict(row) for row in formations
        ],
    }
