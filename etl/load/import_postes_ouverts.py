import os
from pathlib import Path

import pandas as pd
import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

# 1. Localiser le classeur source
files = list(
    (ROOT / "data" / "raw").glob(
        "NOVATECH_Simulation_RH_Complexe*.xlsx"
    )
)

if len(files) != 1:
    raise SystemExit(
        f"Un seul classeur attendu, trouvé : {len(files)}"
    )

# 2. Lire la feuille Excel
df = pd.read_excel(
    files[0],
    sheet_name="Postes_ouverts",
    dtype={
        "Code poste": str,
        "Code site": str,
    },
)

required = [
    "Code poste",
    "Intitule",
    "Departement",
    "Code site",
    "Statut",
    "Criticite",
    "Date cible",
    "Effectif cible",
]

missing = [c for c in required if c not in df.columns]

if missing:
    raise ValueError(f"Colonnes manquantes : {missing}")

# 3. Valider les données
dates = pd.to_datetime(
    df["Date cible"], errors="coerce"
)

effectifs = pd.to_numeric(
    df["Effectif cible"], errors="coerce"
)

df["identifiant_valide"] = (
    df["Code poste"].notna()
    & df["Code poste"].str.strip().ne("")
    & ~df["Code poste"].duplicated(keep=False)
)

df["intitule_valide"] = (
    df["Intitule"].notna()
    & df["Intitule"].astype("string").str.strip().ne("")
)

df["date_valide"] = dates.notna()

df["effectif_valide"] = (
    effectifs.notna()
    & (effectifs > 0)
    & (effectifs % 1 == 0)
)

df["statut_valide"] = df["Statut"].isin([
    "Ouvert",
    "Pourvu",
    "Gele",
])

df["criticite_valide"] = df["Criticite"].isin([
    "Faible",
    "Moyenne",
    "Haute",
    "Critique",
])

# 4. Connexion PostgreSQL
with psycopg.connect(
    host=os.getenv("DB_HOST"),
    port=os.getenv("DB_PORT"),
    dbname=os.getenv("DB_NAME"),
    user=os.getenv("DB_USER"),
    password=os.getenv("DB_PASSWORD"),
) as conn:

    with conn.cursor() as cur:

        # Charger les départements
        cur.execute("""
            SELECT code_departement, libelle
            FROM rh.departements
        """)
        departements = cur.fetchall()

        libelles = [libelle for _, libelle in departements]

        if len(libelles) != len(set(libelles)):
            raise ValueError(
                "Libelles de departement ambigus"
            )

        mapping_departements = {
            libelle: code
            for code, libelle in departements
        }

        # Charger les sites
        cur.execute("SELECT code_site FROM rh.sites")
        sites = {row[0] for row in cur.fetchall()}

        # Vérifier les références
        df["code_departement"] = (
            df["Departement"].map(mapping_departements)
        )

        df["departement_valide"] = (
            df["code_departement"].notna()
        )

        df["site_valide"] = df["Code site"].isin(sites)

        controles = [
            "identifiant_valide",
            "intitule_valide",
            "date_valide",
            "effectif_valide",
            "statut_valide",
            "criticite_valide",
            "departement_valide",
            "site_valide",
        ]

        df["importable"] = df[controles].all(axis=1)

        valides = df[df["importable"]].copy()
        rejets = df[~df["importable"]].copy()

        rejets["motif_rejet"] = rejets.apply(
            lambda row: ",".join(
                col for col in controles if not row[col]
            ),
            axis=1,
        )

        # 5. Rapport des rejets
        rapport = (
            ROOT / "data" / "reports"
            / "rejets_postes_ouverts.csv"
        )
        rapport.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        rejets.to_csv(
            rapport,
            index=False,
            encoding="utf-8-sig",
        )

        # 6. Importation transactionnelle
        for index, row in valides.iterrows():

            cur.execute(
                """
                INSERT INTO rh.postes_ouverts (
                    code_poste_source,
                    intitule,
                    code_departement,
                    code_site,
                    statut,
                    criticite,
                    date_cible,
                    effectif_cible
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (code_poste_source)
                DO UPDATE SET
                    intitule = EXCLUDED.intitule,
                    code_departement =
                        EXCLUDED.code_departement,
                    code_site = EXCLUDED.code_site,
                    statut = EXCLUDED.statut,
                    criticite = EXCLUDED.criticite,
                    date_cible = EXCLUDED.date_cible,
                    effectif_cible = EXCLUDED.effectif_cible
                """,
                (
                    row["Code poste"],
                    row["Intitule"],
                    row["code_departement"],
                    row["Code site"],
                    row["Statut"],
                    row["Criticite"],
                    dates.loc[index].date(),
                    int(effectifs.loc[index]),
                ),
            )

        # 7. Vérification
        cur.execute(
            "SELECT COUNT(*) FROM rh.postes_ouverts"
        )
        total_base = cur.fetchone()[0]

print(f"Postes Excel : {len(df)}")
print(f"Postes acceptes : {len(valides)}")
print(f"Postes rejetes : {len(rejets)}")
print(f"Postes en base : {total_base}")
print(f"Rapport : {rapport}")
print("Importation terminee.")
