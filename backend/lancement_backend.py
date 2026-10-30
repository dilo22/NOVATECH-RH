"""Lanceur Windows local : start/status/stop. Aucun arrêt d'instance non gérée.

Le contrôle utilise un événement Windows privé, jamais une route HTTP.
Les erreurs sont codées : aucun texte d'exception SQL ou secret n'est journalisé.
"""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
DEPENDANCES = ('fastapi','uvicorn','sqlalchemy','psycopg','dotenv','pydantic','openpyxl')


class ErreurLancement(RuntimeError):
    def __init__(self, code, **details):
        self.code = code
        self.details = details
        super().__init__(code)


def verifier_prerequis(root):
    if sys.platform != 'win32':
        raise ErreurLancement('WINDOWS_REQUIS')
    if not (root/'.venv'/'Scripts'/'python.exe').is_file():
        raise ErreurLancement('VIRTUALENV_ABSENT')
    if Path(sys.prefix).resolve() != (root/'.venv').resolve():
        raise ErreurLancement('INTERPRETEUR_INCORRECT')
    if any(importlib.util.find_spec(name) is None for name in DEPENDANCES):
        raise ErreurLancement('DEPENDANCE_ABSENTE')


def charger_configuration(root):
    # Import différé : status/stop restent disponibles sans les dépendances API.
    from backend.app.db.configuration import charger_url_backend
    try:
        url = charger_url_backend(root/'.env.backend')
        if url.database != 'novatech' or url.port != 5432:
            raise ErreurLancement('CIBLE_POSTGRESQL_INCORRECTE')
        if url.host not in ('localhost','127.0.0.1','::1'):
            raise ErreurLancement('HOTE_POSTGRESQL_NON_LOCAL')
        return url
    except ErreurLancement:
        raise
    except Exception:
        raise ErreurLancement('CONFIGURATION_BACKEND_INVALIDE') from None


def proprietaires_port(port):
    owners = set()
    for protocol in ('tcp','tcpv6'):
        try:
            result = subprocess.run(['netstat','-ano','-p',protocol],capture_output=True,
                timeout=5,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),check=True)
        except (OSError,subprocess.SubprocessError):
            raise ErreurLancement('INVENTAIRE_PORT_INDISPONIBLE') from None
        for line in result.stdout.decode('oem' if os.name=='nt' else 'utf-8',errors='replace').splitlines():
            fields = line.split()
            if len(fields)==5 and fields[0]=='TCP' and fields[3]=='LISTENING':
                if fields[1].rsplit(':',1)[-1]==str(port) and fields[4].isdigit():
                    owners.add((int(fields[4]),fields[1]))
    return [{'pid':pid,'adresse':address} for pid,address in sorted(owners)]


def reserver_port(port):
    owners = proprietaires_port(port)
    if owners:
        raise ErreurLancement('PORT_OCCUPE_OU_INDISPONIBLE',port=port,proprietaires=owners)
    listener = socket.socket(socket.AF_INET,socket.SOCK_STREAM)
    try:
        if hasattr(socket,'SO_EXCLUSIVEADDRUSE'):
            listener.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        listener.bind(('127.0.0.1',port))
        listener.listen(128)
        listener.setblocking(False)
        return listener
    except OSError:
        listener.close()
        raise ErreurLancement('PORT_OCCUPE_OU_INDISPONIBLE',port=port,
            proprietaires=proprietaires_port(port)) from None


def identifiant_root(root):
    return hashlib.sha256(str(root.resolve()).casefold().encode()).hexdigest()[:24]


@contextmanager
def VerrouInstance(root,port):
    from backend.controle_windows import MutexLocal
    with MutexLocal('Local\\NOVATECH_RH_Backend_'+identifiant_root(root)+'_'+str(port)):
        yield


class EtatLocal:
    def __init__(self,root,port,dossier=None):
        self.root = root.resolve()
        self.port = port
        base = Path(dossier) if dossier else Path(os.environ.get('LOCALAPPDATA',str(Path.home()/'AppData'/'Local')))/'NOVATECH-RH'/'backend'
        self.dossier = base/identifiant_root(root)/('port_'+str(port))
        self.fichier = self.dossier/'instance.json'
        self.lock = threading.RLock()

    def preparer(self):
        from backend.controle_windows import proteger_dossier
        self.dossier.mkdir(parents=True,exist_ok=True)
        proteger_dossier(self.dossier)

    def lire(self):
        try:
            if self.fichier.stat().st_size>16384:
                return None
            data = json.loads(self.fichier.read_text(encoding='utf-8'))
            prefix = 'Local\\NOVATECH_RH_Stop_'+identifiant_root(self.root)+'_'+str(self.port)+'_'
            valid = (data.get('version')==1 and data.get('root')==str(self.root)
                and data.get('port')==self.port and type(data.get('pid')) is int
                and data['pid']>0 and type(data.get('creation')) is int and data['creation']>0
                and data.get('etat') in ('demarrage','actif','arret_demande')
                and isinstance(data.get('instance'),str)
                and re.fullmatch(r'[0-9a-f]{32}',data['instance'])
                and isinstance(data.get('evenement'),str)
                and data['evenement']==prefix+data['instance']
                and data.get('securite')=={'base':'novatech','port_postgresql':5432,
                    'compte':'novatech_runtime','superutilisateur':False,'lecture_seule':True,
                    'create_schemas':False,'tables_rh':19,'tables_securite':8,'migration':2})
            datetime.fromisoformat(data['demarre_le'])
            return data if valid else None
        except (OSError,ValueError,AttributeError,TypeError,KeyError):
            return None

    def ecrire(self,data):
        with self.lock:
            path = None
            try:
                with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=self.dossier,delete=False) as f:
                    path = Path(f.name)
                    json.dump(data,f)
                os.replace(path,self.fichier)
            finally:
                if path is not None:
                    path.unlink(missing_ok=True)

    def retirer(self,pid,instance):
        with self.lock:
            current = self.lire()
            if current and current['pid']==pid and current['instance']==instance:
                self.fichier.unlink(missing_ok=True)


_journal = None


def emettre(code,**details):
    record = {'evenement':code,'date_utc':datetime.now(timezone.utc).isoformat(),**details}
    line = json.dumps(record,ensure_ascii=True)
    if _journal:
        _journal.info(line)
    try:
        print(line,flush=True)
    except (BrokenPipeError,OSError):
        pass


def preparer_journal(etat):
    global _journal
    logger = logging.getLogger('novatech.lanceur')
    logger.handlers.clear()
    logger.propagate = False
    logger.setLevel(logging.INFO)
    handler = RotatingFileHandler(etat.dossier/'diagnostic.log',maxBytes=1024*1024,backupCount=3,encoding='utf-8')
    handler.setFormatter(logging.Formatter('%(message)s'))
    logger.addHandler(handler)
    _journal = logger


class JournalServeurExpurge(logging.Handler):
    def emit(self,record):
        # Ne jamais formater record.msg/args/traceback : ils peuvent contenir une URL.
        if record.levelno>=logging.ERROR:
            emettre('ERREUR_SERVEUR',niveau=record.levelname)


def examiner_instance(etat):
    from backend.controle_windows import creation_processus
    owners = proprietaires_port(etat.port)
    data = etat.lire()
    managed = bool(data and creation_processus(data['pid'])==data['creation']
        and (set(o['pid'] for o in owners)=={data['pid']}
             or (not owners and data['etat']=='arret_demande')))
    return data, owners, managed


def statut(etat):
    data, owners, managed = examiner_instance(etat)
    if managed:
        emettre('ETAT',port=etat.port,geree=True,pid=data['pid'],etat=data['etat'],
            securite_verifiee_au_demarrage=data.get('securite'),demarre_le=data.get('demarre_le'))
        return 0
    emettre('ETAT',port=etat.port,geree=False,etat='externe' if owners else 'arrete',proprietaires=owners)
    return 3 if owners else 0


def arreter(etat,timeout):
    from backend.controle_windows import EvenementLocal,creation_processus
    data, owners, managed = examiner_instance(etat)
    if not managed:
        raise ErreurLancement('ARRET_REFUSE_INSTANCE_NON_GEREE',port=etat.port,proprietaires=owners)
    # Événement unique par incarnation, handle ouvert avant la dernière vérification.
    with EvenementLocal(data['evenement']) as event:
        final, owners, valid = examiner_instance(etat)
        if not valid or final['pid']!=data['pid'] or final.get('instance')!=data.get('instance'):
            raise ErreurLancement('ARRET_REFUSE_IDENTITE_MODIFIEE')
        event.demander()
        emettre('ARRET_DEMANDE',pid=data['pid'],port=etat.port)
        deadline = time.monotonic()+timeout
        while time.monotonic()<deadline:
            if creation_processus(data['pid'])!=data['creation']:
                owners = proprietaires_port(etat.port)
                emettre('ARRET_CONFIRME',pid=data['pid'],port=etat.port,
                    port_libre=not owners,proprietaires=owners)
                return 0
            time.sleep(.05)
    emettre('ARRET_EN_ATTENTE',pid=data['pid'],port=etat.port)
    return 4


def demarrer(root,port,state_dir=None):
    from backend.controle_windows import EvenementLocal,creation_processus
    verifier_prerequis(root)
    with VerrouInstance(root,port):
        listener = reserver_port(port)
        etat = EtatLocal(root,port,state_dir)
        event = None
        engine = None
        monitor = None
        finished = threading.Event()
        control_failed = threading.Event()
        pid = os.getpid()
        instance = uuid.uuid4().hex
        metadata = None
        try:
            etat.preparer()
            preparer_journal(etat)
            url = charger_configuration(root)
            from sqlalchemy import event as sqlalchemy_event, text
            from backend.app.main import app, engine
            from backend.app.db.controle_runtime import verifier_runtime
            if engine.url != url:
                raise ErreurLancement('CONFIGURATION_MODIFIEE_PENDANT_DEMARRAGE')
            def connect_timeout(dialect,conn_rec,cargs,cparams):
                cparams['connect_timeout'] = 5
            sqlalchemy_event.listen(engine,'do_connect',connect_timeout)
            # Même moteur que FastAPI, audit dans une transaction en lecture seule.
            with engine.connect() as c:
                c.execute(text("SET LOCAL statement_timeout='5s'"))
                security = verifier_runtime(c)
            name = 'Local\\NOVATECH_RH_Stop_'+identifiant_root(root)+'_'+str(port)+'_'+instance
            event = EvenementLocal(name,creer=True)
            metadata = {'version':1,'root':str(root.resolve()),'port':port,'pid':pid,
                'creation':creation_processus(pid),'instance':instance,'evenement':name,
                'etat':'demarrage','securite':security,
                'demarre_le':datetime.now(timezone.utc).isoformat()}
            if metadata['creation'] is None:
                raise ErreurLancement('IDENTITE_WINDOWS_INACCESSIBLE')
            etat.ecrire(metadata)
            import uvicorn
            for log_name in ('uvicorn','uvicorn.error'):
                logger = logging.getLogger(log_name)
                logger.handlers = [JournalServeurExpurge()]
                logger.propagate = False
            server = uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=port,
                reload=False,workers=1,access_log=False,log_config=None,
                timeout_graceful_shutdown=None))
            def controle():
                published = False
                try:
                    while not finished.is_set():
                        if event.attendre(50):
                            metadata['etat'] = 'arret_demande'
                            etat.ecrire(metadata)
                            server.should_exit = True
                            return
                        if server.started and not published:
                            published = True
                            metadata['etat'] = 'actif'
                            etat.ecrire(metadata)
                            emettre('DEMARRE',pid=pid,port=port,reload=False,securite=security)
                except Exception:
                    control_failed.set()
                    server.should_exit = True
                    emettre('CONTROLE_LOCAL_INDISPONIBLE',pid=pid)
            monitor = threading.Thread(target=controle,name='novatech-controle',daemon=True)
            monitor.start()
            server.run(sockets=[listener])
            if control_failed.is_set():
                raise ErreurLancement('CONTROLE_LOCAL_INDISPONIBLE')
            if not server.started and metadata['etat']!='arret_demande':
                raise ErreurLancement('SERVEUR_NON_DEMARRE')
            emettre('TERMINE',pid=pid,port=port)
            return 0
        finally:
            finished.set()
            if monitor:
                monitor.join(timeout=2)
            if event:
                event.close()
            listener.close()
            if engine is not None:
                engine.dispose()
            if metadata:
                etat.retirer(pid,instance)


def main(argv=None):
    class ArgumentsExpurges(argparse.ArgumentParser):
        def error(self,message):
            raise ErreurLancement('ARGUMENT_INVALIDE')
    parser = ArgumentsExpurges(description='Backend NOVATECH RH local, sans reload')
    parser.add_argument('commande',choices=('start','status','stop'))
    parser.add_argument('--port',type=int,default=8000)
    parser.add_argument('--state-dir',type=Path,help='Dossier local, notamment pour les essais isolés')
    parser.add_argument('--timeout',type=float,default=30,help="Attente maximale de stop, sans arrêt forcé")
    try:
        args = parser.parse_args(argv)
        if not 1024<=args.port<=65535 or not 0<args.timeout<=180:
            raise ErreurLancement('ARGUMENT_INVALIDE')
        if sys.platform != 'win32':
            raise ErreurLancement('WINDOWS_REQUIS')
        if args.commande=='start':
            return demarrer(ROOT,args.port,args.state_dir)
        etat = EtatLocal(ROOT,args.port,args.state_dir)
        return statut(etat) if args.commande=='status' else arreter(etat,args.timeout)
    except KeyboardInterrupt:
        emettre('INTERRUPTION_CONSOLE')
        return 0
    except Exception as error:
        from backend.controle_windows import ErreurWindows
        # L'attribut code ne vient que de nos exceptions à vocabulaire fixe.
        if isinstance(error,ErreurLancement):
            code, details = error.code,error.details
        elif isinstance(error,ErreurWindows):
            code, details = str(error),{}
        else:
            # Ne pas importer SQLAlchemy ici : l'erreur peut être sa dépendance absente.
            controlled = (type(error).__module__=='backend.app.db.controle_runtime'
                and type(error).__name__=='ErreurControleRuntime')
            code = error.code if controlled else 'ECHEC_LANCEUR'
            details = {}
        emettre(code,**details)
        return 1
    finally:
        if _journal:
            for handler in _journal.handlers[:]:
                handler.close()
                _journal.removeHandler(handler)


if __name__=='__main__':
    raise SystemExit(main())
