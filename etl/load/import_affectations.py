
import os
from pathlib import Path

import pandas as pd
import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

RAW = ROOT / "data" / "raw"
REPORTS = ROOT / "data" / "reports"
REPORTS.mkdir(parents=True, exist_ok=True)

files = list(RAW.glob("NOVATECH_Simulation_RH_Complexe*.xlsx"))
if len(files) != 1:
    raise SystemExit(f"Un seul classeur attendu, trouvé : {len(files)}")

df = pd.read_excel(
    files[0],
    sheet_name="Affectations",
    dtype={"ID affectation": str, "Matricule": str},
)

required = [
    "ID affectation", "Matricule", "Code site",
    "Departement", "Date debut", "Date fin",
    "Type affectation",
]
missing = [col for col in required if col not in df.columns]
if missing:
    raise ValueError(f"Colonnes absentes : {missing}")

if df["ID affectation"].isna().any():
    raise ValueError("Identifiants d'affectation manquants")

if df["ID affectation"].duplicated().any():
    raise ValueError("Identifiants d'affectation dupliques")

for col in ["Date debut", "Date fin"]:
    original = df[col].copy()
    df[col] = pd.to_datetime(original, errors="coerce")
    if (original.notna() & df[col].isna()).any():
        raise ValueError(f"Dates invalides dans {col}")

def cle(value):
    if pd.isna(value):
        return None
    return str(value).strip().casefold()

def sql_date(value):
    return None if pd.isna(value) else value.date()

rejets = []
valides = []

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

        cur.execute("SELECT code_site FROM rh.sites")
        sites = {row[0] for row in cur.fetchall()}

        cur.execute(
            "SELECT code_departement, libelle FROM rh.departements"
        )
        departements = {
            cle(libelle): code
            for code, libelle in cur.fetchall()
        }

        for _, row in df.iterrows():
            motifs = []

            matricule = row["Matricule"]
            site = row["Code site"]
            departement = departements.get(cle(row["Departement"]))

            if matricule not in salaries:
                motifs.append("matricule_inconnu")
            if site not in sites:
                motifs.append("site_inconnu")
            if departement is None:
                motifs.append("departement_inconnu")
            if pd.isna(row["Date debut"]):
                motifs.append("date_debut_absente")
            elif (
                pd.notna(row["Date fin"])
                and row["Date fin"] < row["Date debut"]
            ):
                motifs.append("dates_incoherentes")

            if motifs:
                rejet = row.to_dict()
                rejet["motif_rejet"] = ";".join(motifs)
                rejets.append(rejet)
            else:
                valides.append((
                    row["ID affectation"],
                    salaries[matricule],
                    site,
                    departement,
                    sql_date(row["Date debut"]),
                    sql_date(row["Date fin"]),
                    row["Type affectation"],
                ))

        # Enregistrer le rapport avant toute modification SQL.
        # En cas d'erreur d'écriture, aucune insertion n'aura lieu.
        rapport = REPORTS / "rejets_affectations.csv"
        pd.DataFrame(
            rejets,
            columns=list(df.columns) + ["motif_rejet"],
        ).to_csv(rapport, index=False, encoding="utf-8-sig")

        for values in valides:
            cur.execute(
                """
                INSERT INTO rh.affectations (
                    id_affectation_source,
                    salarie_id,
                    code_site,
                    code_departement,
                    date_debut,
                    date_fin,
                    type_affectation
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (id_affectation_source)
                DO UPDATE SET
                    salarie_id = EXCLUDED.salarie_id,
                    code_site = EXCLUDED.code_site,
                    code_departement = EXCLUDED.code_departement,
                    date_debut = EXCLUDED.date_debut,
                    date_fin = EXCLUDED.date_fin,
                    type_affectation = EXCLUDED.type_affectation
                """,
                values,
            )

        cur.execute("SELECT COUNT(*) FROM rh.affectations")
        total = cur.fetchone()[0]

print(f"Affectations Excel : {len(df)}")
print(f"Affectations acceptees : {len(valides)}")
print(f"Affectations rejetees : {len(rejets)}")
print(f"Affectations en base : {total}")
print(f"Rapport des rejets : {rapport}")
print("Importation terminee.")
