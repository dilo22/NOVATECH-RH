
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
    sheet_name="Competences",
    dtype={"ID competence": str, "Matricule": str},
)

required = [
    "ID competence", "Matricule", "Competence",
    "Niveau 1-5", "Validation", "Date evaluation",
]
missing = [col for col in required if col not in df.columns]
if missing:
    raise ValueError(f"Colonnes absentes : {missing}")

if df["ID competence"].isna().any():
    raise ValueError("Identifiants de competence manquants")

if df["ID competence"].duplicated().any():
    raise ValueError("Identifiants de competence dupliques")

niveaux = pd.to_numeric(df["Niveau 1-5"], errors="coerce")
dates = pd.to_datetime(df["Date evaluation"], errors="coerce")

if (
    (~niveaux.between(1, 5))
    | (niveaux % 1 != 0)
).any():
    raise ValueError("Niveaux de competence invalides")

if dates.isna().any():
    raise ValueError("Dates d'evaluation invalides")

if df["Competence"].isna().any():
    raise ValueError("Libelles de competence manquants")

df["Niveau 1-5"] = niveaux.astype(int)
df["Date evaluation"] = dates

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

        # Séparer les lignes valides des références inconnues
        valides = df[df["Matricule"].isin(salaries)].copy()
        rejets = df[~df["Matricule"].isin(salaries)].copy()

        rejets["motif_rejet"] = "matricule_inconnu"

        rapport = (
            ROOT / "data" / "reports" / "rejets_competences.csv"
        )
        rapport.parent.mkdir(parents=True, exist_ok=True)

        rejets.to_csv(
            rapport,
            index=False,
            encoding="utf-8-sig",
        )

        # Charger le catalogue complet des compétences
        for libelle in df["Competence"].drop_duplicates():
            cur.execute(
                """
                INSERT INTO rh.competences (libelle)
                VALUES (%s)
                ON CONFLICT (libelle) DO NOTHING
                """,
                (libelle,),
            )

        cur.execute("SELECT libelle, id FROM rh.competences")
        competences = dict(cur.fetchall())

        # Charger les compétences attribuées
        for _, row in valides.iterrows():
            cur.execute(
                """
                INSERT INTO rh.salarie_competences (
                    id_competence_source,
                    salarie_id,
                    competence_id,
                    niveau,
                    validation,
                    date_evaluation
                )
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (id_competence_source)
                DO UPDATE SET
                    salarie_id = EXCLUDED.salarie_id,
                    competence_id = EXCLUDED.competence_id,
                    niveau = EXCLUDED.niveau,
                    validation = EXCLUDED.validation,
                    date_evaluation = EXCLUDED.date_evaluation
                """,
                (
                    row["ID competence"],
                    salaries[row["Matricule"]],
                    competences[row["Competence"]],
                    int(row["Niveau 1-5"]),
                    row["Validation"],
                    row["Date evaluation"].date(),
                ),
            )

        cur.execute("SELECT COUNT(*) FROM rh.competences")
        total_catalogue = cur.fetchone()[0]

        cur.execute(
            "SELECT COUNT(*) FROM rh.salarie_competences"
        )
        total_attributions = cur.fetchone()[0]

print(f"Competences Excel : {len(df)}")
print(f"Attributions acceptees : {len(valides)}")
print(f"Attributions rejetees : {len(rejets)}")
print(f"Competences du catalogue : {total_catalogue}")
print(f"Attributions en base : {total_attributions}")
print(f"Rapport des rejets : {rapport}")
print("Importation terminee.")
