"""Squelette commun d'une run d'extraction : init, rapport, sauvegarde.

Utilise par tous les extracteurs (src/extract/*) : chaque pipeline appelle
start_run() au debut, construit ses articles, puis termine par
make_rapport() + finalize_run().
"""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime

from .config import BaseConfig
from .http import HttpClient
from .images import RobotsCache, process_image
from .logs import setup_logging
from .save import save_run
from .schema import to_iso_utc
from .stats import StatsRun, StatsRunImages

logger = logging.getLogger(__name__)


@dataclass
class RunInfo:
    """Infos temporelles d'une run : timestamps et repertoire de date des images."""

    date_collecte: datetime
    run_ts: str  # ex. 20261217_093333 (nom de fichiers de sortie)
    date_dir: str  # ex. 2026-12-17 (sous-repertoire des images telechargees)


def start_run(config: BaseConfig, log_prefix: str = "") -> RunInfo:
    """Cree le repertoire de sortie, configure le logging (console + fichier run_*.log)."""
    date_collecte = datetime.now(UTC)
    run = RunInfo(
        date_collecte=date_collecte,
        run_ts=date_collecte.strftime("%Y%m%d_%H%M%S"),
        date_dir=date_collecte.strftime("%Y-%m-%d"),
    )
    config.output_dir.mkdir(parents=True, exist_ok=True)
    setup_logging(config.verbose, log_file=config.output_dir / f"run_{log_prefix}{run.run_ts}.log")
    return run


def process_article(client: HttpClient, robots: RobotsCache, article: dict, config: BaseConfig, run: RunInfo, stats: StatsRunImages) -> None:
    """Complete un article du schema cible : image (robots.txt + telechargement) + controle date_publication."""
    process_image(client, robots, article, config, run.date_dir, stats)
    if article["date_publication"] is None:
        stats.dates_publication_manquantes += 1
        logger.debug("date_publication manquante id=%s", article["id"])


def make_rapport(run: RunInfo, source: str, config: BaseConfig, stats: StatsRun, extra: dict | None = None) -> dict:
    """Rapport de run commun ; extra (ex. requete API) est insere avant les stats."""
    rapport = {
        "run_id": run.run_ts,
        "date_collecte": to_iso_utc(run.date_collecte),
        "source": source,
        "config": config.to_dict(),
    }
    if extra:
        rapport.update(extra)
    rapport["stats"] = stats.to_dict()
    return rapport


def finalize_run(config: BaseConfig, run: RunInfo, articles: list[dict], rapport: dict, stats: StatsRun, prefix: str = "") -> dict:
    """Finalise la run : sauvegarde articles + rapport, loggue, retourne le resume."""
    stats.articles_ecrits = len(articles)
    rapport["stats"] = stats.to_dict()
    rapport["duree_secondes"] = round((datetime.now(UTC) - run.date_collecte).total_seconds(), 3)
    sorties = save_run(config.output_dir, articles, rapport, run.run_ts, prefix=prefix)
    logger.info(
        "run %s terminee - %d articles ecrits, %d erreur(s) tracee(s)",
        run.run_ts, stats.articles_ecrits, len(stats.erreurs),
    )
    return {"run_ts": run.run_ts, "stats": stats.to_dict(), "sorties": sorties}
