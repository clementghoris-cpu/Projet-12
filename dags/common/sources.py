"""Datasets Airflow et gestion des sources actives pour la pipeline ETL.

Ce module centralise :
- Les definitions de Datasets utilises pour le data-aware scheduling
- La lecture de la Variable Airflow 'active_sources' pour activer/desactiver
  des sources sans modifier le code (via Admin > Variables dans l'UI Airflow)

Configuration de la Variable 'active_sources' (JSON) :
    {
        "rss": true,
        "newsdata": true,
        "factcheckers": true,
        "fakenewsnet": true
    }

Une source desactivee (false) est skippee proprement dans son DAG d'extraction :
aucun dataset n'est emis, ce qui ne bloque pas la pipeline en aval.
"""

import json
import logging

from airflow.models import Variable
from airflow.sdk.definitions.asset import Dataset

logger = logging.getLogger(__name__)

# --- Datasets : interfaces entre les etapes de la pipeline ---

DATASET_RAW_RSS = Dataset("raw/rss")
DATASET_RAW_NEWSDATA = Dataset("raw/newsdata")
DATASET_RAW_FACTCHECKERS = Dataset("raw/factcheckers")
DATASET_RAW_FAKENEWSNET = Dataset("raw/fakenewsnet")
DATASET_CLEAN_ARTICLES = Dataset("clean/articles")

# Tous les datasets raw consommes par le DAG de transformation.
# Airflow trigger le consumer des qu'AU MOINS UN dataset est mis a jour.
DATASETS_RAW_ALL = [
    DATASET_RAW_RSS,
    DATASET_RAW_NEWSDATA,
    DATASET_RAW_FACTCHECKERS,
    DATASET_RAW_FAKENEWSNET,
]

# --- Gestion des sources actives ---

VARIABLE_ACTIVE_SOURCES = "active_sources"

# Sources actives par defaut si la Variable n'est pas definie dans l'UI.
DEFAULT_ACTIVE_SOURCES: dict[str, bool] = {
    "rss": True,
    "newsdata": True,
    "factcheckers": False,
    "fakenewsnet": True,
}


def get_active_sources() -> dict[str, bool]:
    """Lit la Variable Airflow 'active_sources' et retourne le mapping source -> actif.

    Si la Variable est absente ou invalide, retourne DEFAULT_ACTIVE_SOURCES.
    """
    try:
        raw = Variable.get(VARIABLE_ACTIVE_SOURCES, default_var="")
        if not raw:
            return dict(DEFAULT_ACTIVE_SOURCES)
        parsed = json.loads(raw)
        # Fusion avec les defauts : une cle absente reste a son defaut
        return {**DEFAULT_ACTIVE_SOURCES, **parsed}
    except Exception as exc: # noqa: BLE001
        logger.warning(
            "Variable '%s' illisible (%s), utilisation des defauts", VARIABLE_ACTIVE_SOURCES, exc
        )
        return dict(DEFAULT_ACTIVE_SOURCES)


def is_source_active(source: str) -> bool:
    """Retourne True si la source est active dans la Variable 'active_sources'."""
    return get_active_sources().get(source, False)
