"""Audit non destructif du classeur NOVATECH RH.
Exécution depuis la racine du projet : python etl/extract/audit_excel.py
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / 'data' / 'raw'
REPORTS = ROOT / 'data' / 'reports'
SHEETS_META = {'LIRE_EN_PREMIER'}
SOURCE_KEYS = {
    'Personnel': 'Matricule',
    'Contrats': 'ID contrat',
    'Affectations': 'ID affectation',
    'Postes_salaries': 'ID ligne',
    'Competences': 'ID competence',
    'Formations': 'ID formation',
    'Absences': 'ID absence',
    'Evaluations': 'ID evaluation',
    'Remunerations': 'ID remuneration',
    'Postes_ouverts': 'Code poste',
    'Anomalies_signalees': 'ID incident',
    'Ref_sites': 'Code site',
    'Ref_departements': 'Code departement',
    'Ref_metiers': 'Code metier',
}


def main() -> None:
    REPORTS.mkdir(parents=True, exist_ok=True)
    workbooks = sorted(RAW.glob('NOVATECH_Simulation_RH_Complexe*.xlsx'))
    if not workbooks:
        raise SystemExit(f'Aucun classeur NOVATECH trouvé dans {RAW}')
    if len(workbooks) != 1:
        raise SystemExit('Plusieurs classeurs NOVATECH trouvés : conservez un seul fichier dans data/raw pour cet audit.')

    source = workbooks[0]
    print(f'Classeur : {source.name}')
    results = []
    with pd.ExcelFile(source, engine='openpyxl') as book:
        for sheet in book.sheet_names:
            if sheet in SHEETS_META:
                print(f'[INFO] {sheet} : feuille documentaire ignorée')
                continue
            df = pd.read_excel(book, sheet_name=sheet, dtype=object)
            df.columns = [str(c).strip() for c in df.columns]
            # Les lignes entièrement vides ne sont pas considérées comme des enregistrements.
            df = df.dropna(how='all')
            key = SOURCE_KEYS.get(sheet)
            key_nulls = None
            key_duplicates = None
            if key in df.columns:
                normalized = df[key].astype('string').str.strip()
                missing = normalized.isna() | normalized.eq('')
                key_nulls = int(missing.sum())
                key_duplicates = int(normalized[~missing].duplicated(keep=False).sum())

            missing_by_column = {c: int(df[c].isna().sum()) for c in df.columns}
            result = {
                'feuille': sheet,
                'lignes': int(len(df)),
                'colonnes': int(len(df.columns)),
                'noms_colonnes': list(df.columns),
                'types_detectes': {c: str(df[c].infer_objects().dtype) for c in df.columns},
                'valeurs_manquantes_par_colonne': missing_by_column,
                'lignes_dupliquees_completes': int(df.duplicated().sum()),
                'cle_source_candidate': key,
                'cle_absente': key_nulls,
                'lignes_avec_cle_dupliquee': key_duplicates,
                'colonne_cle_introuvable': key is not None and key not in df.columns,
            }
            results.append(result)
            print(f"{sheet:22} | lignes={result['lignes']:5} | "
                  f"doublons complets={result['lignes_dupliquees_completes']:3} | "
                  f"clés absentes={key_nulls} | lignes à clé dupliquée={key_duplicates}")

    stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    json_path = REPORTS / f'audit_novatech_{stamp}.json'
    csv_path = REPORTS / f'audit_novatech_resume_{stamp}.csv'
    json_path.write_text(json.dumps({
        'source': source.name,
        'date_audit': datetime.now().isoformat(timespec='seconds'),
        'feuilles': results,
    }, ensure_ascii=False, indent=2, default=str), encoding='utf-8')
    pd.DataFrame([{
        'feuille': r['feuille'],
        'lignes': r['lignes'],
        'colonnes': r['colonnes'],
        'doublons_complets': r['lignes_dupliquees_completes'],
        'cles_absentes': r['cle_absente'],
        'lignes_cle_dupliquee': r['lignes_avec_cle_dupliquee'],
    } for r in results]).to_csv(csv_path, index=False, encoding='utf-8-sig')
    print(f'\nRapport détaillé : {json_path}')
    print(f'Résumé CSV       : {csv_path}')
    print('Aucune donnée source ni table PostgreSQL modifiée.')


if __name__ == '__main__':
    main()
