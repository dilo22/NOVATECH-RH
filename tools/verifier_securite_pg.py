"""Contrôle en lecture des catalogues, sans construire des noms depuis pg_tables."""
import hashlib
import json
from pathlib import Path

from psycopg import sql


def verifier(conn):
    attendu = {
        'profils': {'code'}, 'permissions': {'code'},
        'profil_permissions': {'profil', 'permission'},
        'utilisateurs': {'id','identifiant','mot_de_passe','profil','actif','changement_requis','cree_le'},
        'sessions': {'empreinte','utilisateur_id','cree_le','expire_le','dernier_acces','revoquee'},
        'tentatives': {'cle','echecs','fenetre'},
        'evenements': {'id','auteur_id','date_evenement','action','cible_id','changements'},
        'migrations': {'version','appliquee_le'},
    }
    colonnes = conn.execute("""SELECT c.relname,a.attname FROM pg_catalog.pg_class c
        JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
        JOIN pg_catalog.pg_attribute a ON a.attrelid=c.oid
        WHERE n.nspname='securite' AND c.relkind='r' AND a.attnum>0 AND NOT a.attisdropped""").fetchall()
    trouve = {}
    for table,col in colonnes: trouve.setdefault(table,set()).add(col)
    assert trouve == attendu, 'Structures de la migration 002 incomplètes'
    assert conn.execute('SELECT version FROM securite.migrations').fetchall() == [(2,)]
    assert set(conn.execute('SELECT code FROM securite.profils').fetchall()) == {('administrateur',),('lecture',),('lecture_ecriture',)}
    assert conn.execute('SELECT count(*) FROM securite.profil_permissions').fetchone()[0] == 5
    roles = conn.execute("""SELECT rolname,rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls
        FROM pg_catalog.pg_roles WHERE pg_has_role('novatech_runtime',oid,'MEMBER')""").fetchall()
    assert len(roles)==1 and roles[0][0]=='novatech_runtime' and not any(roles[0][1:]), 'Appartenances privilégiées'
    schemas=conn.execute("""SELECT nspname,has_schema_privilege('novatech_runtime',oid,'USAGE'),
        has_schema_privilege('novatech_runtime',oid,'CREATE') FROM pg_catalog.pg_namespace
        WHERE nspname NOT LIKE 'pg_%' AND nspname<>'information_schema'""").fetchall()
    assert all(not create for _,_,create in schemas), 'CREATE sur un schéma'
    assert all(any(n==s and usage for n,usage,_ in schemas) for s in ('rh','securite'))
    tables=conn.execute("""SELECT c.oid,c.relname FROM pg_catalog.pg_class c
        JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='rh' AND c.relkind='r'""").fetchall()
    assert len(tables)==19
    for oid,name in tables:
        assert conn.execute("SELECT has_table_privilege('novatech_runtime',%s,'SELECT')",(oid,)).fetchone()[0]
        for droit in ('INSERT','UPDATE','DELETE','TRUNCATE','TRIGGER','REFERENCES'):
            assert not conn.execute("SELECT has_table_privilege('novatech_runtime',%s,%s)",(oid,droit)).fetchone()[0], name+' '+droit
    for table in ('utilisateurs','sessions','tentatives'):
        for droit in ('SELECT','INSERT','UPDATE','DELETE'):
            assert conn.execute("SELECT has_table_privilege('novatech_runtime',%s,%s)",('securite.'+table,droit)).fetchone()[0]
    for table in ('profils','permissions','profil_permissions','migrations','evenements'):
        for droit in ('UPDATE','DELETE','TRUNCATE'):
            assert not conn.execute("SELECT has_table_privilege('novatech_runtime',%s,%s)",('securite.'+table,droit)).fetchone()[0]
    assert conn.execute("SELECT has_table_privilege('novatech_runtime','securite.evenements','INSERT')").fetchone()[0]
    for (oid,) in conn.execute("""SELECT c.oid FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n
        ON n.oid=c.relnamespace WHERE n.nspname='securite' AND c.relkind='S'"""):
        assert conn.execute("SELECT has_sequence_privilege('novatech_runtime',%s,'USAGE')",(oid,)).fetchone()[0]
    empreintes={}
    for _,name in sorted(tables,key=lambda x:x[1]):
        rows=conn.execute(sql.SQL('SELECT row_to_json(t)::text FROM rh.{} t ORDER BY row_to_json(t)::text').format(sql.Identifier(name))).fetchall()
        empreintes[name]={'count':len(rows),'sha256':hashlib.sha256('\n'.join(x[0] for x in rows).encode()).hexdigest()}
    reference=Path('database/backups/etape78_20261029_154106/rh_fingerprints.json')
    assert empreintes==json.loads(reference.read_text()), 'Empreintes RH différentes'
    return {'migration':2,'structures':True,'rh_inchange':True,'runtime_non_privilegie':True,
            'appartenances':[r[0] for r in roles], 'schemas':schemas,'journal_append_only':True}
