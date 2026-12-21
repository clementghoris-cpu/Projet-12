"""DAG de transformation des articles bruts.

Schedule : dataset-driven. Se trigger des qu'AU MOINS UN des datasets
raw/* est mis a jour par un DAG d'extraction. Une source inactive ou qui
n'a rien extrait n'emet pas son dataset et ne bloque donc pas ce DAG.

Dataset produit : clean/articles (consomme par le DAG de load).
"""

import logging
import sys
from datetime import UTC, datetime
from pathlib import Path

from airflow import DAG
from airflow.providers.standard.operators.python import PythonOperator
from common.sources import DATASET_CLEAN_ARTICLES, DATASETS_RAW_ALL

_AIRFLOW_HOME = Path(__file__).resolve().parents[1]
if str(_AIRFLOW_HOME) not in sys.path:
    sys.path.insert(0, str(_AIRFLOW_HOME))

logger = logging.getLogger(__name__)


def _run_transform(**context) -> dict:
    """Execute le pipeline de transformation sur tous les raw/* disponibles."""
    from src.transform.config import TransformConfig
    from src.transform.pipeline import run_pipeline

    # Information sur les datasets qui ont trigger ce run
    triggering = context.get("triggering_dataset_events", [])
    sources = [e.asset.uri for e in triggering] if triggering else []
    logger.info("Transform trigger par les datasets : %s", sources or "N/A")

    config = TransformConfig(format="parquet")
    result = run_pipeline(config)

    stats = result.get("stats", {})
    logger.info(
        "Transform termine : %d lus, %d apres dedup, %d rejeutes.",
        stats.get("articles_lus", 0),
        stats.get("articles_apres_dedoublonnage", 0),
        stats.get("articles_rejetes", 0),
    )

    return {
        "run_ts": result.get("run_ts"),
        "articles_lus": stats.get("articles_lus", 0),
        "articles_retenus": stats.get("articles_apres_dedoublonnage", 0),
    }


with DAG(
    dag_id="transform_articles",
    description="Transformation raw/* -> clean/articles (Parquet)",
    schedule=DATASETS_RAW_ALL,  # Trigger des qu'au moins un dataset raw est maj
    start_date=datetime(2026, 12, 1, tzinfo=UTC),
    catchup=False,
    tags=["transform"],
    default_args={
        "retries": 2,
        "retry_delay": 120,
    },
) as dag:

    transform_task = PythonOperator(
        task_id="transform_articles",
        python_callable=_run_transform,
        outlets=[DATASET_CLEAN_ARTICLES],
    )
