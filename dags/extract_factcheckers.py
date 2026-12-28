"""DAG d'extraction Fact-checkers (Google Fact Check Tools API).

Schedule : une fois par jour (quota API journalier).
Dataset produit : raw/factcheckers (emis a chaque run, meme si 0 article ecrit :
la source a ete interrogee, ce n'est pas une erreur).

Deux sources sont extraites a chaque run : snopes (EN) et afp-factuel (FR).
La source peut etre desactivee via la Variable Airflow 'active_sources'.
"""

import logging
import sys
from datetime import UTC, datetime
from pathlib import Path

from airflow import DAG
from airflow.exceptions import AirflowSkipException
from airflow.providers.standard.operators.python import PythonOperator
from common.sources import DATASET_RAW_FACTCHECKERS, is_source_active

_AIRFLOW_HOME = Path(__file__).resolve().parents[1]
if str(_AIRFLOW_HOME) not in sys.path:
    sys.path.insert(0, str(_AIRFLOW_HOME))


logger = logging.getLogger(__name__)

SOURCE_KEY = "factcheckers"

# Sources fact-checkers a extraire a chaque run (cles de SOURCES dans config.py)
FACTCHECK_SOURCES = ["snopes", "afp-factuel"]


def _run_extract_for_source(source: str) -> int:
    """Execute le pipeline pour une source donnee. Retourne le nb d'articles ecrits."""
    from src.extract.factcheckers.config import Config, load_google_api_key
    from src.extract.factcheckers.pipeline import run_pipeline

    config = Config(
        source=source,
        max_articles=10,
        api_key=load_google_api_key(),
    )
    result = run_pipeline(config)
    return result.get("stats", {}).get("articles_ecrits", 0)


def _run_extract(**context) -> dict:
    """Execute les pipelines fact-checkers. Skippe uniquement si la source est inactive."""
    if not is_source_active(SOURCE_KEY):
        logger.info("Source '%s' desactivee via Variable 'active_sources', skip.", SOURCE_KEY)
        raise AirflowSkipException(f"Source '{SOURCE_KEY}' desactivee")

    total_ecrits = 0
    details = {}
    for source in FACTCHECK_SOURCES:
        try:
            n = _run_extract_for_source(source)
            details[source] = n
            total_ecrits += n
            logger.info("  %s : %d articles ecrits", source, n)
        except Exception as exc:  #noqa BLE001
            logger.error("Echec extraction %s : %s", source, exc)
            details[source] = -1  # marque l'echec sans faire echouer tout le DAG

    logger.info("Extract Fact-checkers termine : %d articles ecrits au total.", total_ecrits)

    if total_ecrits == 0:
        logger.info("Aucun article extrait, dataset raw/factcheckers emis quand meme.")

    return {"articles_ecrits": total_ecrits, "details": details}


with DAG(
    dag_id="extract_factcheckers",
    description="Extraction Fact-checkers (Snopes + AFP Factuel) -> raw/factcheckers",
    schedule="0 7 * * *",  # 7h du matin, une fois par jour
    start_date=datetime(2026, 12, 1, tzinfo=UTC),
    catchup=False,
    tags=["extract", "factcheckers"],
    default_args={
        "retries": 3,
        "retry_delay": 300,
    },
) as dag:

    extract_task = PythonOperator(
        task_id="extract_factcheckers",
        python_callable=_run_extract,
        outlets=[DATASET_RAW_FACTCHECKERS],
    )
