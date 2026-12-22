"""DAG d'extraction Presse NewsData.io.

Schedule : une fois par jour
Dataset produit : raw/newsdata (emis a chaque run, meme si 0 article ecrit :
la source a ete interrogee, ce n'est pas une erreur).

La source peut etre desactivee via la Variable Airflow 'active_sources'
(Admin > Variables) sans modifier ce fichier.
"""

import logging
import sys
from datetime import UTC, datetime
from pathlib import Path

from airflow import DAG
from airflow.exceptions import AirflowSkipException
from airflow.providers.standard.operators.python import PythonOperator
from common.sources import DATASET_RAW_NEWSDATA, is_source_active

_AIRFLOW_HOME = Path(__file__).resolve().parents[1]
if str(_AIRFLOW_HOME) not in sys.path:
    sys.path.insert(0, str(_AIRFLOW_HOME))

logger = logging.getLogger(__name__)

SOURCE_KEY = "newsdata"


def _run_extract(**context) -> dict:
    """Execute le pipeline NewsData.io. Skippe uniquement si la source est inactive."""
    if not is_source_active(SOURCE_KEY):
        logger.info("Source '%s' desactivee via Variable 'active_sources', skip.", SOURCE_KEY)
        raise AirflowSkipException(f"Source '{SOURCE_KEY}' desactivee")

    from src.extract.presse.newsdata.config import Config, load_newsdata_api_key
    from src.extract.presse.newsdata.pipeline import run_pipeline

    config = Config(
        source_url="bbc.com",
        language="en",
        max_articles=10,
        api_key=load_newsdata_api_key(),
    )
    result = run_pipeline(config)

    articles_ecrits = result.get("stats", {}).get("articles_ecrits", 0)
    logger.info("Extract NewsData termine : %d articles ecrits.", articles_ecrits)

    if articles_ecrits == 0:
        logger.info("Aucun article extrait, dataset raw/newsdata emis quand meme.")

    return {"run_ts": result["run_ts"], "articles_ecrits": articles_ecrits}


with DAG(
    dag_id="extract_newsdata",
    description="Extraction Presse NewsData.io (BBC) -> raw/newsdata",
    schedule="0 7 * * *",  # 7h du matin, une fois par jour
    start_date=datetime(2026, 12, 1, tzinfo=UTC),
    catchup=False,
    tags=["extract", "presse", "newsdata"],
    default_args={
        "retries": 3,
        "retry_delay": 600,  # 10 min (quota API)
    },
) as dag:

    extract_task = PythonOperator(
        task_id="extract_newsdata",
        python_callable=_run_extract,
        outlets=[DATASET_RAW_NEWSDATA],
    )
