-- NOVATECH RH - schema cible V1 PostgreSQL 14+
-- Donnees fictives uniquement. Valider les regles metier avant production.
BEGIN;
CREATE SCHEMA IF NOT EXISTS rh;
CREATE TABLE rh.sites (code_site text PRIMARY KEY, ville text NOT NULL, region text);
CREATE TABLE rh.departements (code_departement text PRIMARY KEY, libelle text NOT NULL UNIQUE);
CREATE TABLE rh.metiers (code_metier text PRIMARY KEY, intitule text NOT NULL, famille text, niveau_criticite text);
CREATE TABLE rh.salaries (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 matricule text NOT NULL UNIQUE, nom text NOT NULL, prenom text NOT NULL,
 date_naissance date, genre text, date_embauche date,
 email text, statut_source text, temps_travail_source text,
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE rh.contrats (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 id_contrat_source text NOT NULL UNIQUE,
 salarie_id bigint NOT NULL REFERENCES rh.salaries(id),
 type_contrat text NOT NULL, date_debut date NOT NULL, date_fin date,
 heures_hebdo numeric(6,2), statut_contrat text,
 salaire_annuel_eur numeric(14,2),
 CONSTRAINT contrats_dates CHECK(date_fin IS NULL OR date_fin >= date_debut),
 CONSTRAINT contrats_heures CHECK(heures_hebdo IS NULL OR heures_hebdo > 0),
 CONSTRAINT contrats_salaire CHECK(salaire_annuel_eur IS NULL OR salaire_annuel_eur >= 0)
);
CREATE TABLE rh.postes (
 code_poste text PRIMARY KEY, intitule text NOT NULL,
 code_departement text REFERENCES rh.departements(code_departement),
 code_site text REFERENCES rh.sites(code_site),
 code_metier text REFERENCES rh.metiers(code_metier)
);
CREATE TABLE rh.affectations (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 id_affectation_source text NOT NULL UNIQUE,
 salarie_id bigint NOT NULL REFERENCES rh.salaries(id),
 code_site text NOT NULL REFERENCES rh.sites(code_site),
 code_departement text NOT NULL REFERENCES rh.departements(code_departement),
 date_debut date NOT NULL, date_fin date, type_affectation text,
 CONSTRAINT affectations_dates CHECK(date_fin IS NULL OR date_fin >= date_debut)
);
CREATE TABLE rh.occupations_postes (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 id_ligne_source text NOT NULL UNIQUE,
 salarie_id bigint NOT NULL REFERENCES rh.salaries(id),
 code_poste text NOT NULL REFERENCES rh.postes(code_poste),
 date_debut date NOT NULL, date_fin date, type_occupation text,
 CONSTRAINT occupations_dates CHECK(date_fin IS NULL OR date_fin >= date_debut)
);
CREATE TABLE rh.competences (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 libelle text NOT NULL UNIQUE
);
CREATE TABLE rh.salarie_competences (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 id_competence_source text NOT NULL UNIQUE,
 salarie_id bigint NOT NULL REFERENCES rh.salaries(id),
 competence_id bigint NOT NULL REFERENCES rh.competences(id),
 niveau smallint, validation text, date_evaluation date,
 CONSTRAINT niveau_competence CHECK(niveau IS NULL OR niveau BETWEEN 1 AND 5)
);
CREATE TABLE rh.catalogue_formations (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 intitule text NOT NULL UNIQUE
);
CREATE TABLE rh.formations_suivies (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 id_formation_source text NOT NULL UNIQUE,
 salarie_id bigint NOT NULL REFERENCES rh.salaries(id),
 formation_id bigint NOT NULL REFERENCES rh.catalogue_formations(id),
 date_formation date, date_expiration date,
 resultat text, cout_eur numeric(14,2), organisme text,
 CONSTRAINT formations_dates CHECK(date_expiration IS NULL OR date_formation IS NULL OR date_expiration >= date_formation),
 CONSTRAINT formations_cout CHECK(cout_eur IS NULL OR cout_eur >= 0)
);
CREATE TABLE rh.types_absence (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 libelle text NOT NULL UNIQUE
);
CREATE TABLE rh.absences (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 id_absence_source text NOT NULL UNIQUE,
 salarie_id bigint NOT NULL REFERENCES rh.salaries(id),
 type_absence_id bigint NOT NULL REFERENCES rh.types_absence(id),
 date_debut date NOT NULL, date_fin date NOT NULL, validation text,
 CONSTRAINT absences_dates CHECK(date_fin >= date_debut)
);
CREATE TABLE rh.evaluations (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 id_evaluation_source text NOT NULL UNIQUE,
 salarie_id bigint NOT NULL REFERENCES rh.salaries(id),
 annee integer NOT NULL,
 performance smallint, potentiel smallint, decision text,
 manager_salarie_id bigint REFERENCES rh.salaries(id),
 CONSTRAINT evaluations_performance CHECK(performance IS NULL OR performance BETWEEN 1 AND 5),
 CONSTRAINT evaluations_potentiel CHECK(potentiel IS NULL OR potentiel BETWEEN 1 AND 5)
);
CREATE TABLE rh.remunerations (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 id_remuneration_source text NOT NULL UNIQUE,
 salarie_id bigint NOT NULL REFERENCES rh.salaries(id),
 annee integer NOT NULL, salaire_brut_annuel numeric(14,2),
 prime_annuelle numeric(14,2), bande_salariale text,
 CONSTRAINT remuneration_salaire CHECK(salaire_brut_annuel IS NULL OR salaire_brut_annuel >= 0),
 CONSTRAINT remuneration_prime CHECK(prime_annuelle IS NULL OR prime_annuelle >= 0)
);
CREATE TABLE rh.postes_ouverts (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 code_poste_source text NOT NULL UNIQUE,
 intitule text NOT NULL,
 code_departement text REFERENCES rh.departements(code_departement),
 code_site text REFERENCES rh.sites(code_site),
 statut text, criticite text, date_cible date, effectif_cible integer,
 CONSTRAINT effectif_positif CHECK(effectif_cible IS NULL OR effectif_cible >= 0)
);
CREATE TABLE rh.lots_import (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 nom_fichier text NOT NULL, feuille text NOT NULL,
 empreinte_sha256 text, debut timestamptz NOT NULL DEFAULT now(),
 fin timestamptz, statut text NOT NULL DEFAULT 'en_cours',
 lignes_lues integer NOT NULL DEFAULT 0,
 lignes_chargees integer NOT NULL DEFAULT 0,
 lignes_rejetees integer NOT NULL DEFAULT 0
);
CREATE TABLE rh.anomalies_import (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 lot_import_id bigint REFERENCES rh.lots_import(id),
 id_incident_source text UNIQUE,
 matricule_source text, type_anomalie text NOT NULL,
 statut text, date_signalement date,
 feuille_source text, numero_ligne integer,
 details jsonb, detectee_le timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_contrats_salarie_dates ON rh.contrats(salarie_id,date_debut,date_fin);
CREATE INDEX ix_affectations_salarie_dates ON rh.affectations(salarie_id,date_debut,date_fin);
CREATE INDEX ix_affectations_site_dept ON rh.affectations(code_site,code_departement);
CREATE INDEX ix_occupations_salarie_dates ON rh.occupations_postes(salarie_id,date_debut,date_fin);
CREATE INDEX ix_competences_salarie ON rh.salarie_competences(salarie_id,competence_id);
CREATE INDEX ix_formations_salarie_expiration ON rh.formations_suivies(salarie_id,date_expiration);
CREATE INDEX ix_absences_salarie_dates ON rh.absences(salarie_id,date_debut,date_fin);
CREATE INDEX ix_evaluations_salarie_annee ON rh.evaluations(salarie_id,annee);
CREATE INDEX ix_remunerations_salarie_annee ON rh.remunerations(salarie_id,annee);
COMMIT;
