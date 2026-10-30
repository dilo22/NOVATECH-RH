"""Suggestions locales : préfixes de mots, aucune écriture ni journalisation."""
import re
import unicodedata
from sqlalchemy import text


def normaliser(texte: str) -> str:
    return ''.join(c for c in unicodedata.normalize('NFD', texte.lower())
                   if not '\u0300' <= c <= '\u036f')


def chercher_suggestions(db, saisie: str, limite: int = 15):
    if not 1 <= limite <= 15:
        raise ValueError("Limite invalide")
    mots = re.findall(r'[^\W_]+', normaliser(saisie), re.UNICODE)
    if not mots:
        return {"total": 0, "resultats": []}
    conditions, params = [], {"limite": limite}
    for i, mot in enumerate(mots):
        params[f"mot{i}"] = r'(^|[^[:alnum:]])' + re.escape(mot)
        params[f"mat{i}"] = mot + '%'
        conditions.append(f"(nom_normalise ~ :mot{i} OR prenom_normalise ~ :mot{i} OR matricule_normalise LIKE :mat{i})")
    def normalise(champ):
        return f"regexp_replace(normalize(lower({champ}), NFD), U&'[\\0300-\\036f]', '', 'g')"
    requete = text(f"""WITH normalises AS (
        SELECT matricule, nom, prenom, {normalise('nom')} AS nom_normalise,
        {normalise('prenom')} AS prenom_normalise, lower(matricule) AS matricule_normalise
        FROM rh.salaries
    ), correspondants AS (SELECT * FROM normalises WHERE {' AND '.join(conditions)}),
    total AS (SELECT COUNT(*) AS total FROM correspondants),
    limites AS (SELECT matricule, nom, prenom FROM correspondants
                ORDER BY nom_normalise, prenom_normalise, matricule LIMIT :limite)
    SELECT t.total, l.matricule, l.nom, l.prenom FROM total t LEFT JOIN limites l ON 1=1
    ORDER BY {normalise('l.nom')}, {normalise('l.prenom')}, l.matricule""")
    lignes = db.execute(requete, params).mappings().all()
    return {"total": lignes[0]['total'], "resultats": [
        {cle: ligne[cle] for cle in ('matricule', 'nom', 'prenom')}
        for ligne in lignes if ligne['matricule'] is not None]}
