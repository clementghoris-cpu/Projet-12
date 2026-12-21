"""Definition du schema de la table articles (SQLAlchemy Core).
"""

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Index,
    Integer,
    MetaData,
    Table,
    Text,
)

metadata = MetaData()

articles = Table(
    "articles",
    metadata,
    Column("id", Text, primary_key=True),
    Column("texte", Text, nullable=False),
    Column("url_image", Text),
    Column("statut_image", Text),
    Column("chemin_image", Text),
    Column("date_publication", DateTime(timezone=True)),
    Column("source", Text),
    Column("langue", Text),
    Column("url_originale", Text),
    Column("label_verdict", Text),
    Column("date_collecte", DateTime(timezone=True)),
    Column("nb_mots", Integer),
    Column("nb_caracteres", Integer),
    Column("has_image", Boolean),
    Column("image_telechargee", Boolean),
    Column("type_source", Text),
    Column("label_binaire", Integer),
    Column("annee_publication", Integer),
    Column("mois_publication", Integer),
    Column("source_fichier", Text),
    Index("idx_articles_type_source", "type_source"),
    Index("idx_articles_label_binaire", "label_binaire"),
    Index("idx_articles_date_publication", "date_publication"),
)

# Ordre des colonnes (aligne sur src/transform/export.py COLONNES)
COLONNES = [c.name for c in articles.columns]
