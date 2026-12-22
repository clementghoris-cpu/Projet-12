"""DAG de loading des articles transformes dans PostgreSQL.

Schedule : dataset-driven. Se trigger quand le dataset clean/articles
est mis a jour par le DAG de transformation.

Lit les fichiers Parquet en attente (non suffixes '.processed'), les insere
dans la table articles dans l'ordre chronologique puis les renomme en
'.processed' (gestion des doublons via on_conflict_do_nothing sur la cle
primaire id). Un fichier en erreur reste en attente pour le run suivant.
"""

import logging
import sys
from datetime import UTC, datetime
from pathlib import Path

from airflow import DAG
from airflow.providers.standard.operators.python import PythonOperator
from common.sources import DATASET_CLEAN_ARTICLES

_AIRFLOW_HOME = Path(__file__).resolve().parents[1]
if str(_AIRFLOW_HOME) not in sys.path:
    sys.path.insert(0, str(_AIRFLOW_HOME))

logger = logging.getLogger(__name__)


def _run_load(**context) -> dict:
    """Execute le pipeline de loading Parquet -> PostgreSQL."""
    from src.load.config import LoadConfig
    from src.load.pipeline import run_pipeline

    config = LoadConfig()  # lit POSTGRES_* depuis l'environnement (docker-compose)
    stats = run_pipeline(config)  # retourne directement le dict stats

    logger.info(
        "Load termine : %d lignes inserees, %d doublons ignores.",
        stats.get("total_inseres", 0),
        stats.get("total_doublons", 0),
    )

    return {
        "run_ts": stats.get("run_id"),
        "total_inseres": stats.get("total_inseres", 0),
        "total_doublons": stats.get("total_doublons", 0),
    }


with DAG(
    dag_id="load_articles",
    description="Loading clean/articles (Parquet) -> PostgreSQL",
    schedule=[DATASET_CLEAN_ARTICLES],  # Trigger quand transform produit
    start_date=datetime(2026, 12, 1, tzinfo=UTC),
    catchup=False,
    tags=["load"],
    default_args={
        "retries": 3,
        "retry_delay": 60,
    },
) as dag:

    load_task = PythonOperator(
        task_id="load_articles",
        python_callable=_run_load,
    )
