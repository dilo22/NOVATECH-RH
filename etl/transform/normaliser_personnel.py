
from pathlib import Path
import json
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
STAGING = ROOT / "data" / "staging"
REPORTS = ROOT / "data" / "reports"

STAGING.mkdir(parents=True, exist_ok=True)
REPORTS.mkdir(parents=True, exist_ok=True)

files = list(RAW.glob("NOVATECH_Simulation_RH_Complexe*.xlsx"))
if len(files) != 1:
    raise SystemExit(f"Un seul classeur attendu, trouvé : {len(files)}")

file = files[0]

personnel = pd.read_excel(file, sheet_name="Personnel")
sites = pd.read_excel(file, sheet_name="Ref_sites")
departements = pd.read_excel(file, sheet_name="Ref_departements")
metiers = pd.read_excel(file, sheet_name="Ref_metiers")

# 1. Supprimer uniquement les doublons parfaitement identiques
total_initial = len(personnel)
personnel = personnel.drop_duplicates().copy()
doublons_supprimes = total_initial - len(personnel)

if personnel["Matricule"].isna().any():
    raise ValueError("Des matricules sont manquants.")

if personnel["Matricule"].duplicated().any():
    raise ValueError("Des matricules restent dupliqués après déduplication.")

# 2. Construire les correspondances depuis les référentiels
def cle(valeur):
    if pd.isna(valeur):
        return None
    return str(valeur).strip().casefold()

codes_sites = {
    cle(code): code
    for code in sites["Code site"]
}

villes = {
    cle(ligne["Ville"]): ligne["Code site"]
    for _, ligne in sites.iterrows()
}

departements_map = {
    cle(ligne["Libelle"]): ligne["Code departement"]
    for _, ligne in departements.iterrows()
}

metiers_map = {
    cle(ligne["Intitule"]): ligne["Code metier"]
    for _, ligne in metiers.iterrows()
}

def normaliser_site(valeur):
    key = cle(valeur)
    if key is None:
        return None

    if key in codes_sites:
        return codes_sites[key]

    # Exemple : S-01 devient S01
    sans_tiret = key.replace("-", "")
    if sans_tiret in codes_sites:
        return codes_sites[sans_tiret]

    return villes.get(key)

# 3. Ajouter les codes normalisés
personnel["code_site_normalise"] = personnel["Code site"].map(
    normaliser_site
)

personnel["code_departement_normalise"] = personnel[
    "Departement"
].map(lambda x: departements_map.get(cle(x)))

personnel["code_metier_normalise"] = personnel[
    "Metier"
].map(lambda x: metiers_map.get(cle(x)))

# 4. Contrôler les références inconnues
sites_inconnus = personnel[
    personnel["code_site_normalise"].isna()
]

departements_inconnus = personnel[
    personnel["code_departement_normalise"].isna()
]

metiers_inconnus = personnel[
    personnel["Metier"].notna()
    & personnel["code_metier_normalise"].isna()
]

rapport = {
    "lignes_initiales": total_initial,
    "doublons_supprimes": doublons_supprimes,
    "salaries_uniques": len(personnel),
    "sites_inconnus": len(sites_inconnus),
    "departements_inconnus": len(departements_inconnus),
    "metiers_inconnus": len(metiers_inconnus),
    "metiers_absents_source": int(personnel["Metier"].isna().sum()),
}

# 5. Ne produire le fichier normalisé que si les références
# obligatoires sont résolues
if (
    rapport["sites_inconnus"] > 0
    or rapport["departements_inconnus"] > 0
    or rapport["metiers_inconnus"] > 0
):
    print(json.dumps(rapport, indent=2, ensure_ascii=False))
    raise SystemExit("Normalisation incomplète : références à examiner.")

sortie = STAGING / "personnel_normalise.csv"
personnel.to_csv(sortie, index=False, encoding="utf-8-sig")

rapport_path = REPORTS / "normalisation_personnel.json"
rapport_path.write_text(
    json.dumps(rapport, indent=2, ensure_ascii=False),
    encoding="utf-8",
)

print(json.dumps(rapport, indent=2, ensure_ascii=False))
print(f"\nFichier normalisé : {sortie}")
print(f"Rapport : {rapport_path}")
