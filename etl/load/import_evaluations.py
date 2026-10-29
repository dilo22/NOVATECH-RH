
import os
from pathlib import Path

import pandas as pd
import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

# 1. Localiser le classeur Excel
files = list(
    (ROOT / "data" / "raw").glob(
        "NOVATECH_Simulation_RH_Complexe*.xlsx"
    )
)

if len(files) != 1:
    raise SystemExit(
        f"Un seul classeur attendu, trouvé : {len(files)}"
    )

# 2. Lire les évaluations
df = pd.read_excel(
    files[0],
    sheet_name="Evaluations",
    dtype={
        "ID evaluation": str,
        "Matricule": str,
        "Manager matricule": str,
    },
)

required = [
    "ID evaluation",
    "Matricule",
    "Annee",
    "Performance 1-5",
    "Potentiel 1-5",
    "Decision",
    "Manager matricule",
]

missing = [c for c in required if c not in df.columns]

if missing:
    raise ValueError(f"Colonnes manquantes : {missing}")

# 3. Contrôler les valeurs numériques
performance = pd.to_numeric(
    df["Performance 1-5"], errors="coerce"
)

potentiel = pd.to_numeric(
    df["Potentiel 1-5"], errors="coerce"
)

annee = pd.to_numeric(
    df["Annee"], errors="coerce"
)

df["performance_valide"] = (
    performance.between(1, 5)
    & (performance % 1 == 0)
)

df["potentiel_valide"] = (
    potentiel.between(1, 5)
    & (potentiel % 1 == 0)
)

df["annee_valide"] = (
    annee.between(2000, 2100)
    & (annee % 1 == 0)
)

df["decision_valide"] = df["Decision"].isin([
    "Maintien",
    "Evolution",
    "Formation requise",
])

df["identifiant_valide"] = (
    df["ID evaluation"].notna()
    & ~df["ID evaluation"].duplicated(keep=False)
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

        # Charger les salariés et leurs identifiants internes
        cur.execute(
            "SELECT matricule, id FROM rh.salaries"
        )
        salaries = dict(cur.fetchall())

        # Vérifier les deux références
        df["salarie_valide"] = (
            df["Matricule"].isin(salaries)
        )

        df["manager_valide"] = (
            df["Manager matricule"].isin(salaries)
        )

        controles = [
            "salarie_valide",
            "manager_valide",
            "performance_valide",
            "potentiel_valide",
            "annee_valide",
            "decision_valide",
            "identifiant_valide",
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

        # 5. Rapport de qualité
        rapport = (
            ROOT / "data" / "reports" / "rejets_evaluations.csv"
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

        # 6. Importer les évaluations
        for index, row in valides.iterrows():

            cur.execute(
                """
                INSERT INTO rh.evaluations (
                    id_evaluation_source,
                    salarie_id,
                    annee,
                    performance,
                    potentiel,
                    decision,
                    manager_salarie_id
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (id_evaluation_source)
                DO UPDATE SET
                    salarie_id = EXCLUDED.salarie_id,
                    annee = EXCLUDED.annee,
                    performance = EXCLUDED.performance,
                    potentiel = EXCLUDED.potentiel,
                    decision = EXCLUDED.decision,
                    manager_salarie_id =
                        EXCLUDED.manager_salarie_id
                """,
                (
                    row["ID evaluation"],
                    salaries[row["Matricule"]],
                    int(annee.loc[index]),
                    int(performance.loc[index]),
                    int(potentiel.loc[index]),
                    row["Decision"],
                    salaries[row["Manager matricule"]],
                ),
            )

        # 7. Vérifier le résultat
        cur.execute(
            "SELECT COUNT(*) FROM rh.evaluations"
        )
        total_base = cur.fetchone()[0]

print(f"Evaluations Excel : {len(df)}")
print(f"Evaluations acceptees : {len(valides)}")
print(f"Evaluations rejetees : {len(rejets)}")
print(f"Evaluations en base : {total_base}")
print(f"Rapport : {rapport}")
print("Importation terminee.")
