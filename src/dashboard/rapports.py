"""Chargement et normalisation des rapports de run pour le dashboard.

Les rapports 'rapport_run_*.json' sont products par les trois pipelines :
- extract : ressources/data/raw/<source>/ (cle 'source', stats dans 'stats') ;
- transform : ressources/data/transform/ (cle 'pipeline' = 'transform') ;
- load : ressources/data/load/ (cle 'pipeline' = 'load', stats a plat).

Ce module les relit tous et les normalise en un DataFrame pandas
(1 ligne par run) afin que l'app Streamlit n'ait pas a gerer les
differences de format entre les trois etapes.
"""

import json
import logging
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)

# src/dashboard/rapports.py -> racine du projet (Projet-12)
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = PROJECT_ROOT / "ressources" / "data"

# Colonnes numeriques du DataFrame normalise (NaN si non applicable a l'etape)
COLONNES_NUMERIQUES = [
    "duree_secondes",
    "nb_erreurs",
    "articles_lus",
    "articles_produits",
    "images_avec_url",
    "images_telechargees",
    "dates_manquantes",
    "credits_restants",
    "doublons",
    "articles_rejetes",
    "problemes_validation",
]


def find_rapports(data_dir: Path) -> list[Path]:
    """Trouve tous les rapport_run_*.json sous data_dir (raw/, transform/, load/)."""
    if not data_dir.exists():
        logger.warning("repertoire de donnees inexistant: %s", data_dir)
        return []
    return sorted(data_dir.rglob("rapport_run_*.json"))


def _detecter_etape(rapport: dict) -> str:
    """Deduit l'etape du pipeline (extract/transform/load) depuis le contenu du rapport."""
    pipeline = rapport.get("pipeline")
    if pipeline == "transform":
        return "transform"
    if pipeline == "load" or "total_inseres" in rapport:
        return "load"
    return "extract"


def _normaliser(rapport: dict, path: Path, data_dir: Path) -> dict:
    """Convertit un rapport brut en ligne normalisee (cles communes aux 3 etapes)."""
    etape = _detecter_etape(rapport)
    stats = rapport.get("stats") or {}

    if etape == "load":
        # rapport load : compteurs a plat (pas de sous-cle 'stats')
        stats = rapport
        erreurs = rapport.get("erreurs") or []
        date = rapport.get("date_loading")
    else:
        erreurs = stats.get("erreurs") or []
        date = rapport.get("date_collecte")

    try:
        chemin = str(path.relative_to(data_dir))
    except ValueError:
        chemin = str(path)

    return {
        "run_id": rapport.get("run_id", ""),
        "date": date,
        "etape": etape,
        "source": rapport.get("source", "global") if etape == "extract" else "global",
        "duree_secondes": rapport.get("duree_secondes"),
        "nb_erreurs": len(erreurs),
        "articles_lus": stats.get("articles_lus"),
        "articles_produits": (
            stats.get("articles_ecrits") if etape == "extract"
            else rapport.get("lignes") if etape == "transform"
            else rapport.get("total_inseres")
        ),
        "images_avec_url": stats.get("images_avec_url"),
        "images_telechargees": stats.get("images_telechargees"),
        "dates_manquantes": stats.get("dates_publication_manquantes"),
        "credits_restants": stats.get("credits_restants"),
        "doublons": (
            stats.get("doublons_ecartes") if etape == "transform"
            else rapport.get("total_doublons") if etape == "load"
            else None
        ),
        "articles_rejetes": stats.get("articles_rejetes") if etape == "transform" else None,
        "problemes_validation": stats.get("problemes_validation") if etape == "transform" else None,
        "chemin": chemin,
    }


def load_rapports(data_dir: Path = DEFAULT_DATA_DIR) -> pd.DataFrame:
    """Charge tous les rapports sous data_dir et retourne un DataFrame trie par date.

    Les fichiers illisibles sont ignores (loggue). Retourne un DataFrame vide
    si aucun rapport n'est trouve. Aucun cache : chaque appel relit les fichiers,
    ce qui permet de voir les nouveaux rapports des le rafraichissement suivant.
    """
    rows = []
    for path in find_rapports(data_dir):
        try:
            rapport = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            logger.warning("rapport illisible ignore: %s (%s)", path, exc)
            continue
        if not isinstance(rapport, dict):
            logger.warning("rapport au format inattendu ignore: %s", path)
            continue
        rows.append(_normaliser(rapport, path, data_dir))

    if not rows:
        return pd.DataFrame()

    df = pd.DataFrame(rows)
    # format="mixed" : les rapports n'ont pas tous le meme format ISO
    # (avec/sans millisecondes) ; pandas 3 sinon met NaT sur les formats differents
    df["date"] = pd.to_datetime(df["date"], utc=True, errors="coerce", format="mixed")
    for col in COLONNES_NUMERIQUES:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df.sort_values("date").reset_index(drop=True)
