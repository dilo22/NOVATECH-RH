"""Configuration applicative distincte des identifiants ETL et de maintenance."""
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy.engine import URL


def charger_url_backend(chemin: Path) -> URL:
    # Ne pas charger .env dans os.environ : il contient les identifiants ETL.
    # Ne pas hériter non plus d'un DB_USER privilégié présent dans le processus.
    valeurs = dotenv_values(chemin, interpolate=False)
    requis = ('DB_HOST', 'DB_PORT', 'DB_NAME', 'DB_USER', 'DB_PASSWORD')
    manquants = [cle for cle in requis if not valeurs.get(cle)]
    if manquants:
        raise RuntimeError('Configuration backend manquante : ' + ', '.join(manquants))
    if valeurs['DB_USER'] != 'novatech_runtime':
        raise RuntimeError('Le backend exige le compte PostgreSQL novatech_runtime')
    return URL.create(
        'postgresql+psycopg', username=valeurs['DB_USER'],
        password=valeurs['DB_PASSWORD'], host=valeurs['DB_HOST'],
        port=int(valeurs['DB_PORT']), database=valeurs['DB_NAME'],
    )
