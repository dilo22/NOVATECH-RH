"""Description Core du schéma existant. Ce module ne crée aucune table."""
from sqlalchemy import (MetaData, Table, Column, BigInteger, Integer, Text, Boolean,
    DateTime, JSON, ForeignKey, Identity, CheckConstraint, UniqueConstraint, text)
from sqlalchemy.dialects.postgresql import JSONB

metadata = MetaData(schema='securite')
identite = BigInteger().with_variant(Integer,'sqlite')
profils = Table('profils',metadata,Column('code',Text,primary_key=True))
permissions = Table('permissions',metadata,Column('code',Text,primary_key=True))
profil_permissions = Table('profil_permissions',metadata,
    Column('profil',Text,ForeignKey('securite.profils.code'),primary_key=True),
    Column('permission',Text,ForeignKey('securite.permissions.code'),primary_key=True))
utilisateurs = Table('utilisateurs',metadata,
    Column('id',identite,Identity(),primary_key=True),
    Column('identifiant',Text,nullable=False,unique=True),
    Column('mot_de_passe',Text,nullable=False),
    Column('profil',Text,ForeignKey('securite.profils.code'),nullable=False),
    Column('actif',Boolean,nullable=False,server_default=text('true')),
    Column('changement_requis',Boolean,nullable=False,server_default=text('true')),
    Column('cree_le',DateTime(timezone=True),nullable=False,server_default=text('clock_timestamp()')))
sessions = Table('sessions',metadata,
    Column('empreinte',Text,primary_key=True),
    Column('utilisateur_id',identite,ForeignKey('securite.utilisateurs.id'),nullable=False),
    Column('cree_le',DateTime(timezone=True),nullable=False,server_default=text('clock_timestamp()')),
    Column('expire_le',DateTime(timezone=True),nullable=False),
    Column('dernier_acces',DateTime(timezone=True),nullable=False,server_default=text('clock_timestamp()')),
    Column('revoquee',Boolean,nullable=False,server_default=text('false')))
tentatives = Table('tentatives',metadata,
    Column('cle',Text,primary_key=True),
    Column('echecs',Integer,nullable=False,server_default=text('0')),
    Column('fenetre',DateTime(timezone=True),nullable=False,server_default=text('clock_timestamp()')))
evenements = Table('evenements',metadata,
    Column('id',identite,Identity(),primary_key=True),
    Column('auteur_id',identite,ForeignKey('securite.utilisateurs.id')),
    Column('date_evenement',DateTime(timezone=True),nullable=False,server_default=text('clock_timestamp()')),
    Column('action',Text,nullable=False),
    Column('cible_id',identite,ForeignKey('securite.utilisateurs.id')),
    Column('changements',JSON().with_variant(JSONB,'postgresql'),nullable=False,server_default=text("'{}'")))
migrations = Table('migrations',metadata,
    Column('version',Integer,primary_key=True),
    Column('appliquee_le',DateTime(timezone=True),nullable=False,server_default=text('clock_timestamp()')))
