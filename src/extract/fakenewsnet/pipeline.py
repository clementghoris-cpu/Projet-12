"""Pipeline FakeNewsNet : connexion -> article -> images -> sauvegarde."""

import logging

from ..commun.http import HttpClient
from ..commun.images import RobotsCache
from ..commun.pipeline import finalize_run, make_rapport, process_article, start_run
from .article import build_article, row_to_brut
from .config import Config, StatsRun
from .connexion import load_sources

logger = logging.getLogger(__name__)


def run_pipeline(config: Config) -> dict:
    """Execute une run complete et retourne un resume (run_ts, stats, sorties)."""
    run = start_run(config)
    logger.info(
        "run %s demarree - input=%s output=%s max_per_file=%d",
        run.run_ts, config.input_dir, config.output_dir, config.max_per_file,
    )

    client = HttpClient(config.user_agent, config.timeout, config.delay)
    robots = RobotsCache(client)

    articles: list[dict] = []
    fichiers_traites: list[dict] = []
    stats = StatsRun()

    for path, dataset, label, df in load_sources(config.input_dir, config.max_per_file):
        fichiers_traites.append({
            "fichier": path.name,
            "dataset": dataset,
            "label": label,
            "lignes_lues": len(df),
        })

        for row in df.to_dict("records"):
            try:
                brut = row_to_brut(row, dataset, label)          # parsing
                article = build_article(brut, run.date_collecte)  # nettoyage + schema cible
                process_article(client, robots, article, config, run, stats)  # image + controles
            except Exception as exc:
                logger.exception("erreur sur article id=%s", row.get("id", ""))
                stats.erreurs.append({
                    "etape": "traitement_article",
                    "article_id": row.get("id", ""),
                    "erreur": f"{type(exc).__name__}: {exc}",
                })
                continue

            articles.append(article)
            logger.debug("article traite id=%s statut_image=%s", article["id"], article["statut_image"])

        stats.articles_lus += len(df)

    rapport = make_rapport(run, "fakenewsnet", config, stats, extra={"fichiers_traites": fichiers_traites})
    return finalize_run(config, run, articles, rapport, stats)
