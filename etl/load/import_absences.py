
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

# 2. Lire les absences
df = pd.read_excel(
    files[0],
    sheet_name="Absences",
    dtype={
        "ID absence": str,
        "Matricule": str,
    },
)

required = [
    "ID absence",
    "Matricule",
    "Date debut",
    "Date fin",
    "Motif",
    "Validation",
]

missing = [col for col in required if col not in df.columns]

if missing:
    raise ValueError(f"Colonnes manquantes : {missing}")

# 3. Contrôler les données
debut = pd.to_datetime(df["Date debut"], errors="coerce")
fin = pd.to_datetime(df["Date fin"], errors="coerce")

df["dates_valides"] = (
    debut.notna()
    & fin.notna()
    & (fin >= debut)
)

df["motif_valide"] = df["Motif"].isin([
    "Formation",
    "RTT",
    "Maladie",
    "Conges payes",
    "Mission",
])

df["validation_valide"] = df["Validation"].isin([
    "Refuse",
    "En attente",
    "Approuve",
])

df["identifiant_valide"] = (
    df["ID absence"].notna()
    & ~df["ID absence"].duplicated(keep=False)
)

with psycopg.connect(
    host=os.getenv("DB_HOST"),
    port=os.getenv("DB_PORT"),
    dbname=os.getenv("DB_NAME"),
    user=os.getenv("DB_USER"),
    password=os.getenv("DB_PASSWORD"),
) as conn:

    with conn.cursor() as cur:

        # 4. Charger les salariés existants
        cur.execute("SELECT matricule, id FROM rh.salaries")
        salaries = dict(cur.fetchall())

        df["matricule_valide"] = df["Matricule"].isin(salaries)

        controles = [
            "dates_valides",
            "motif_valide",
            "validation_valide",
            "identifiant_valide",
            "matricule_valide",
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

        # 5. Enregistrer le rapport des rejets
        rapport = (
            ROOT / "data" / "reports" / "rejets_absences.csv"
        )
        rapport.parent.mkdir(parents=True, exist_ok=True)

        rejets.to_csv(
            rapport,
            index=False,
            encoding="utf-8-sig",
        )

        # 6. Importer le référentiel des types d'absence
        for motif in valides["Motif"].drop_duplicates():

            cur.execute(
                """
                INSERT INTO rh.types_absence (libelle)
                VALUES (%s)
                ON CONFLICT (libelle) DO NOTHING
                """,
                (motif,),
            )

        cur.execute(
            "SELECT libelle, id FROM rh.types_absence"
        )
        types_absence = dict(cur.fetchall())

        # 7. Importer les absences des salariés
        for index, row in valides.iterrows():

            cur.execute(
                """
                INSERT INTO rh.absences (
                    id_absence_source,
                    salarie_id,
                    type_absence_id,
                    date_debut,
                    date_fin,
                    validation
                )
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (id_absence_source)
                DO UPDATE SET
                    salarie_id = EXCLUDED.salarie_id,
                    type_absence_id = EXCLUDED.type_absence_id,
                    date_debut = EXCLUDED.date_debut,
                    date_fin = EXCLUDED.date_fin,
                    validation = EXCLUDED.validation
                """,
                (
                    row["ID absence"],
                    salaries[row["Matricule"]],
                    types_absence[row["Motif"]],
                    debut.loc[index].date(),
                    fin.loc[index].date(),
                    row["Validation"],
                ),
            )

        # 8. Vérifier les résultats
        cur.execute("SELECT COUNT(*) FROM rh.types_absence")
        total_types = cur.fetchone()[0]

        cur.execute("SELECT COUNT(*) FROM rh.absences")
        total_absences = cur.fetchone()[0]

print(f"Absences Excel : {len(df)}")
print(f"Absences acceptees : {len(valides)}")
print(f"Absences rejetees : {len(rejets)}")
print(f"Types d'absence en base : {total_types}")
print(f"Absences en base : {total_absences}")
print(f"Rapport : {rapport}")
print("Importation terminee.")
