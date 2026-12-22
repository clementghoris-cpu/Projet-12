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
aucun dataset n'est emis. Pour le schedule ET de transform_articles, une source
inactive via la Variable est exclue de la condition. Le toggle pause de l'UI
n'est PAS pris en compte : Airflow 3 interdit l'acces a la base de metadonnees
depuis le code des DAGs (RuntimeError "Direct database access via the ORM is
not allowed in Airflow 3.0"), donc l'etat de pause n'est pas lisible au
parse-time. Pour desactiver une source, utiliser la Variable plutot que le
toggle pause.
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

# Mapping cle de source (celle de la Variable 'active_sources') -> dataset raw
# produit par le DAG d'extraction correspondant.
DATASETS_RAW_BY_SOURCE = {
    "rss": DATASET_RAW_RSS,
    "newsdata": DATASET_RAW_NEWSDATA,
    "factcheckers": DATASET_RAW_FACTCHECKERS,
    "fakenewsnet": DATASET_RAW_FAKENEWSNET,
}

# Tous les datasets raw, toutes sources confondues.
# Une liste simple dans `schedule` = condition ET : tous les datasets doivent
# etre mis a jour depuis le dernier run du DAG consumer.
DATASETS_RAW_ALL = list(DATASETS_RAW_BY_SOURCE.values())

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


def get_active_raw_datasets() -> list[Dataset] | None:
    """Datasets des sources actives pour le schedule ET de transform_articles.

    Lu au parse-time du DAG : le dag-processor re-parse les fichiers toutes
    les ~30 s (min_file_process_interval), donc un changement de la Variable
    'active_sources' est pris en compte au prochain parse. Une source inactive
    est exclue de la condition ET (equivalent a "dataset a jour OU source
    inactive" pour chaque source).

    Retourne None si toutes les sources sont inactives : schedule=None passe
    le DAG en declenchement manuel uniquement (schedule=[] est invalide).
    """
    active = get_active_sources()
    datasets = [ds for key, ds in DATASETS_RAW_BY_SOURCE.items() if active.get(key, False)]
    return datasets or None
