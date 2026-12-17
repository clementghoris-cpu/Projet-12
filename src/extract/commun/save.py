"""Sauvegarde des sorties d'une run : articles JSON horodates + rapport de run."""

import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def save_run(output_dir: Path, articles: list[dict], rapport: dict, run_ts: str, prefix: str = "") -> dict:
    """Ecrit articles_<prefix><run_ts>.json et rapport_run_<prefix><run_ts>.json.

    prefix (ex. 'snopes_') permet de distinguer les runs de plusieurs sources
    partageant le meme repertoire de sortie.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    articles_path = output_dir / f"articles_{prefix}{run_ts}.json"
    rapport_path = output_dir / f"rapport_run_{prefix}{run_ts}.json"
    articles_path.write_text(json.dumps(articles, ensure_ascii=False, indent=2), encoding="utf-8")
    rapport_path.write_text(json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("sauvegarde: %s + %s", articles_path.name, rapport_path.name)
    return {"articles": str(articles_path), "rapport": str(rapport_path)}
