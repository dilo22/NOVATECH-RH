"""SQL déterministe : EXISTS corrélés et un instantané pour total + liste."""
from datetime import date
from sqlalchemy import Date, bindparam, text

from backend.app.schemas.recherche_rh import RechercheRH, ResultatRecherche, SalarieRecherche


def construire_requete(recherche: RechercheRH, reference: date | None = None):
    conditions = []
    parametres = {}
    jour = "(SELECT jour FROM reference)"
    if recherche.affectation:
        clauses = ["a.salarie_id = s.id", f"a.date_debut <= {jour}",
                   f"(a.date_fin IS NULL OR a.date_fin >= {jour})"]
        for champ in ("code_departement", "code_site"):
            valeur = getattr(recherche.affectation, champ)
            if valeur is not None:
                clauses.append(f"a.{champ} = :{champ}")
                parametres[champ] = valeur
        conditions.append("EXISTS (SELECT 1 FROM rh.affectations a WHERE " + " AND ".join(clauses) + ")")
    if recherche.contrat:
        clauses = ["c.salarie_id = s.id", "c.type_contrat = :type_contrat"]
        parametres["type_contrat"] = recherche.contrat.type_contrat
        if recherche.contrat.portee == "courant":
            clauses.extend([f"c.date_debut <= {jour}", f"(c.date_fin IS NULL OR c.date_fin >= {jour})"])
        conditions.append("EXISTS (SELECT 1 FROM rh.contrats c WHERE " + " AND ".join(clauses) + ")")
    if recherche.competence:
        clauses = ["sc.salarie_id = s.id", "sc.competence_id = :competence_id"]
        parametres["competence_id"] = recherche.competence.competence_id
        if recherche.competence.niveau is not None:
            operateur = ">=" if recherche.competence.comparaison == "minimum" else "="
            clauses.append(f"sc.niveau {operateur} :niveau")
            parametres["niveau"] = recherche.competence.niveau
        conditions.append("EXISTS (SELECT 1 FROM rh.salarie_competences sc WHERE " + " AND ".join(clauses) + ")")
    if recherche.formation:
        clauses = ["f.salarie_id = s.id"]
        if recherche.formation.formation_id is not None:
            clauses.append("f.formation_id = :formation_id")
            parametres["formation_id"] = recherche.formation.formation_id
        if recherche.formation.portee == "suivie_datee":
            clauses.extend(["f.date_formation IS NOT NULL", f"f.date_formation <= {jour}"])
        conditions.append("EXISTS (SELECT 1 FROM rh.formations_suivies f WHERE " + " AND ".join(clauses) + ")")
    reference_sql = "SELECT CURRENT_DATE AS jour" if reference is None else "SELECT :date_reference AS jour"
    sql = f"""WITH reference AS ({reference_sql}), correspondants AS (
        SELECT s.matricule, s.nom, s.prenom FROM rh.salaries s
        WHERE {' AND '.join(conditions)}
    ) """
    if recherche.mode == "comptage":
        sql += "SELECT COUNT(*) AS total FROM correspondants"
    else:
        sql += """, total AS (SELECT COUNT(*) AS total FROM correspondants),
            limites AS (SELECT * FROM correspondants ORDER BY matricule LIMIT :limite)
            SELECT t.total, l.matricule, l.nom, l.prenom FROM total t
            LEFT JOIN limites l ON 1=1 ORDER BY l.matricule"""
        parametres["limite"] = recherche.limite
    requete = text(sql)
    if reference is not None:
        requete = requete.bindparams(bindparam("date_reference", type_=Date()))
        parametres["date_reference"] = reference
    return requete, parametres


def executer_recherche(db, recherche: RechercheRH, reference: date | None = None) -> ResultatRecherche:
    requete, parametres = construire_requete(recherche, reference)
    lignes = db.execute(requete, parametres).mappings().all()
    return ResultatRecherche(total=lignes[0]["total"], salaries=tuple(
        SalarieRecherche(matricule=l["matricule"], nom=l["nom"], prenom=l["prenom"])
        for l in lignes if recherche.mode == "liste" and l["matricule"] is not None
    ))
