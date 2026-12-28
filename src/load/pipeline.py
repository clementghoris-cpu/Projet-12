"""Pipeline de loading : lecture Parquet -> insertion PostgreSQL.

Etapes :
1. Decouverte des fichiers articles_*.parquet en attente dans input_dir
   (ceux deja traites portent le suffixe '.processed' et sont ignores) ;
2. Creation de la table si absente (schema.py, SQLAlchemy Core) ;
3. Insertion de chaque fichier dans l'ordre chronologique (run_ts dans le
   nom), avec gestion des doublons (on_conflict_do_nothing sur la cle
   primaire id), puis renommage en '.processed' apres commit ;
4. Rapport de run JSON sauvegarde dans output_dir (rapport_run_<run_ts>.json,
   avec duree_secondes).

Un fichier en erreur reste en attente : il sera repris au prochain run
(les insertions etant idempotentes, le re-jeu est sans risque).
"""

import json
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


def _find_pending_parquets(input_dir: Path) -> list[Path]:
    """Retourne les articles_*.parquet en attente de chargement, tries par run_ts.

    Les fichiers deja traites sont renommes en 'articles_<run_ts>.parquet.processed',
    qui ne matche plus le pattern. Le tri sur le nom (run_ts horodate
    %Y%m%d_%H%M%S) garantit l'ordre chronologique des runs de transform.
    """
    if not input_dir.exists():
        logger.error("repertoire inexistant: %s", input_dir)
        return []
    files = sorted(input_dir.glob("articles_*.parquet"))
    if files:
        logger.info("%d fichier(s) parquet en attente : %s",
                    len(files), [f.name for f in files])
    else:
        logger.warning("aucun fichier parquet en attente dans %s", input_dir)
    return files


def _mark_processed(path: Path) -> Path:
    """Renomme un parquet traite en suffixant '.processed' (exclu des prochains runs)."""
    processed = path.with_name(path.name + ".processed")
    path.rename(processed)
    logger.info("fichier marque comme traite : %s -> %s", path.name, processed.name)
    return processed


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
            .returning(articles.c.id)
        )
        # rowcount vaut -1 avec psycopg3 : on distingue insertion et doublon
        # via RETURNING (une ligne retournee = inseree, aucune = doublon ignore).
        if conn.execute(stmt).fetchone() is not None:
            inserted += 1
        else:
            skipped += 1

    logger.info("fichier %s: %d insere(s), %d doublon(s) ignore(s)", source, inserted, skipped)
    return {"fichier": source, "inseres": inserted, "doublons": skipped}


def run_pipeline(config: LoadConfig) -> dict:
    """Execute une run complete de loading. Retourne le resume."""
    debut = datetime.now(UTC)
    run_ts = debut.strftime("%Y%m%d_%H%M%S")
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

    def _finalize() -> dict:
        """Ajoute duree_secondes, sauvegarde le rapport de run JSON, retourne le resume."""
        stats["duree_secondes"] = round((datetime.now(UTC) - debut).total_seconds(), 3)
        config.output_dir.mkdir(parents=True, exist_ok=True)
        rapport_path = config.output_dir / f"rapport_run_{run_ts}.json"
        rapport_path.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
        logger.info("rapport: %s", rapport_path.name)
        return stats

    parquet_files = _find_pending_parquets(config.input_dir)
    if not parquet_files:
        return _finalize()

    engine = create_engine(config.sqlalchemy_url)

    try:
        # Creation de la table si absente
        with engine.begin() as conn:
            metadata.create_all(conn)
        logger.info("table articles prete (schema SQLAlchemy applique)")

        for parquet_file in parquet_files:
            try:
                # Transaction par fichier : en cas d'erreur, rollback complet
                # et le fichier reste en attente pour le prochain run.
                with engine.begin() as conn:
                    df = pd.read_parquet(parquet_file)
                    logger.info("lecture %s: %d lignes, %d colonnes",
                                parquet_file.name, len(df), len(df.columns))
                    result = _insert_dataframe(conn, df, parquet_file.name)
                # Commit effectue : on marque le fichier comme traite.
                result["processed_as"] = _mark_processed(parquet_file).name
                stats["fichiers_traites"].append(result)
                stats["total_inseres"] += result["inseres"]
                stats["total_doublons"] += result["doublons"]
            except OperationalError as exc:
                logger.error("connexion PostgreSQL perdue sur %s: %s", parquet_file.name, exc)
                stats["erreurs"].append({
                    "fichier": parquet_file.name,
                    "erreur": f"connexion: {exc}",
                })
                break  # inutile de continuer si la base est injoignable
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
        return _finalize()
    finally:
        engine.dispose()

    logger.info("run %s terminee - %d insere(s), %d doublon(s), %d erreur(s)",
                run_ts, stats["total_inseres"], stats["total_doublons"],
                len(stats["erreurs"]))
    return _finalize()
