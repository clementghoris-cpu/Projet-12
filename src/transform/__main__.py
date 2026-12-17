"""Point d'entree CLI du pipeline de transformation.

Commande pour executer le script (depuis la racine du projet) :
    uv run python -m src.transform [options]
Exemple :
    uv run python -m src.transform --format both --verbose
Options : --help
"""

import json
import logging

from ..extract.commun.logs import setup_logging
from .config import parse_args
from .pipeline import run_pipeline

logger = logging.getLogger(__name__)


def main() -> None:
    config = parse_args()
    setup_logging(config.verbose)  # console ; le fichier de run est ajoute par le pipeline
    try:
        result = run_pipeline(config)
    except Exception:
        logger.exception("run interrompue")
        raise SystemExit(1) from None
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
