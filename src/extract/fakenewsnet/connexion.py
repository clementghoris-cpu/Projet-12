"""Connexion a la source FakeNewsNet : lecture des CSV locaux.

Le client HTTP (User-Agent, throttle, timeout) est partage : voir src/extract/commun/http.py.
"""

import logging
from pathlib import Path

import pandas as pd

from .config import SOURCE_FILES

logger = logging.getLogger(__name__)


def load_sources(input_dir: Path, max_per_file: int = 0):
    """Yield (path, dataset, label, df) pour chaque fichier source present.

    Les fichiers absents sont ignores avec un avertissement.
    """
    found = False
    for filename, dataset, label in SOURCE_FILES:
        path = input_dir / filename
        if not path.is_file():
            logger.warning("fichier source absent, ignore: %s", path)
            continue
        found = True
        nrows = max_per_file if max_per_file > 0 else None
        try:
            df = pd.read_csv(path, dtype=str, keep_default_na=False, nrows=nrows)
        except Exception:
            logger.exception("lecture CSV echouee: %s", path)
            raise
        logger.info("%s -> %d lignes lues", path.name, len(df))

        yield path, dataset, label, df
    if not found:
        raise FileNotFoundError(f"Aucun fichier source trouve dans {input_dir}")
