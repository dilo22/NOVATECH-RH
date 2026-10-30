
import re

from backend.app.services.detection_criteres_rh import (
    normaliser_question,
    charger_departements,
    charger_competences,
)
from backend.app.services.assistant_intentions import VILLES_AUTORISEES


def normaliser_formulation(question: str) -> str:
    """Ne retirer que les variations typographiques, jamais une condition."""
    texte = normaliser_question(question).replace("’", "'")
    texte = re.sub(r"\s+", " ", texte).strip()
    return re.sub(r"[?.!]+$", "", texte).strip()


def contient_reference_interne(question: str) -> bool:
    """Indices d'accès interne : protection, pas preuve de couverture métier."""
    texte = normaliser_formulation(question)
    return bool(re.search(
        r"\bnv[\s_-]*\d+\b|\bmatricules?\b|\bnovatech\b"
        r"|\b(notre|nos|mon|ma|mes)\b"
        r"|\b(donnees? internes?|fiches? salaries?|situation de)\b"
        r"|\b(?:dans|de) (?:la|notre) (?:base|entreprise)\b",
        texte,
    ))


def valider_consultation_fiche(question: str) -> dict | None:
    """Exactement une intention et un matricule, sans texte métier résiduel.

    Ce parcours spécifique ne lève pas l'interdiction générale des références
    internes : toute formulation individuelle non reconnue reste refusée.
    """
    # Vérifier le texte brut avant NFKD : des chiffres pleine chasse ou des
    # exposants pourraient sinon être transformés en chiffres ASCII valides.
    if len(re.findall(r"(?<!\w)nv[0-9]{6}(?!\w)", question, re.IGNORECASE)) != 1:
        return None
    texte = normaliser_formulation(question)
    matricule = r"(?P<matricule>nv[0-9]{6})"
    formulations = {
        "fiche": (
            rf"affiche la fiche (?:du salarie|de) {matricule}",
            rf"donne(?:-moi| moi) les informations (?:du salarie|de) {matricule}",
        ),
        "competences": (rf"quelles sont les competences de {matricule}",),
        "formations": (
            rf"quelles formations a suivies {matricule}",
            rf"quelles sont les formations suivies par {matricule}",
        ),
        "affectation": (rf"quelle est l'affectation actuelle de {matricule}",),
    }
    for intention, motifs in formulations.items():
        for motif in motifs:
            correspondance = re.fullmatch(motif, texte)
            if correspondance:
                return {"intention": intention,
                        "matricule": correspondance["matricule"].upper()}
    return None


def est_formulation_generale_couverte(question: str) -> bool:
    """Autoriser les formulations pédagogiques complètes, sans suffixe libre.

    Un préfixe comme « Explique » ne prouve pas qu'une demande est générale.
    Les sujets ambigus ou non recensés sont refusés, sans appel au modèle.
    """
    if contient_reference_interne(question):
        return False
    texte = normaliser_formulation(question)
    # Ces constructions décrivent un concept ou une fonction en général.
    # Ne pas remplacer les articles indéfinis par « notre », « du », etc. :
    # cela transformerait une explication générale en demande potentiellement
    # interne. Le fullmatch interdit aussi toute précision personnelle ajoutée.
    formulations_rh = (
        r"explique(?:-moi)? le role d'un responsable rh",
        r"quelle est la difference entre un (?:cdi|cdd|contrat de travail)"
        r" et un (?:cdi|cdd|contrat de travail)",
        r"comment fonctionne une evaluation annuelle(?: des salaries)?",
    )
    if any(re.fullmatch(motif, texte) for motif in formulations_rh):
        return True
    sujets = (
        r"python|sql|postgresql|linux|power bi|ollama|fastapi|pyside6"
        r"|intelligence artificielle|bases? de donnees|base de donnees relationnelle"
        r"|contrats? de travail|cdi|cdd|alternance|competences?(?: professionnelles?)?"
        r"|gestion des ressources humaines|ressources humaines|formation professionnelle"
        r"|departements?|logistique"
    )
    sujet = rf"(?:(?:un|une|le|la|les|l') ?)?(?:{sujets})"
    return bool(re.fullmatch(
        rf"(?:(?:explique(?:-moi)?|definis|c'est quoi|qu'est-ce que"
        rf"|a quoi sert|comment fonctionne|quelle est la definition de"
        rf"|pourquoi utilise-t-on) |qu'est-ce qu'){sujet}",
        texte,
    ))


def valider_couverture_question(question: str) -> dict:
    """Reconnaître une seule formulation complète et son service déterministe.

    Les catégories de mots-clés ne constituent pas une autorisation. Chaque
    motif consomme toute la question, y compris valeurs et opérateurs. Toute
    condition supplémentaire, négation ou liste non prévue empêche le match.
    La question canonique conserve exactement la sémantique reconnue et évite
    une seconde interprétation différente par les services historiques.
    """
    texte = normaliser_formulation(question)
    refus = {"couverte": False, "service": None, "question": None}
    if contient_reference_interne(question):
        # Le contexte NOVATECH peut simplement préciser le périmètre global.
        # Seul ce suffixe exact est autorisé par les motifs ci-dessous.
        if not re.fullmatch(r".+ (?:dans la base novatech rh|chez novatech)", texte):
            return refus

    compte = (
        r"(?:combien de|combien y a-t-il de|nombre de|quel est le nombre de"
        r"|total(?: de)?|quantite de)"
    )
    personnes = r"(?:salaries|employes|personnes|personnel)"
    effectif = rf"(?:{compte} {personnes}|effectif(?: des salaries)?)"
    perimetre = r"(?: (?:dans la base novatech rh|chez novatech))?"

    def reconnu(service, canonique):
        return {"couverte": True, "service": service, "question": canonique}

    # Comptages globaux : aucun filtre libre ne peut suivre l'objet.
    objets = (
        (r"salaries|employes|personnel|effectifs", "salaries"),
        (r"sites|implantations", "sites"),
        (r"departements", "departements"),
        (r"formations(?: suivies)?", "formations"),
        (r"competences(?: attribuees)?", "competences"),
        (r"anomalies(?: d'import)?|erreurs? import", "anomalies"),
    )
    for objet, canonique in objets:
        if re.fullmatch(rf"{compte} (?:{objet})(?: y a-t-il)?{perimetre}", texte):
            return reconnu("statistiques", f"combien de {canonique}")
    if re.fullmatch(rf"(?:quel est l'effectif|effectif|effectif total){perimetre}", texte):
        return reconnu("statistiques", "combien de salaries")

    # Un seul contrat enregistré, sans restriction temporelle ou autre filtre.
    contrat = re.fullmatch(rf"{effectif} en (cdi|cdd|alternance)", texte)
    if contrat:
        return reconnu("contrats", f"combien de salaries en {contrat[1]}")

    if re.fullmatch(rf"{compte} (?:salaries|employes) sans (?:aucune )?affectation(?: enregistree)?", texte):
        return reconnu("avancee", "combien de salaries sans affectation")
    if re.fullmatch(rf"{compte} (?:enregistrements de )?formations(?: suivies)? reussies", texte):
        return reconnu("avancee", "combien de formations reussies")

    for ville in sorted(VILLES_AUTORISEES):
        lieu = rf"(?:a|sur le site de|sur le site d') ?{re.escape(ville)}"
        if re.fullmatch(rf"{compte} postes ouverts {lieu}", texte):
            return reconnu("avancee", f"combien de postes ouverts a {ville}")
        if re.fullmatch(
            rf"{compte} (?:salaries|employes) (?:affectes|ayant une affectation(?: enregistree)?) {lieu}",
            texte,
        ):
            return reconnu("avancee", f"combien de salaries affectes a {ville}")
        if re.fullmatch(rf"{effectif} (?:travaillent|travaillant|travaille) {lieu}", texte):
            # Conserver le classificateur existant, uniquement après couverture.
            return reconnu("intention", f"combien de salaries travaillent sur le site de {ville}")

    # Ne jamais interpréter « en Logistique » comme une compétence. Exiger
    # ici une relation explicite au département ou à la compétence.
    correspondances = []
    for libelle in charger_departements():
        departement = re.escape(normaliser_formulation(libelle))
        motifs = (
            rf"{effectif} (?:du departement|dans le departement) {departement}",
            rf"{effectif} travaillent (?:en|dans le departement) {departement}",
            rf"quel est l'effectif du departement {departement}",
        )
        if any(re.fullmatch(motif, texte) for motif in motifs):
            correspondances.append(reconnu(
                "departements", f"combien de salaries du departement {libelle}"
            ))

    for libelle in charger_competences():
        competence = re.escape(normaliser_formulation(libelle))
        relation = r"(?:maitrisent|possedent|connaissent|ont|detiennent|ayant)"
        base = rf"{effectif} {relation} (?:la competence )?{competence}"
        if re.fullmatch(base, texte):
            correspondances.append(reconnu(
                "competences", f"combien de salaries maitrisent {libelle}"
            ))
        niveau = re.fullmatch(
            rf"{base}(?: avec| de)? (?:un )?niveau (?:de )?"
            r"(?P<minimum>au moins |minimum |>=\s*)?(?P<niveau>[1-5])",
            texte,
        )
        if niveau:
            minimum = "au moins " if niveau["minimum"] else ""
            correspondances.append(reconnu(
                "niveaux",
                f"combien de salaries ont {libelle} niveau {minimum}{niveau['niveau']}",
            ))

    return correspondances[0] if len(correspondances) == 1 else refus


def valider_couverture_departement(question: str) -> dict:
    """
    Valide les formulations simples d'effectif
    actuel par département.

    Refuse toute formulation non explicitement
    reconnue, même si le département est détecté.
    """

    texte = normaliser_question(question).strip()

    # Normaliser les espaces et la ponctuation finale.
    texte = re.sub(r"\s+", " ", texte)
    texte = re.sub(r"[?.!]+$", "", texte).strip()

    # Formulations explicitement prises en charge.
    # La question complète doit correspondre.
    formulations = [
        r"combien de salaries travaillent en {departement}",
        r"combien de salaries travaillent dans le departement {departement}",
        r"combien de salaries du departement {departement}",
        r"combien de salaries en {departement}",
        r"quel est l.effectif du departement {departement}",
        r"nombre de salaries du departement {departement}",
    ]

    correspondances = []

    for libelle in charger_departements():
        departement_normalise = normaliser_question(libelle)

        for formulation in formulations:
            motif = formulation.format(
                departement=re.escape(departement_normalise)
            )

            if re.fullmatch(motif, texte):
                correspondances.append(libelle)
                break

    if len(correspondances) == 1:
        return {
            "couverte": True,
            "departement": correspondances[0],
            "raison": "Formulation départementale entièrement reconnue.",
        }

    return {
        "couverte": False,
        "departement": None,
        "raison": (
            "La formulation contient des éléments non couverts "
            "ou ne correspond à aucune question départementale autorisée."
        ),
    }
