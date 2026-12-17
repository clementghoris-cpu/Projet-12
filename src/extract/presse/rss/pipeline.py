"""Pipeline Presse RSS : flux (feedparser) -> articles (texte + image) -> sauvegarde."""

import logging

from ...commun.http import HttpClient
from ...commun.images import RobotsCache
from ...commun.pipeline import finalize_run, make_rapport, process_article, start_run
from .article import entry_to_article
from .config import Config, StatsRun
from .connexion import fetch_feed

logger = logging.getLogger(__name__)


def run_pipeline(config: Config) -> dict:
    """Execute une run complete et retourne un resume (run_ts, stats, sorties)."""
    prefix = f"{config.feed}_"
    run = start_run(config, log_prefix=prefix)
    logger.info(
        "run %s demarree - feed=%s url=%s langue=%s max_articles=%d",
        run.run_ts, config.feed, config.url, config.langue, config.max_articles,
    )

    http = HttpClient(config.user_agent, config.timeout, config.delay)
    robots = RobotsCache(http)
    stats = StatsRun()
    articles: list[dict] = []
    ids_vus: set[str] = set()

    try:
        feed = fetch_feed(http, config.url)
    except Exception as exc:
        logger.error("flux RSS indisponible: %s", exc)
        stats.flux_erreur = True
        stats.erreurs.append({
            "etape": "flux",
            "url": config.url,
            "erreur": f"{type(exc).__name__}: {exc}",
        })
        feed = None

    if feed is not None:
        for entry in feed.entries:
            if len(articles) >= config.max_articles:
                logger.info("quota max_articles=%d atteint, arret de la collecte", config.max_articles)
                break

            stats.entrees_lues += 1

            try:
                article = entry_to_article(entry, config.feed, config.langue, run.date_collecte)
            except Exception as exc:
                logger.exception("erreur mapping entree link=%s", entry.get("link"))
                stats.erreurs.append({
                    "etape": "mapping",
                    "url": entry.get("link"),
                    "erreur": f"{type(exc).__name__}: {exc}",
                })
                continue

            if not article["url_originale"]:
                stats.entrees_sans_url += 1
                logger.debug("entree sans link, ignore (url_originale obligatoire) id=%s", article["id"])
                continue

            if article["id"] in ids_vus:
                stats.entrees_doublons += 1
                logger.debug("entree doublonnee, ignore id=%s", article["id"])
                continue
            ids_vus.add(article["id"])

            try:
                process_article(http, robots, article, config, run, stats)
            except Exception as exc:
                logger.exception("erreur traitement entree id=%s", article["id"])
                stats.erreurs.append({
                    "etape": "traitement_article",
                    "article_id": article["id"],
                    "erreur": f"{type(exc).__name__}: {exc}",
                })

            stats.articles_lus += 1
            articles.append(article)
            logger.debug(
                "article traite id=%s source=%s statut_image=%s",
                article["id"], article["source"], article["statut_image"],
            )

    rapport = make_rapport(
        run,
        f"presse:rss:{config.feed}",
        config,
        stats,
        extra={
            "flux": {
                "url": config.url,
                "langue": config.langue,
                "max_articles": config.max_articles,
            },
        },
    )
    return finalize_run(config, run, articles, rapport, stats, prefix=prefix)
