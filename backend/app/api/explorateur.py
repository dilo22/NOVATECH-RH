"""Consultation locale en lecture seule ; listes et exports explicitement autorisés."""
import csv
import io
import tempfile
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.exc import SQLAlchemyError
from backend.app.db.session import get_db
from backend.app.services.explorateur import consulter, config, lignes_export, preparer

router=APIRouter(prefix='/api/explorateur',tags=['Explorateur RH'])


def parametres(request:Request,page:int=Query(1,ge=1),taille:int=Query(25,ge=1,le=100),
               q:str=Query('',max_length=100),tri:str|None=Query(None,max_length=60),sens:str=Query('asc',pattern='^(asc|desc)$'),
               site:str|None=Query(None,max_length=100),departement:str|None=Query(None,max_length=100),
               metier:str|None=Query(None,max_length=100),competence:int|None=Query(None,ge=1),niveau:int|None=Query(None,ge=1,le=5),
               resultat:str|None=Query(None,max_length=100),organisme:str|None=Query(None,max_length=100),
               validation:str|None=Query(None,max_length=100),statut:str|None=Query(None,max_length=100),
               feuille:str|None=Query(None,max_length=100),periode:str|None=Query(None,pattern='^(actuelles|historique)$')):
    autorises={'page','taille','q','tri','sens','site','departement','metier','competence','niveau','resultat','organisme','validation','statut','feuille','periode','format'}
    if not request.url.path.endswith('/export'):autorises.discard('format')
    if set(request.query_params)-autorises:raise HTTPException(422,'Paramètre inconnu')
    if any(len(request.query_params.getlist(k))>1 for k in request.query_params):raise HTTPException(422,'Paramètre répété')
    return dict(page=page,taille=taille,q=q,tri=tri,sens=sens,filtres={
        'site':site,'departement':departement,'metier':metier,'competence':competence,'niveau':niveau,
        'resultat':resultat,'organisme':organisme,'validation':validation,'statut':statut,'feuille':feuille,'periode':periode})


@router.get('/{rubrique}')
def explorer(rubrique:str,p=Depends(parametres),db=Depends(get_db)):
    try:return consulter(db,rubrique,**p)
    except ValueError as erreur:raise HTTPException(422,str(erreur)) from erreur
    except SQLAlchemyError as erreur:raise HTTPException(503,'Consultation indisponible') from erreur


def cellule_export(valeur):
    if valeur is None:return ''
    if isinstance(valeur,(int,float)):return valeur
    valeur=str(valeur)
    if valeur.lstrip().startswith(('=','+','-','@')) or valeur.startswith(('\t','\r','\n')):
        return "'"+valeur
    return valeur


@router.get('/{rubrique}/export')
def exporter(rubrique:str,format:str=Query('csv',pattern='^(csv|xlsx)$'),p=Depends(parametres),db=Depends(get_db)):
    fichier=None
    try:
        spec=config(rubrique)
        if not spec.export:raise HTTPException(403,'Export interdit pour cette rubrique')
        p={k:v for k,v in p.items() if k not in ('page','taille')}
        preparer(rubrique,**p)
        fichier=tempfile.TemporaryFile(mode='w+b')
        if format=='csv':
            sortie=io.TextIOWrapper(fichier,encoding='utf-8-sig',newline='',write_through=True)
            writer=csv.writer(sortie,delimiter=';')
            writer.writerow([titre for _,titre in spec.colonnes])
            for ligne in lignes_export(db,rubrique,**p):writer.writerow([cellule_export(v) for v in ligne])
            sortie.flush();sortie.detach()
        else:
            from openpyxl import Workbook
            classeur=Workbook(write_only=True);feuille=classeur.create_sheet('Données RH')
            feuille.append([titre for _,titre in spec.colonnes])
            for ligne in lignes_export(db,rubrique,**p):feuille.append([cellule_export(v) for v in ligne])
            classeur.save(fichier);classeur.close()
        fichier.seek(0)
    except (ValueError,SQLAlchemyError) as erreur:
        if fichier:fichier.close()
        if isinstance(erreur,ValueError):raise HTTPException(422,str(erreur)) from erreur
        raise HTTPException(503,'Export indisponible') from erreur
    except BaseException:
        if fichier:fichier.close()
        raise
    def contenu():
        try:
            while bloc:=fichier.read(65536):yield bloc
        finally:fichier.close()
    mime='text/csv; charset=utf-8' if format=='csv' else 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    return StreamingResponse(contenu(),media_type=mime,headers={
        'Content-Disposition':f'attachment; filename="novatech_{rubrique}.{format}"','Cache-Control':'no-store'})
