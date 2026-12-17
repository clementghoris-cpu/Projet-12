"""Export du dataset transforme : Parquet et/ou CSV + rapport de run.

Le DataFrame pandas est l'unite centrale : tous les articles transformes y
sont rassembles, puis exportes dans le format choisi. Le Parquet preserve les
types (datetime, null, booleens) et se charge nativement dans une base SQL ou
NoSQL via Airflow.
"""

import json
import logging
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)

# Ordre des colonnes du dataset final (schema cible + features + tracabilite)
COLONNES = [
    "id", "texte", "url_image", "statut_image", "chemin_image",
    "date_publication", "source", "langue", "url_originale",
    "label_verdict", "date_collecte",
    "nb_mots", "nb_caracteres", "has_image", "image_telechargee",
    "type_source", "label_binaire", "annee_publication", "mois_publication",
    "source_fichier",
]


def articles_to_dataframe(articles: list[dict]) -> pd.DataFrame:
    """Convertit la liste d'articles en DataFrame avec les colonnes ordonnees.

    Les types sont explicites pour preserver null/datetime dans le Parquet :
    - date_publication, date_collecte -> datetime64[ns, UTC]
    - label_binaire, annee_publication, mois_publication -> Int64 (nullable)
    - has_image, image_telechargee -> bool
    """
    df = pd.DataFrame(articles)
    for col in COLONNES:
        if col not in df.columns:
            df[col] = None
    df = df[COLONNES]

    for col in ("date_publication", "date_collecte"):
        df[col] = pd.to_datetime(df[col], utc=True, errors="coerce")
    for col in ("label_binaire", "annee_publication", "mois_publication"):
        df[col] = df[col].astype("Int64")
    for col in ("has_image", "image_telechargee"):
        df[col] = df[col].astype(bool)
    return df


def export_run(output_dir: Path, df: pd.DataFrame, rapport: dict, run_ts: str, fmt: str) -> dict:
    """Ecrit le dataset (parquet et/ou csv) + le rapport de run. Retourne les chemins."""
    output_dir.mkdir(parents=True, exist_ok=True)
    sorties: dict[str, str] = {}

    if fmt in ("parquet", "both"):
        path = output_dir / f"articles_{run_ts}.parquet"
        df.to_parquet(path, index=False)
        sorties["parquet"] = str(path)
        logger.info("export parquet: %s (%d lignes, %d colonnes)", path.name, len(df), len(df.columns))

    if fmt in ("csv", "both"):
        path = output_dir / f"articles_{run_ts}.csv"
        df.to_csv(path, index=False, encoding="utf-8")
        sorties["csv"] = str(path)
        logger.info("export csv: %s (%d lignes)", path.name, len(df))

    rapport_path = output_dir / f"rapport_run_{run_ts}.json"
    rapport_path.write_text(json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8")
    sorties["rapport"] = str(rapport_path)
    logger.info("rapport: %s", rapport_path.name)
    return sorties
