
import os
from pathlib import Path

import pandas as pd
import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

fichier = ROOT / "data" / "staging" / "personnel_normalise.csv"

if not fichier.exists():
    raise FileNotFoundError(f"Fichier introuvable : {fichier}")

df = pd.read_csv(fichier, dtype={"Matricule": str})

colonnes_obligatoires = [
    "Matricule",
    "Nom",
    "Prenom",
    "Date naissance",
    "Genre",
    "Date embauche",
    "Email",
    "Statut",
    "Temps travail",
]

manquantes = [
    col for col in colonnes_obligatoires
    if col not in df.columns
]

if manquantes:
    raise ValueError(f"Colonnes absentes : {manquantes}")

if df["Matricule"].isna().any():
    raise ValueError("Matricules manquants")

if df["Matricule"].duplicated().any():
    raise ValueError("Matricules dupliqués")

# Conversion des dates
for col in ["Date naissance", "Date embauche"]:
    valeurs = df[col].copy()
    df[col] = pd.to_datetime(valeurs, errors="coerce")

    invalides = valeurs.notna() & df[col].isna()
    if invalides.any():
        raise ValueError(
            f"Dates invalides dans {col} : {invalides.sum()}"
        )

def sql_value(value):
    """Convertir les valeurs manquantes pandas en NULL SQL."""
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

        for _, row in df.iterrows():
            cur.execute(
                """
                INSERT INTO rh.salaries (
                    matricule,
                    nom,
                    prenom,
                    date_naissance,
                    genre,
                    date_embauche,
                    email,
                    statut_source,
                    temps_travail_source
                )
                VALUES (
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, %s
                )
                ON CONFLICT (matricule)
                DO UPDATE SET
                    nom = EXCLUDED.nom,
                    prenom = EXCLUDED.prenom,
                    date_naissance = EXCLUDED.date_naissance,
                    genre = EXCLUDED.genre,
                    date_embauche = EXCLUDED.date_embauche,
                    email = EXCLUDED.email,
                    statut_source = EXCLUDED.statut_source,
                    temps_travail_source = EXCLUDED.temps_travail_source
                """,
                (
                    sql_value(row["Matricule"]),
                    sql_value(row["Nom"]),
                    sql_value(row["Prenom"]),
                    sql_value(row["Date naissance"]),
                    sql_value(row["Genre"]),
                    sql_value(row["Date embauche"]),
                    sql_value(row["Email"]),
                    sql_value(row["Statut"]),
                    sql_value(row["Temps travail"]),
                ),
            )

        cur.execute("SELECT COUNT(*) FROM rh.salaries")
        total = cur.fetchone()[0]

        cur.execute(
            "SELECT COUNT(DISTINCT matricule) FROM rh.salaries"
        )
        distincts = cur.fetchone()[0]

        print(f"Salariés en base : {total}")
        print(f"Matricules distincts : {distincts}")

print("Importation des salariés terminée.")
