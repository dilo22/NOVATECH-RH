-- Étape 78 : tables techniques uniquement. Exécution explicite après sauvegarde.
CREATE SCHEMA securite;
CREATE TABLE securite.profils (
    code text PRIMARY KEY CHECK (code IN ('administrateur','lecture','lecture_ecriture'))
);
INSERT INTO securite.profils VALUES ('administrateur'),('lecture'),('lecture_ecriture');
CREATE TABLE securite.permissions (code text PRIMARY KEY);
INSERT INTO securite.permissions VALUES ('rh.consulter'),('utilisateurs.gerer'),('historique.consulter');
CREATE TABLE securite.profil_permissions (
    profil text REFERENCES securite.profils(code),
    permission text REFERENCES securite.permissions(code),
    PRIMARY KEY(profil,permission)
);
INSERT INTO securite.profil_permissions VALUES
('administrateur','rh.consulter'),('administrateur','utilisateurs.gerer'),
('administrateur','historique.consulter'),('lecture','rh.consulter'),('lecture_ecriture','rh.consulter');
CREATE TABLE securite.utilisateurs (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    identifiant text NOT NULL UNIQUE CHECK (identifiant ~ '^[a-z0-9][a-z0-9_.-]{2,63}$'),
    mot_de_passe text NOT NULL,
    profil text NOT NULL REFERENCES securite.profils(code),
    actif boolean NOT NULL DEFAULT true,
    changement_requis boolean NOT NULL DEFAULT true,
    cree_le timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE securite.sessions (
    empreinte text PRIMARY KEY,
    utilisateur_id bigint NOT NULL REFERENCES securite.utilisateurs(id),
    cree_le timestamptz NOT NULL DEFAULT clock_timestamp(),
    expire_le timestamptz NOT NULL,
    dernier_acces timestamptz NOT NULL DEFAULT clock_timestamp(),
    revoquee boolean NOT NULL DEFAULT false
);
CREATE INDEX sessions_utilisateur ON securite.sessions(utilisateur_id);
CREATE TABLE securite.tentatives (
    cle text PRIMARY KEY,
    echecs integer NOT NULL DEFAULT 0,
    fenetre timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE securite.evenements (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    auteur_id bigint REFERENCES securite.utilisateurs(id),
    date_evenement timestamptz NOT NULL DEFAULT clock_timestamp(),
    action text NOT NULL,
    cible_id bigint REFERENCES securite.utilisateurs(id),
    changements jsonb NOT NULL DEFAULT '{}'::jsonb
);
CREATE TABLE securite.migrations (
    version integer PRIMARY KEY,
    appliquee_le timestamptz NOT NULL DEFAULT clock_timestamp()
);
INSERT INTO securite.migrations(version) VALUES (2);
REVOKE ALL ON SCHEMA securite FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA securite FROM PUBLIC;
