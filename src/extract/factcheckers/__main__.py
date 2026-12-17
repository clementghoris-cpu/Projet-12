"""Point d'entree CLI de l'extracteur Fact-checkers.

Commandes pour executer le script (depuis la racine du projet) :
    uv run python -m src.extract.factcheckers --source snopes --max-articles 30
    uv run python -m src.extract.factcheckers --source afp-factuel --max-articles 30
Exemple avec requete texte :
    uv run python -m src.extract.factcheckers --source snopes --query "election" --max-articles 30 --verbose
Options : --help
"""

import json
import logging

from ..commun.logs import setup_logging
from .config import parse_args
from .pipeline import run_pipeline

logger = logging.getLogger(__name__)


def main() -> None:
    setup_logging()  # console INFO des le depart : permet de logger l'erreur si la cle API manque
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
