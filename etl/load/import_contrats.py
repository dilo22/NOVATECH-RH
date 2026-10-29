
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
    sheet_name="Contrats",
    dtype={"ID contrat": str, "Matricule": str},
)

if df["ID contrat"].isna().any():
    raise ValueError("Identifiants de contrat manquants")

if df["ID contrat"].duplicated().any():
    raise ValueError("Identifiants de contrat dupliqués")

if df["Matricule"].isna().any():
    raise ValueError("Matricules manquants")

for col in ["Date debut", "Date fin"]:
    original = df[col].copy()
    df[col] = pd.to_datetime(original, errors="coerce")

    invalides = original.notna() & df[col].isna()
    if invalides.any():
        raise ValueError(
            f"Dates invalides dans {col} : {invalides.sum()}"
        )

if df["Date debut"].isna().any():
    raise ValueError("Dates de début manquantes")

dates_incoherentes = (
    df["Date fin"].notna()
    & (df["Date fin"] < df["Date debut"])
)
if dates_incoherentes.any():
    raise ValueError(
        f"Contrats avec date de fin antérieure "
        f"au début : {dates_incoherentes.sum()}"
    )

for col in ["Heures hebdo", "Salaire annuel EUR"]:
    original = df[col].copy()
    df[col] = pd.to_numeric(original, errors="coerce")

    invalides = original.notna() & df[col].isna()
    if invalides.any():
        raise ValueError(
            f"Valeurs numériques invalides dans {col}"
        )

if (df["Heures hebdo"].notna() & (df["Heures hebdo"] <= 0)).any():
    raise ValueError("Heures hebdomadaires non positives")

if (
    df["Salaire annuel EUR"].notna()
    & (df["Salaire annuel EUR"] < 0)
).any():
    raise ValueError("Salaires négatifs")

def sql_value(value):
    if pd.isna(value):
        return None
    if isinstance(value, pd.Timestamp):
        return value.date()
    return value

with psycopg.connect(
    host=os.getenv("DB_HOST"),
    port=os.getenv("DB_PORT"),
    dbname=os.getenv("DB_NAME"),
    user=os.getenv("DB_USER"),
    password=os.getenv("DB_PASSWORD"),
) as conn:

    with conn.cursor() as cur:

        cur.execute(
            "SELECT matricule, id FROM rh.salaries"
        )
        salaries = dict(cur.fetchall())

        matricules_inconnus = sorted(
            set(df["Matricule"]) - set(salaries)
        )

        if matricules_inconnus:
            raise ValueError(
                f"Matricules inconnus : {matricules_inconnus}"
            )

        for _, row in df.iterrows():
            cur.execute(
                """
                INSERT INTO rh.contrats (
                    id_contrat_source,
                    salarie_id,
                    type_contrat,
                    date_debut,
                    date_fin,
                    heures_hebdo,
                    statut_contrat,
                    salaire_annuel_eur
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (id_contrat_source)
                DO UPDATE SET
                    salarie_id = EXCLUDED.salarie_id,
                    type_contrat = EXCLUDED.type_contrat,
                    date_debut = EXCLUDED.date_debut,
                    date_fin = EXCLUDED.date_fin,
                    heures_hebdo = EXCLUDED.heures_hebdo,
                    statut_contrat = EXCLUDED.statut_contrat,
                    salaire_annuel_eur = EXCLUDED.salaire_annuel_eur
                """,
                (
                    sql_value(row["ID contrat"]),
                    salaries[row["Matricule"]],
                    sql_value(row["Type contrat"]),
                    sql_value(row["Date debut"]),
                    sql_value(row["Date fin"]),
                    sql_value(row["Heures hebdo"]),
                    sql_value(row["Statut contrat"]),
                    sql_value(row["Salaire annuel EUR"]),
                ),
            )

        cur.execute("SELECT COUNT(*) FROM rh.contrats")
        total = cur.fetchone()[0]

        cur.execute(
            "SELECT COUNT(*) FROM rh.contrats WHERE date_fin IS NULL"
        )
        sans_date_fin = cur.fetchone()[0]

        print(f"Contrats en base : {total}")
        print(f"Contrats sans date de fin : {sans_date_fin}")

print("Importation des contrats terminée.")
