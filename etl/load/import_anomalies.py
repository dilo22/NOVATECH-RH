
import hashlib
import json
import os
from pathlib import Path

import pandas as pd
import psycopg
from psycopg.types.json import Jsonb
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

REPORTS = ROOT / "data" / "reports"

SOURCES = [
    {
        "fichier": "rejets_affectations.csv",
        "feuille": "Affectations",
        "identifiant": "ID affectation",
        "type": "rejet_affectation",
        "lignes_lues": 600,
        "lignes_chargees": 564,
    },
    {
        "fichier": "rejets_competences.csv",
        "feuille": "Competences",
        "identifiant": "ID competence",
        "type": "rejet_competence",
        "lignes_lues": 1766,
        "lignes_chargees": 1741,
    },
    {
        "fichier": "rejets_formations.csv",
        "feuille": "Formations",
        "identifiant": "ID formation",
        "type": "rejet_formation",
        "lignes_lues": 1244,
        "lignes_chargees": 1216,
    },
    {
        "fichier": "conflits_postes.csv",
        "feuille": "Postes_salaries",
        "identifiant": "Code poste",
        "type": "conflit_code_poste",
        "lignes_lues": 600,
        "lignes_chargees": 13,
    },
]


def empreinte_fichier(path):
    sha = hashlib.sha256()

    with path.open("rb") as f:
        for bloc in iter(lambda: f.read(65536), b""):
            sha.update(bloc)

    return sha.hexdigest()


def identifiant_incident(feuille, identifiant):
    valeur = f"{feuille}:{identifiant}"
    return hashlib.sha256(
        valeur.encode("utf-8")
    ).hexdigest()


def nettoyer_details(row):
    return {
        str(k): None if pd.isna(v) else str(v)
        for k, v in row.items()
    }


def importer():
    with psycopg.connect(
        host=os.getenv("DB_HOST"),
        port=os.getenv("DB_PORT"),
        dbname=os.getenv("DB_NAME"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
    ) as conn:

        with conn.cursor() as cur:

            total_anomalies = 0
            total_lots_crees = 0

            for source in SOURCES:

                path = REPORTS / source["fichier"]

                if not path.exists():
                    raise FileNotFoundError(path)

                df = pd.read_csv(
                    path,
                    dtype=str,
                    encoding="utf-8-sig",
                )

                identifiant_col = source["identifiant"]

                if identifiant_col not in df.columns:
                    raise ValueError(
                        f"Colonne absente : {identifiant_col}"
                    )

                if df[identifiant_col].isna().any():
                    raise ValueError(
                        f"Identifiants manquants : {path.name}"
                    )

                if df[identifiant_col].duplicated().any():
                    raise ValueError(
                        f"Identifiants dupliques : {path.name}"
                    )

                # Vérifier si ce rapport a déjà été enregistré.
                empreinte = empreinte_fichier(path)

                cur.execute(
                    """
                    SELECT id
                    FROM rh.lots_import
                    WHERE nom_fichier = %s
                      AND feuille = %s
                      AND empreinte_sha256 = %s
                      AND statut = 'historique_reconstitue'
                    ORDER BY id
                    LIMIT 1
                    """,
                    (
                        source["fichier"],
                        source["feuille"],
                        empreinte,
                    ),
                )

                lot = cur.fetchone()

                if lot is None:
                    # Lot créé aujourd'hui pour documenter
                    # une importation déjà terminée.
                    # Les dates d'exécution originales
                    # ne sont pas connues.
                    cur.execute(
                        """
                        INSERT INTO rh.lots_import (
                            nom_fichier,
                            feuille,
                            empreinte_sha256,
                            fin,
                            statut,
                            lignes_lues,
                            lignes_chargees,
                            lignes_rejetees
                        )
                        VALUES (
                            %s, %s, %s, now(), %s,
                            %s, %s, %s
                        )
                        RETURNING id
                        """,
                        (
                            source["fichier"],
                            source["feuille"],
                            empreinte,
                            "historique_reconstitue",
                            source["lignes_lues"],
                            source["lignes_chargees"],
                            len(df),
                        ),
                    )

                    lot_id = cur.fetchone()[0]
                    total_lots_crees += 1
                else:
                    lot_id = lot[0]

                for _, row in df.iterrows():

                    id_source = str(row[identifiant_col])

                    incident_id = identifiant_incident(
                        source["feuille"],
                        id_source,
                    )

                    motif = row.get("motif_rejet")

                    type_anomalie = (
                        str(motif)
                        if pd.notna(motif)
                        else source["type"]
                    )

                    matricule = row.get("Matricule")

                    if pd.isna(matricule):
                        matricule = None

                    details = nettoyer_details(row)

                    details["_provenance"] = {
                        "rapport": source["fichier"],
                        "historique": True,
                        "identifiant_original": id_source,
                    }

                    cur.execute(
                        """
                        INSERT INTO rh.anomalies_import (
                            lot_import_id,
                            id_incident_source,
                            matricule_source,
                            type_anomalie,
                            statut,
                            feuille_source,
                            details
                        )
                        VALUES (
                            %s, %s, %s, %s, %s, %s, %s
                        )
                        ON CONFLICT (id_incident_source)
                        DO UPDATE SET
                            lot_import_id =
                                EXCLUDED.lot_import_id,
                            matricule_source =
                                EXCLUDED.matricule_source,
                            type_anomalie =
                                EXCLUDED.type_anomalie,
                            feuille_source =
                                EXCLUDED.feuille_source,
                            details = EXCLUDED.details
                        """,
                        (
                            lot_id,
                            incident_id,
                            matricule,
                            type_anomalie,
                            "a_analyser",
                            source["feuille"],
                            Jsonb(details),
                        ),
                    )

                    total_anomalies += 1

                print(
                    f"{source['feuille']} : "
                    f"{len(df)} anomalies traitees"
                )

            cur.execute(
                "SELECT COUNT(*) FROM rh.lots_import"
            )
            total_lots = cur.fetchone()[0]

            cur.execute(
                "SELECT COUNT(*) FROM rh.anomalies_import"
            )
            total_base = cur.fetchone()[0]

    print("\n=== BILAN ===")
    print("Lots crees :", total_lots_crees)
    print("Lots en base :", total_lots)
    print("Anomalies traitees :", total_anomalies)
    print("Anomalies en base :", total_base)
    print("Traçabilite terminee.")


if __name__ == "__main__":
    importer()
