
import os
from decimal import Decimal
from pathlib import Path

import pandas as pd
import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

# 1. Localiser le fichier Excel
files = list(
    (ROOT / "data" / "raw").glob(
        "NOVATECH_Simulation_RH_Complexe*.xlsx"
    )
)

if len(files) != 1:
    raise SystemExit(
        f"Un seul classeur attendu, trouvé : {len(files)}"
    )

# 2. Lire les rémunérations
df = pd.read_excel(
    files[0],
    sheet_name="Remunerations",
    dtype={
        "ID remuneration": str,
        "Matricule": str,
        "Salaire brut annuel": str,
        "Prime annuelle": str,
    },
)

required = [
    "ID remuneration",
    "Matricule",
    "Annee",
    "Salaire brut annuel",
    "Prime annuelle",
    "Bande salariale",
]

missing = [c for c in required if c not in df.columns]

if missing:
    raise ValueError(f"Colonnes manquantes : {missing}")

# 3. Validation des données
salaire = pd.to_numeric(
    df["Salaire brut annuel"], errors="coerce"
)
prime = pd.to_numeric(
    df["Prime annuelle"], errors="coerce"
)
annee = pd.to_numeric(
    df["Annee"], errors="coerce"
)

df["identifiant_valide"] = (
    df["ID remuneration"].notna()
    & df["ID remuneration"].str.strip().ne("")
    & ~df["ID remuneration"].duplicated(keep=False)
)

df["salaire_valide"] = salaire.notna() & (salaire >= 0)
df["prime_valide"] = prime.notna() & (prime >= 0)

df["annee_valide"] = (
    annee.between(2000, 2100)
    & (annee % 1 == 0)
)

df["bande_valide"] = df["Bande salariale"].isin(
    ["A", "B", "C", "D"]
)

# 4. Connexion PostgreSQL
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

        df["matricule_valide"] = (
            df["Matricule"].isin(salaries)
        )

        controles = [
            "identifiant_valide",
            "matricule_valide",
            "salaire_valide",
            "prime_valide",
            "annee_valide",
            "bande_valide",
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
            / "rejets_remunerations.csv"
        )
        rapport.parent.mkdir(parents=True, exist_ok=True)

        # Le rapport peut contenir des données sensibles.
        # Ne pas le partager ni le publier.
        rejets.to_csv(
            rapport,
            index=False,
            encoding="utf-8-sig",
        )

        # 6. Importation
        for index, row in valides.iterrows():

            cur.execute(
                """
                INSERT INTO rh.remunerations (
                    id_remuneration_source,
                    salarie_id,
                    annee,
                    salaire_brut_annuel,
                    prime_annuelle,
                    bande_salariale
                )
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (id_remuneration_source)
                DO UPDATE SET
                    salarie_id = EXCLUDED.salarie_id,
                    annee = EXCLUDED.annee,
                    salaire_brut_annuel =
                        EXCLUDED.salaire_brut_annuel,
                    prime_annuelle =
                        EXCLUDED.prime_annuelle,
                    bande_salariale =
                        EXCLUDED.bande_salariale
                """,
                (
                    row["ID remuneration"],
                    salaries[row["Matricule"]],
                    int(annee.loc[index]),
                    Decimal(row["Salaire brut annuel"]),
                    Decimal(row["Prime annuelle"]),
                    row["Bande salariale"],
                ),
            )

        # 7. Vérification
        cur.execute(
            "SELECT COUNT(*) FROM rh.remunerations"
        )
        total_base = cur.fetchone()[0]

print(f"Remunerations Excel : {len(df)}")
print(f"Remunerations acceptees : {len(valides)}")
print(f"Remunerations rejetees : {len(rejets)}")
print(f"Remunerations en base : {total_base}")
print(f"Rapport : {rapport}")
print("Importation terminee.")
