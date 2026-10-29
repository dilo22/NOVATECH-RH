
import os
from pathlib import Path

import pandas as pd
import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

fichiers = list(
    (ROOT / "data" / "raw").glob(
        "NOVATECH_Simulation_RH_Complexe*.xlsx"
    )
)

if len(fichiers) != 1:
    raise SystemExit(
        f"Un seul classeur attendu, trouvé : {len(fichiers)}"
    )

classeur = fichiers[0]

sites = pd.read_excel(classeur, sheet_name="Ref_sites")
departements = pd.read_excel(
    classeur, sheet_name="Ref_departements"
)
metiers = pd.read_excel(classeur, sheet_name="Ref_metiers")

# Éviter d'insérer des valeurs manquantes dans les référentiels.
for nom, df in [
    ("Ref_sites", sites),
    ("Ref_departements", departements),
    ("Ref_metiers", metiers),
]:
    if df.isna().any().any():
        raise ValueError(
            f"Valeurs manquantes détectées dans {nom}"
        )

with psycopg.connect(
    host=os.getenv("DB_HOST"),
    port=os.getenv("DB_PORT"),
    dbname=os.getenv("DB_NAME"),
    user=os.getenv("DB_USER"),
    password=os.getenv("DB_PASSWORD"),
) as conn:

    with conn.cursor() as cur:

        for _, row in sites.iterrows():
            cur.execute(
                """
                INSERT INTO rh.sites
                    (code_site, ville, region)
                VALUES (%s, %s, %s)
                ON CONFLICT (code_site)
                DO UPDATE SET
                    ville = EXCLUDED.ville,
                    region = EXCLUDED.region
                """,
                (
                    row["Code site"],
                    row["Ville"],
                    row["Region"],
                ),
            )

        for _, row in departements.iterrows():
            cur.execute(
                """
                INSERT INTO rh.departements
                    (code_departement, libelle)
                VALUES (%s, %s)
                ON CONFLICT (code_departement)
                DO UPDATE SET
                    libelle = EXCLUDED.libelle
                """,
                (
                    row["Code departement"],
                    row["Libelle"],
                ),
            )

        for _, row in metiers.iterrows():
            cur.execute(
                """
                INSERT INTO rh.metiers
                    (code_metier, intitule, famille, niveau_criticite)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (code_metier)
                DO UPDATE SET
                    intitule = EXCLUDED.intitule,
                    famille = EXCLUDED.famille,
                    niveau_criticite = EXCLUDED.niveau_criticite
                """,
                (
                    row["Code metier"],
                    row["Intitule"],
                    row["Famille"],
                    row["Niveau criticite"],
                ),
            )

        for table in ["sites", "departements", "metiers"]:
            cur.execute(f"SELECT COUNT(*) FROM rh.{table}")
            print(f"{table} : {cur.fetchone()[0]} lignes")

print("Importation des référentiels terminée.")
