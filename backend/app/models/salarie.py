
from datetime import date, datetime

from sqlalchemy import BigInteger, Date, DateTime, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Salarie(Base):
    __tablename__ = "salaries"
    __table_args__ = {"schema": "rh"}

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
    )

    matricule: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        unique=True,
    )

    nom: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    prenom: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    date_naissance: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
    )

    genre: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    date_embauche: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
    )

    email: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    statut_source: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    temps_travail_source: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
    )
