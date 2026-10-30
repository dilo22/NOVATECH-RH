"""Commande préparée pour une autorisation ultérieure ; jamais exécutée au démarrage."""
import argparse
import getpass
import hmac
import json
import sys
import warnings


def main(argv=None):
    class ArgumentsPrives(argparse.ArgumentParser):
        def error(self,message):
            raise ValueError('ARGUMENT_INVALIDE')
    parser = ArgumentsPrives(description='Initialisation locale explicite du premier administrateur')
    parser.add_argument('--creer',action='store_true')
    parser.add_argument('--identifiant',default='admin')
    parser.add_argument('--longueur-minimale',type=int)
    moteur = None
    try:
        args = parser.parse_args(argv)
        if not args.creer:
            print(json.dumps({'etat':'preparation_seulement','creation_effectuee':False}))
            return 0
        if not sys.stdin.isatty():
            raise ValueError('TERMINAL_INTERACTIF_REQUIS')
        if args.longueur_minimale is None:
            raise ValueError('POLITIQUE_EXPLICITE_REQUISE')
        confirmation = input('Saisir INITIALISER pour confirmer la création explicite : ')
        if confirmation!='INITIALISER':
            raise ValueError('INITIALISATION_ANNULEE')
        with warnings.catch_warnings():
            warnings.simplefilter('error',getpass.GetPassWarning)
            secret = getpass.getpass('Mot de passe initial (saisie masquée) : ')
            repeated = getpass.getpass('Confirmation (saisie masquée) : ')
        if not hmac.compare_digest(secret.encode('utf-8'),repeated.encode('utf-8')):
            raise ValueError('CONFIRMATION_DIFFERENTE')
        from backend.app.db.securite import creer_moteur_technique,transaction_technique
        from backend.app.securite.initialisation import creer_premier_administrateur
        moteur = creer_moteur_technique()
        with transaction_technique(moteur) as connexion:
            creer_premier_administrateur(connexion,args.identifiant,secret,
                longueur_minimale=args.longueur_minimale)
        print(json.dumps({'etat':'administrateur_initialise','changement_requis':True}))
        return 0
    except (Exception,KeyboardInterrupt):
        # Ni arguments, ni texte SQL, ni exception brute : seules les opérations
        # futures explicitement autorisées pourront lancer cette commande.
        print(json.dumps({'etat':'initialisation_non_effectuee'}))
        return 1
    finally:
        if moteur is not None:
            moteur.dispose()


if __name__=='__main__':
    raise SystemExit(main())
