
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
    sheet_name="Formations",
    dtype={
        "ID formation": str,
        "Matricule": str,
    },
)

required = [
    "ID formation",
    "Matricule",
    "Intitule formation",
    "Date formation",
    "Date expiration",
    "Resultat",
    "Cout EUR",
    "Organisme",
]

missing = [c for c in required if c not in df.columns]
if missing:
    raise ValueError(f"Colonnes absentes : {missing}")

debut = pd.to_datetime(
    df["Date formation"], errors="coerce"
)
fin = pd.to_datetime(
    df["Date expiration"], errors="coerce"
)
cout = pd.to_numeric(
    df["Cout EUR"], errors="coerce"
)

df["dates_valides"] = (
    debut.notna()
    & fin.notna()
    & (fin >= debut)
)

df["cout_valide"] = cout.notna() & (cout >= 0)

df["resultat_valide"] = df["Resultat"].isin(
    ["Reussie", "Echouee", "En cours"]
)

df["organisme_valide"] = df["Organisme"].isin(
    ["Interne", "Externe"]
)

df["identifiant_valide"] = (
    df["ID formation"].notna()
    & ~df["ID formation"].duplicated(keep=False)
)

df["intitule_valide"] = (
    df["Intitule formation"].notna()
    & df["Intitule formation"].astype(str).str.strip().ne("")
)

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

        df["matricule_valide"] = df["Matricule"].isin(salaries)

        controles = [
            "dates_valides",
            "cout_valide",
            "resultat_valide",
            "organisme_valide",
            "identifiant_valide",
            "intitule_valide",
            "matricule_valide",
        ]

        df["importable"] = df[controles].all(axis=1)

        valides = df[df["importable"]].copy()
        rejets = df[~df["importable"]].copy()

        rejets["motif_rejet"] = rejets.apply(
            lambda row: ",".join(
                c for c in controles if not row[c]
            ),
            axis=1,
        )

        rapport = (
            ROOT / "data" / "reports" / "rejets_formations.csv"
        )
        rapport.parent.mkdir(parents=True, exist_ok=True)

        rejets.to_csv(
            rapport,
            index=False,
            encoding="utf-8-sig",
        )

       

        # Importer les formations du catalogue
        for intitule in valides[
            "Intitule formation"
        ].drop_duplicates():

            cur.execute(
                """
                INSERT INTO rh.catalogue_formations (intitule)
                VALUES (%s)
                ON CONFLICT (intitule) DO NOTHING
                """,
                (intitule,),
            )
        cur.execute(
            "SELECT intitule, id FROM rh.catalogue_formations"
        )
        catalogue = dict(cur.fetchall())

        # Importer les formations suivies
        for _, row in valides.iterrows():

            cur.execute(
                """
                INSERT INTO rh.formations_suivies (
                    id_formation_source,
                    salarie_id,
                    formation_id,
                    date_formation,
                    date_expiration,
                    resultat,
                    cout_eur,
                    organisme
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (id_formation_source)
                DO UPDATE SET
                    salarie_id = EXCLUDED.salarie_id,
                    formation_id = EXCLUDED.formation_id,
                    date_formation = EXCLUDED.date_formation,
                    date_expiration = EXCLUDED.date_expiration,
                    resultat = EXCLUDED.resultat,
                    cout_eur = EXCLUDED.cout_eur,
                    organisme = EXCLUDED.organisme
                """,
                (
                    row["ID formation"],
                    salaries[row["Matricule"]],
                    catalogue[row["Intitule formation"]],
                    debut.loc[row.name].date(),
                    fin.loc[row.name].date(),
                    row["Resultat"],
                    int(cout.loc[row.name]),
                    row["Organisme"],
                ),
            )

            cur.execute(
                "SELECT COUNT(*) FROM rh.catalogue_formations"
            )
        total_catalogue = cur.fetchone()[0]

        cur.execute(
            "SELECT COUNT(*) FROM rh.formations_suivies"
        )
        total_suivies = cur.fetchone()[0]

print(f"Formations Excel : {len(df)}")
print(f"Formations acceptees : {len(valides)}")
print(f"Formations rejetees : {len(rejets)}")
print(f"Catalogue en base : {total_catalogue}")
print(f"Formations suivies en base : {total_suivies}")
print(f"Rapport : {rapport}")
print("Importation terminee.")
