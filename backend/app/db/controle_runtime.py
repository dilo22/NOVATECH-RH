"""Préconditions du lanceur : catalogues seulement, aucune écriture ni réparation."""
import ipaddress
from sqlalchemy import text


class ErreurControleRuntime(RuntimeError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


TABLES_RH = frozenset(('sites', 'departements', 'metiers', 'salaries', 'contrats',
    'postes', 'affectations', 'occupations_postes', 'competences', 'salarie_competences',
    'catalogue_formations', 'formations_suivies', 'types_absence', 'absences',
    'evaluations', 'remunerations', 'postes_ouverts', 'lots_import', 'anomalies_import'))
COLONNES_SECURITE = {
    'profils': {'code'}, 'permissions': {'code'},
    'profil_permissions': {'profil', 'permission'},
    'utilisateurs': {'id','identifiant','mot_de_passe','profil','actif','changement_requis','cree_le'},
    'sessions': {'empreinte','utilisateur_id','cree_le','expire_le','dernier_acces','revoquee'},
    'tentatives': {'cle','echecs','fenetre'},
    'evenements': {'id','auteur_id','date_evenement','action','cible_id','changements'},
    'migrations': {'version','appliquee_le'},
}
PROFILS = {'administrateur', 'lecture', 'lecture_ecriture'}
PERMISSIONS = {'rh.consulter', 'utilisateurs.gerer', 'historique.consulter'}
ATTRIBUTIONS = {('administrateur','rh.consulter'), ('administrateur','utilisateurs.gerer'),
    ('administrateur','historique.consulter'), ('lecture','rh.consulter'),
    ('lecture_ecriture','rh.consulter')}
DROITS = ('SELECT','INSERT','UPDATE','DELETE','TRUNCATE','REFERENCES','TRIGGER','MAINTAIN')


def droits_attendus(schema, table):
    if schema == 'rh':
        return {'SELECT'}
    if table in ('utilisateurs', 'sessions', 'tentatives'):
        return {'SELECT','INSERT','UPDATE','DELETE'}
    return {'SELECT','INSERT'} if table == 'evenements' else {'SELECT'}


def collecter_etat_runtime(connexion):
    """Connexions SQLAlchemy ; tous les noms métier proviennent des catalogues."""
    def rows(sql, params=None):
        return [dict(r) for r in connexion.execute(text(sql), params or {}).mappings()]
    identity = rows("""SELECT current_database() AS database, inet_server_port() AS port,
        host(inet_server_addr()) AS server_address,
        current_user AS username, current_setting('server_version_num')::int AS version,
        current_setting('transaction_read_only') AS read_only,
        rolsuper AS superuser,rolcreatedb AS createdb,rolcreaterole AS createrole,
        rolreplication AS replication,rolbypassrls AS bypassrls
        FROM pg_catalog.pg_roles WHERE rolname=current_user""")[0]
    memberships = rows("""SELECT rolname FROM pg_catalog.pg_roles
        WHERE pg_has_role(current_user,oid,'MEMBER')""")
    database = rows("""SELECT has_database_privilege(current_user,current_database(),'CONNECT') AS connect,
        has_database_privilege(current_user,current_database(),'CREATE') AS create""")[0]
    schemas = rows("""SELECT nspname AS name,pg_get_userbyid(nspowner) AS owner,
        has_schema_privilege(current_user,oid,'USAGE') AS usage,
        has_schema_privilege(current_user,oid,'CREATE') AS create
        FROM pg_catalog.pg_namespace WHERE nspname NOT LIKE 'pg_%'
        AND nspname <> 'information_schema'""")
    tables = rows("""SELECT n.nspname AS schema,c.relname AS name,
        pg_get_userbyid(c.relowner) AS owner,
        ARRAY(SELECT p FROM unnest(CAST(:rights AS text[])) p
              WHERE has_table_privilege(current_user,c.oid,p)) AS rights,
        ARRAY(SELECT p FROM unnest(CAST(:rights AS text[])) p
              WHERE has_table_privilege(current_user,c.oid,p || ' WITH GRANT OPTION')) AS grants,
        ARRAY(SELECT DISTINCT p FROM pg_catalog.pg_attribute a
              CROSS JOIN unnest(ARRAY['INSERT','UPDATE','REFERENCES']) p
              WHERE a.attrelid=c.oid AND a.attnum>0 AND NOT a.attisdropped
              AND has_column_privilege(current_user,c.oid,a.attnum,p)) AS column_rights,
        ARRAY(SELECT DISTINCT p FROM pg_catalog.pg_attribute a
              CROSS JOIN unnest(ARRAY['SELECT','INSERT','UPDATE','REFERENCES']) p
              WHERE a.attrelid=c.oid AND a.attnum>0 AND NOT a.attisdropped
              AND has_column_privilege(current_user,c.oid,a.attnum,p || ' WITH GRANT OPTION')) AS column_grants
        FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname IN ('rh','securite') AND c.relkind IN ('r','p')""", {'rights':list(DROITS)})
    columns = rows("""SELECT c.relname AS table_name,a.attname AS column_name
        FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
        JOIN pg_catalog.pg_attribute a ON a.attrelid=c.oid
        WHERE n.nspname='securite' AND c.relkind='r' AND a.attnum>0 AND NOT a.attisdropped""")
    sequences = rows("""SELECT c.relname AS name,pg_get_userbyid(c.relowner) AS owner,
        ARRAY(SELECT p FROM unnest(ARRAY['USAGE','SELECT','UPDATE']) p
              WHERE has_sequence_privilege(current_user,c.oid,p)) AS rights,
        ARRAY(SELECT p FROM unnest(ARRAY['USAGE','SELECT','UPDATE']) p
              WHERE has_sequence_privilege(current_user,c.oid,p || ' WITH GRANT OPTION')) AS grants
        FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname='securite' AND c.relkind='S'""")
    rh_sequences = rows("""SELECT c.relname AS name
        FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname='rh' AND c.relkind='S' AND
        (has_sequence_privilege(current_user,c.oid,'USAGE') OR
         has_sequence_privilege(current_user,c.oid,'SELECT') OR
         has_sequence_privilege(current_user,c.oid,'UPDATE'))""")
    return {'identity':identity, 'memberships':[r['rolname'] for r in memberships],
        'database_rights':database, 'schemas':schemas, 'tables':tables,
        'columns':columns, 'sequences':sequences, 'rh_sequences':rh_sequences,
        'migrations':[r['version'] for r in rows('SELECT version FROM securite.migrations')],
        'profiles':[r['code'] for r in rows('SELECT code FROM securite.profils')],
        'permissions':[r['code'] for r in rows('SELECT code FROM securite.permissions')],
        'assignments':[(r['profil'],r['permission']) for r in rows('SELECT profil,permission FROM securite.profil_permissions')]}


def valider_etat_runtime(etat):
    """Validation pure, également utilisée sur fixtures fictives par les tests."""
    def require(condition, code):
        if not condition:
            raise ErreurControleRuntime(code)
    identity = etat['identity']
    require(identity['database']=='novatech' and identity['port']==5432
        and identity['username']=='novatech_runtime' and 180000<=identity['version']<190000
        and identity['read_only']=='on', 'IDENTITE_SQL_INCORRECTE')
    try:
        local = ipaddress.ip_address(identity['server_address']).is_loopback
    except (ValueError,KeyError,TypeError):
        local = False
    require(local, 'HOTE_POSTGRESQL_NON_LOCAL')
    require(not any(identity[k] for k in ('superuser','createdb','createrole','replication','bypassrls')),
        'ROLE_PRIVILEGIE')
    require(set(etat['memberships'])=={'novatech_runtime'}, 'APPARTENANCE_INTERDITE')
    require(etat['database_rights']=={'connect':True,'create':False}, 'DROITS_BASE_INCORRECTS')
    schemas = {r['name']:r for r in etat['schemas']}
    require(all(k in schemas and schemas[k]['usage'] for k in ('public','rh','securite'))
        and all(not s['create'] and s['owner']!='novatech_runtime' for s in schemas.values()),
        'DROITS_SCHEMAS_INCORRECTS')
    tables = {(r['schema'],r['name']):r for r in etat['tables']}
    require(set(tables)=={('rh',t) for t in TABLES_RH}|{('securite',t) for t in COLONNES_SECURITE},
        'TABLES_INCOMPLETES')
    for (schema,name), row in tables.items():
        expected = droits_attendus(schema,name)
        require(row['owner']!='novatech_runtime' and set(row['rights'])==expected
            and not row['grants'] and not row['column_grants']
            and set(row['column_rights'])<=expected,
            'PRIVILEGES_RH_INCORRECTS' if schema=='rh' else 'PRIVILEGES_TECHNIQUES_INCORRECTS')
    columns = {}
    for row in etat['columns']:
        columns.setdefault(row['table_name'],set()).add(row['column_name'])
    require(columns==COLONNES_SECURITE, 'STRUCTURES_SECURITE_INCOMPLETES')
    sequences = {r['name']:r for r in etat['sequences']}
    require(set(sequences)=={'utilisateurs_id_seq','evenements_id_seq'}
        and all(set(r['rights'])=={'USAGE','SELECT'} and not r['grants']
                and r['owner']!='novatech_runtime' for r in sequences.values()), 'DROITS_SEQUENCES_INCORRECTS')
    require(not etat['rh_sequences'], 'DROITS_SEQUENCES_RH_INTERDITS')
    require(etat['migrations']==[2], 'MIGRATION_INCOMPATIBLE')
    require(set(etat['profiles'])==PROFILS and set(etat['permissions'])==PERMISSIONS
        and set(etat['assignments'])==ATTRIBUTIONS, 'REFERENTIEL_SECURITE_INCORRECT')
    return {'base':identity['database'], 'port_postgresql':identity['port'],
        'compte':identity['username'], 'superutilisateur':False, 'lecture_seule':True,
        'create_schemas':False, 'tables_rh':len(TABLES_RH),
        'tables_securite':len(COLONNES_SECURITE), 'migration':2}


def verifier_runtime(connexion):
    return valider_etat_runtime(collecter_etat_runtime(connexion))
