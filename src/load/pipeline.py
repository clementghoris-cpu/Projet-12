"""Pipeline de loading : lecture Parquet -> insertion PostgreSQL.

Etapes :
1. Decouverte du fichier articles_*.parquet le plus recent dans input_dir ;
2. Creation de la table si absente (schema.py, SQLAlchemy Core) ;
3. Insertion des lignes avec gestion des doublons (on_conflict_do_nothing
   sur la cle primaire id) ;
4. Rapport de run JSON.
"""

import logging
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import OperationalError

from ..extract.commun.logs import setup_logging
from .config import LoadConfig
from .schema import COLONNES, articles, metadata

logger = logging.getLogger(__name__)


def _find_latest_parquet(input_dir: Path) -> Path | None:
    """Retourne le fichier articles_*.parquet le plus recent (mtime)."""
    if not input_dir.exists():
        logger.error("repertoire inexistant: %s", input_dir)
        return None
    files = list(input_dir.glob("articles_*.parquet"))
    if not files:
        logger.warning("aucun fichier parquet dans %s", input_dir)
        return None
    latest = max(files, key=lambda p: p.stat().st_mtime)
    logger.info("fichier le plus recent: %s", latest.name)
    return latest


def _insert_dataframe(conn, df: pd.DataFrame, source: str) -> dict:
    """Insere le DataFrame dans la table articles. Retourne les stats."""
    df = df.copy()

    # Normalisation des types datetime
    for col in ("date_publication", "date_collecte"):
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], utc=True, errors="coerce")

    # Remplacement des NaN/NaT par None pour PostgreSQL
    df = df.astype(object).where(pd.notnull(df), None)

    # Colonnes presentes dans le DataFrame et dans le schema
    columns = [c for c in COLONNES if c in df.columns]
    records = df[columns].to_dict(orient="records")

    inserted = 0
    skipped = 0
    for record in records:
        stmt = (
            insert(articles)
            .values(**record)
            .on_conflict_do_nothing(index_elements=["id"])
        )
        result = conn.execute(stmt)
        if result.rowcount > 0:
            inserted += 1
        else:
            skipped += 1

    logger.info("fichier %s: %d insere(s), %d doublon(s) ignore(s)", source, inserted, skipped)
    return {"fichier": source, "inseres": inserted, "doublons": skipped}


def run_pipeline(config: LoadConfig) -> dict:
    """Execute une run complete de loading. Retourne le resume."""
    run_ts = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    setup_logging(config.verbose)

    logger.info("run %s demarree - input=%s db=%s@%s:%d/%s",
                run_ts, config.input_dir, config.db_user,
                config.db_host, config.db_port, config.db_name)

    stats = {
        "run_id": run_ts,
        "date_loading": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "pipeline": "load",
        "config": config.to_dict(),
        "fichiers_traites": [],
        "total_inseres": 0,
        "total_doublons": 0,
        "erreurs": [],
    }

    parquet_file = _find_latest_parquet(config.input_dir)
    if parquet_file is None:
        logger.warning("aucun fichier parquet a charger")
        return stats

    engine = create_engine(config.sqlalchemy_url)

    try:
        with engine.begin() as conn:
            # Creation de la table si absente
            metadata.create_all(conn)
            logger.info("table articles prete (schema SQLAlchemy applique)")

            try:
                df = pd.read_parquet(parquet_file)
                logger.info("lecture %s: %d lignes, %d colonnes",
                            parquet_file.name, len(df), len(df.columns))
                result = _insert_dataframe(conn, df, parquet_file.name)
                stats["fichiers_traites"].append(result)
                stats["total_inseres"] += result["inseres"]
                stats["total_doublons"] += result["doublons"]
            except Exception as exc:
                logger.exception("erreur sur fichier %s", parquet_file.name)
                stats["erreurs"].append({
                    "fichier": parquet_file.name,
                    "erreur": f"{type(exc).__name__}: {exc}",
                })
    except OperationalError as exc:
        logger.error("connexion PostgreSQL impossible: %s", exc)
        stats["erreurs"].append({
            "fichier": None,
            "erreur": f"connexion: {exc}",
        })
        return stats
    finally:
        engine.dispose()

    logger.info("run %s terminee - %d insere(s), %d doublon(s), %d erreur(s)",
                run_ts, stats["total_inseres"], stats["total_doublons"],
                len(stats["erreurs"]))
    return stats
