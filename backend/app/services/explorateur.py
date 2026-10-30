"""Catalogue fermé de consultations RH. Aucun SQL, nom de colonne ou chemin libre."""
from dataclasses import dataclass
from sqlalchemy import text


@dataclass(frozen=True)
class Rubrique:
    titre: str
    source: str
    colonnes: tuple
    filtres: dict
    export: bool = True


COURANT = "{a}.date_debut <= CURRENT_DATE AND ({a}.date_fin IS NULL OR {a}.date_fin >= CURRENT_DATE)"


def cols(*champs):
    return tuple(champ.split('|',1) for champ in champs)


RUBRIQUES = {
 'salaries': Rubrique('Salariés', """SELECT s.id AS _id,s.matricule,s.nom,s.prenom,s.date_embauche,s.statut_source,
    (SELECT string_agg(DISTINCT a.code_site, ', ' ORDER BY a.code_site) FROM rh.affectations a
     WHERE a.salarie_id=s.id AND """+COURANT.format(a='a')+""") AS sites_actuels,
    (SELECT string_agg(DISTINCT d.libelle, ', ' ORDER BY d.libelle) FROM rh.affectations a
     JOIN rh.departements d ON d.code_departement=a.code_departement
     WHERE a.salarie_id=s.id AND """+COURANT.format(a='a')+""") AS departements_actuels,
    (SELECT string_agg(DISTINCT m.intitule, ', ' ORDER BY m.intitule) FROM rh.occupations_postes o
     JOIN rh.postes p ON p.code_poste=o.code_poste JOIN rh.metiers m ON m.code_metier=p.code_metier
     WHERE o.salarie_id=s.id AND """+COURANT.format(a='o')+""") AS metiers_actuels,
    (SELECT string_agg(concat(a.code_site,' / ',a.code_departement,' : ',a.date_debut,' → ',coalesce(a.date_fin::text,'sans fin renseignée')), '; ' ORDER BY a.date_debut DESC,a.id DESC)
     FROM rh.affectations a WHERE a.salarie_id=s.id AND """+COURANT.format(a='a')+""") AS affectations_actuelles
    FROM rh.salaries s""",
    cols('matricule|Matricule','nom|Nom','prenom|Prénom','sites_actuels|Sites actuels','departements_actuels|Départements actuels',
         'metiers_actuels|Métiers (occupations actuelles)','affectations_actuelles|Affectations actuelles','date_embauche|Embauche','statut_source|Statut source'),
    {'site':'Site','departement':'Département','metier':'Métier','statut':'Statut source','periode':'Périmètre des filtres'}),
 'sites': Rubrique('Sites', """SELECT s.code_site AS _id,s.code_site,s.ville,s.region,
    (SELECT count(DISTINCT a.salarie_id) FROM rh.affectations a WHERE a.code_site=s.code_site) AS salaries_historiques,
    (SELECT count(DISTINCT a.salarie_id) FROM rh.affectations a WHERE a.code_site=s.code_site AND """+COURANT.format(a='a')+""") AS salaries_actuels FROM rh.sites s""",
    cols('code_site|Code site','ville|Ville','region|Région','salaries_actuels|Salariés actuels','salaries_historiques|Salariés avec affectation enregistrée'), {'site':'Site'}),
 'departements': Rubrique('Départements', """SELECT d.code_departement AS _id,d.code_departement,d.libelle,
    (SELECT count(DISTINCT a.salarie_id) FROM rh.affectations a WHERE a.code_departement=d.code_departement) AS salaries_historiques,
    (SELECT count(DISTINCT a.salarie_id) FROM rh.affectations a WHERE a.code_departement=d.code_departement AND """+COURANT.format(a='a')+""") AS salaries_actuels FROM rh.departements d""",
    cols('code_departement|Code','libelle|Département','salaries_actuels|Salariés actuels','salaries_historiques|Salariés avec affectation enregistrée'), {'departement':'Département'}),
 'formations': Rubrique('Formations suivies', """SELECT f.id AS _id,s.matricule,s.nom,s.prenom,c.intitule AS formation,
    f.date_formation,f.date_expiration,f.resultat,f.organisme FROM rh.formations_suivies f
    JOIN rh.salaries s ON s.id=f.salarie_id JOIN rh.catalogue_formations c ON c.id=f.formation_id""",
    cols('matricule|Matricule','nom|Nom','prenom|Prénom','formation|Formation','date_formation|Date','date_expiration|Expiration','resultat|Résultat enregistré','organisme|Organisme'),
    {'resultat':'Résultat','organisme':'Organisme'}),
 'competences': Rubrique('Compétences attribuées', """SELECT sc.id AS _id,s.matricule,s.nom,s.prenom,c.libelle AS competence,
    sc.competence_id,sc.niveau,sc.validation,sc.date_evaluation FROM rh.salarie_competences sc
    JOIN rh.salaries s ON s.id=sc.salarie_id JOIN rh.competences c ON c.id=sc.competence_id""",
    cols('matricule|Matricule','nom|Nom','prenom|Prénom','competence|Compétence enregistrée','niveau|Niveau','validation|Validation','date_evaluation|Date évaluation'),
    {'competence':'Compétence','niveau':'Niveau','validation':'Validation'}),
 'anomalies': Rubrique('Anomalies documentées', """SELECT a.id AS _id,a.id_incident_source,a.matricule_source AS matricule,
    a.type_anomalie,a.statut,a.date_signalement,a.feuille_source,a.numero_ligne,a.detectee_le,
    l.nom_fichier AS rapport_source,l.statut AS statut_lot FROM rh.anomalies_import a
    LEFT JOIN rh.lots_import l ON l.id=a.lot_import_id""",
    cols('id_incident_source|Incident source','matricule|Matricule source (non garanti)','type_anomalie|Type','statut|Statut enregistré',
         'date_signalement|Signalement','feuille_source|Feuille source','numero_ligne|Ligne source','rapport_source|Rapport source','statut_lot|Statut du lot','detectee_le|Enregistrée le'),
    {'statut':'Statut','feuille':'Feuille source'}, False),
}


def config(rubrique):
    if rubrique not in RUBRIQUES:
        raise ValueError('Rubrique inconnue')
    return RUBRIQUES[rubrique]


def preparer(rubrique, q='', tri=None, sens='asc', filtres=None):
    spec=config(rubrique)
    filtres={k:v for k,v in (filtres or {}).items() if v is not None and v!=''}
    if set(filtres)-spec.filtres.keys():raise ValueError('Filtre non autorisé pour cette rubrique')
    if sens not in ('asc','desc'):raise ValueError('Sens du tri invalide')
    tri=tri or spec.colonnes[0][0]
    if tri not in dict(spec.colonnes):raise ValueError('Colonne de tri non autorisée')
    params={};conditions=[]
    if q.strip():
        params['q']='%'+q.strip().lower().replace('!','!!').replace('%','!%').replace('_','!_')+'%'
        champs=','.join(f'CAST(b.{cle} AS text)' for cle,_ in spec.colonnes)
        conditions.append(f"lower(concat_ws(' ',{champs})) LIKE :q ESCAPE '!' ")
    periode=filtres.get('periode','actuelles')
    if periode not in ('actuelles','historique'):raise ValueError('Périmètre invalide')
    if rubrique=='salaries':
        aff=['a.salarie_id=b._id']
        if periode=='actuelles':aff.append(COURANT.format(a='a'))
        for cle,col in (('site','code_site'),('departement','code_departement')):
            if cle in filtres:
                params[cle]=filtres[cle];aff.append(f'a.{col}=:{cle}')
        if 'site' in filtres or 'departement' in filtres:
            conditions.append('EXISTS (SELECT 1 FROM rh.affectations a WHERE '+' AND '.join(aff)+')')
        if 'metier' in filtres:
            params['metier']=filtres['metier']
            dates=' AND '+COURANT.format(a='o') if periode=='actuelles' else ''
            conditions.append('EXISTS (SELECT 1 FROM rh.occupations_postes o JOIN rh.postes p ON p.code_poste=o.code_poste WHERE o.salarie_id=b._id AND p.code_metier=:metier'+dates+')')
    colonnes={'site':'code_site','departement':'code_departement','statut':'statut_source' if rubrique=='salaries' else 'statut',
              'competence':'competence_id','niveau':'niveau','validation':'validation','resultat':'resultat','organisme':'organisme','feuille':'feuille_source'}
    for cle,valeur in filtres.items():
        if cle=='periode' or (rubrique=='salaries' and cle in ('site','departement','metier')):continue
        params[cle]=valeur;conditions.append(f'b.{colonnes[cle]}=:{cle}')
    where=' AND '.join(conditions) or 'TRUE'
    base=f'WITH donnees AS ({spec.source}), filtre AS (SELECT * FROM donnees b WHERE {where}) '
    ordre=f'{tri} {sens.upper()} NULLS LAST, _id ASC'
    return spec,base,ordre,params


def options_filtres(db,rubrique):
    spec=config(rubrique);resultat={}
    requetes={
        'site':'SELECT code_site,ville FROM rh.sites ORDER BY code_site',
        'departement':'SELECT code_departement,libelle FROM rh.departements ORDER BY code_departement',
        'metier':'SELECT code_metier,intitule FROM rh.metiers ORDER BY code_metier',
        'competence':'SELECT id,libelle FROM rh.competences ORDER BY libelle',
    }
    distinct={'statut':'statut_source' if rubrique=='salaries' else 'statut','resultat':'resultat','organisme':'organisme','validation':'validation','feuille':'feuille_source'}
    for cle in spec.filtres:
        if cle=='periode':resultat[cle]=[{'valeur':'actuelles','libelle':'Affectations actuelles'},{'valeur':'historique','libelle':'Toutes affectations enregistrées'}]
        elif cle=='niveau':resultat[cle]=[{'valeur':str(n),'libelle':str(n)} for n in range(1,6)]
        else:
            sql=requetes.get(cle)
            if sql is None:
                col=distinct[cle];sql=f'SELECT DISTINCT {col},{col} FROM ({spec.source}) b WHERE {col} IS NOT NULL ORDER BY 1'
            resultat[cle]=[{'valeur':str(v),'libelle':str(l)} for v,l in db.execute(text(sql)).all()]
    return resultat


def consulter(db,rubrique,page=1,taille=25,q='',tri=None,sens='asc',filtres=None):
    if page<1 or not 1<=taille<=100:raise ValueError('Pagination invalide')
    spec,base,ordre,params=preparer(rubrique,q,tri,sens,filtres)
    params.update(limite=taille,decalage=(page-1)*taille)
    sql=base+f""", totaux AS (SELECT (SELECT count(*) FROM donnees) AS total,count(*) AS filtres FROM filtre),
      selection AS (SELECT * FROM filtre ORDER BY {ordre} LIMIT :limite OFFSET :decalage)
      SELECT t.total AS _total,t.filtres AS _filtres,s.* FROM totaux t LEFT JOIN selection s ON TRUE
      ORDER BY {ordre}"""
    lignes=db.execute(text(sql),params).mappings().all()
    return {'rubrique':rubrique,'titre':spec.titre,'page':page,'taille':taille,
        'total':lignes[0]['_total'],'filtres':lignes[0]['_filtres'],
        'colonnes':[{'cle':k,'titre':v} for k,v in spec.colonnes],
        'resultats':[{cle:l[cle] for cle in ('_id',)+tuple(k for k,_ in spec.colonnes)} for l in lignes if l['_id'] is not None],
        'options':options_filtres(db,rubrique),'filtres_disponibles':spec.filtres,'export_autorise':spec.export}


def lignes_export(db,rubrique,q='',tri=None,sens='asc',filtres=None):
    spec,base,ordre,params=preparer(rubrique,q,tri,sens,filtres)
    if not spec.export:raise PermissionError('Export interdit pour cette rubrique')
    selection=','.join(k for k,_ in spec.colonnes)
    resultat=db.execute(text(base+f'SELECT {selection} FROM filtre ORDER BY {ordre}'),params,
                        execution_options={'stream_results':True})
    try:
        for ligne in resultat.mappings().yield_per(500):
            yield [ligne[k] for k,_ in spec.colonnes]
    finally:resultat.close()
