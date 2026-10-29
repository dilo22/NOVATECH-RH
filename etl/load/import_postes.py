
import os
from pathlib import Path

import pandas as pd
import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

files = list(
    (ROOT / "data" / "raw").glob(
        "NOVATECH_Simulation_RH_Complexe*.xlsx"
    )
)

if len(files) != 1:
    raise SystemExit(
        f"Un seul classeur attendu, trouvé : {len(files)}"
    )

df = pd.read_excel(
    files[0],
    sheet_name="Postes_salaries",
    dtype={
        "ID ligne": str,
        "Matricule": str,
        "Code poste": str,
    },
)

# 1. Identifier les codes de poste cohérents
cols = ["Intitule poste", "Departement", "Code site"]

coherence = df.groupby("Code poste")[cols].nunique(dropna=False)
codes_coherents = set(
    coherence.index[coherence.eq(1).all(axis=1)]
)

valides = df[df["Code poste"].isin(codes_coherents)].copy()
exclus = df[~df["Code poste"].isin(codes_coherents)].copy()

# 2. Contrôler les dates
for col in ["Date debut", "Date fin"]:
    original = valides[col].copy()
    valides[col] = pd.to_datetime(original, errors="coerce")

    if (original.notna() & valides[col].isna()).any():
        raise ValueError(f"Dates invalides : {col}")

if valides["Date debut"].isna().any():
    raise ValueError("Dates de début manquantes")

if (
    valides["Date fin"].notna()
    & (valides["Date fin"] < valides["Date debut"])
).any():
    raise ValueError("Dates d'occupation incohérentes")

if valides["ID ligne"].duplicated().any():
    raise ValueError("Identifiants d'occupation dupliqués")

def cle(value):
    return str(value).strip().casefold()

def sql_date(value):
    return None if pd.isna(value) else value.date()

with psycopg.connect(
    host=os.getenv("DB_HOST"),
    port=os.getenv("DB_PORT"),
    dbname=os.getenv("DB_NAME"),
    user=os.getenv("DB_USER"),
    password=os.getenv("DB_PASSWORD"),
) as conn:

    with conn.cursor() as cur:
        cur.execute("SELECT matricule, id FROM rh.salaries")
        salaries = dict(cur.fetchall())

        cur.execute(
            "SELECT code_departement, libelle FROM rh.departements"
        )
        departements = {
            cle(libelle): code
            for code, libelle in cur.fetchall()
        }

        cur.execute("SELECT code_site FROM rh.sites")
        sites = {row[0] for row in cur.fetchall()}

        # 3. Vérifier toutes les références avant insertion
        for _, row in valides.iterrows():
            if row["Matricule"] not in salaries:
                raise ValueError(
                    f"Matricule inconnu : {row['Matricule']}"
                )

            if cle(row["Departement"]) not in departements:
                raise ValueError(
                    f"Département inconnu : {row['Departement']}"
                )

            if row["Code site"] not in sites:
                raise ValueError(
                    f"Site inconnu : {row['Code site']}"
                )

        # 4. Insérer les postes
        postes = valides.drop_duplicates(subset=["Code poste"])

        for _, row in postes.iterrows():
            cur.execute(
                """
                INSERT INTO rh.postes (
                    code_poste,
                    intitule,
                    code_departement,
                    code_site
                )
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (code_poste)
                DO UPDATE SET
                    intitule = EXCLUDED.intitule,
                    code_departement = EXCLUDED.code_departement,
                    code_site = EXCLUDED.code_site
                """,
                (
                    row["Code poste"],
                    row["Intitule poste"],
                    departements[cle(row["Departement"])],
                    row["Code site"],
                ),
            )

        # 5. Insérer les occupations
        for _, row in valides.iterrows():
            cur.execute(
                """
                INSERT INTO rh.occupations_postes (
                    id_ligne_source,
                    salarie_id,
                    code_poste,
                    date_debut,
                    date_fin,
                    type_occupation
                )
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (id_ligne_source)
                DO UPDATE SET
                    salarie_id = EXCLUDED.salarie_id,
                    code_poste = EXCLUDED.code_poste,
                    date_debut = EXCLUDED.date_debut,
                    date_fin = EXCLUDED.date_fin,
                    type_occupation = EXCLUDED.type_occupation
                """,
                (
                    row["ID ligne"],
                    salaries[row["Matricule"]],
                    row["Code poste"],
                    sql_date(row["Date debut"]),
                    sql_date(row["Date fin"]),
                    row["Type occupation"],
                ),
            )

        cur.execute("SELECT COUNT(*) FROM rh.postes")
        total_postes = cur.fetchone()[0]

        cur.execute("SELECT COUNT(*) FROM rh.occupations_postes")
        total_occupations = cur.fetchone()[0]

print(f"Postes cohérents dans le fichier : {len(postes)}")
print(f"Occupations acceptées : {len(valides)}")
print(f"Occupations exclues : {len(exclus)}")
print(f"Postes en base : {total_postes}")
print(f"Occupations en base : {total_occupations}")
print("Importation terminée.")
