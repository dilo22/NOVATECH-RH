from sqlalchemy import text
from backend.app.services.fiche_salarie import obtenir_fiche_salarie


def obtenir_fiche_detaillee(db, matricule):
    fiche = obtenir_fiche_salarie(db, matricule)
    if fiche is None:
        return None
    parametres = {"id": fiche['salarie']['id']}
    complement = db.execute(text("""SELECT date_naissance, genre, email, temps_travail_source
        FROM rh.salaries WHERE id=:id"""), parametres).mappings().one()
    fiche['salarie'].update(dict(complement))
    reference = db.scalar(text('SELECT CURRENT_DATE'))
    fiche['date_reference'] = reference
    fiche['affectations_actuelles'] = [a for a in fiche['affectations']
        if a['date_debut'] <= reference and (a['date_fin'] is None or a['date_fin'] >= reference)]
    requetes = {
        'contrats': """SELECT type_contrat,date_debut,date_fin,heures_hebdo,statut_contrat,salaire_annuel_eur
            FROM rh.contrats WHERE salarie_id=:id ORDER BY date_debut DESC,id DESC""",
        'absences': """SELECT t.libelle AS motif,a.date_debut,a.date_fin,a.validation
            FROM rh.absences a JOIN rh.types_absence t ON t.id=a.type_absence_id
            WHERE a.salarie_id=:id ORDER BY a.date_debut DESC,a.id DESC""",
        'evaluations': """SELECT e.annee,e.performance,e.potentiel,e.decision,m.matricule AS manager_matricule
            FROM rh.evaluations e LEFT JOIN rh.salaries m ON m.id=e.manager_salarie_id
            WHERE e.salarie_id=:id ORDER BY e.annee DESC,e.id DESC""",
        'remunerations': """SELECT annee,salaire_brut_annuel,prime_annuelle,bande_salariale
            FROM rh.remunerations WHERE salarie_id=:id ORDER BY annee DESC,id DESC""",
    }
    for rubrique, requete in requetes.items():
        fiche[rubrique] = [dict(l) for l in db.execute(text(requete), parametres).mappings().all()]
    return fiche
