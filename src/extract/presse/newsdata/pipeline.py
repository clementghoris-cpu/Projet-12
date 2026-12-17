"""Pipeline Presse NewsData.io : API /2/news -> articles (texte + image) -> sauvegarde."""

import logging

from ...commun.http import HttpClient
from ...commun.images import RobotsCache
from ...commun.pipeline import finalize_run, make_rapport, process_article, start_run
from ...commun.schema import clean_text
from .article import content_complet, newsdata_to_article
from .config import API_BASE_URL, Config, StatsRun
from .connexion import ApiQuotaError, NewsDataClient
from .scraping import RobotsBlockedError, ScrapingError, fetch_article_text

logger = logging.getLogger(__name__)

# Mention requise par les CGU NewsData.io a cote de toute utilisation/affichage des donnees
POWERED_BY = "Powered by NewsData.io API - https://newsdata.io"


def run_pipeline(config: Config) -> dict:
    """Execute une run complete et retourne un resume (run_ts, stats, sorties)."""
    prefix = "newsdata_"
    run = start_run(config, log_prefix=prefix)
    logger.info(
        "run %s demarree - source_url=%s language=%s query=%r size=%d max_articles=%d",
        run.run_ts, config.source_url, config.language, config.query, config.size, config.max_articles,
    )

    http = HttpClient(config.user_agent, config.timeout, config.delay)
    robots = RobotsCache(http)
    client = NewsDataClient(http, config)
    stats = StatsRun()
    articles: list[dict] = []
    ids_vus: set[str] = set()

    try:
        for result in client.search_news():
            if len(articles) >= config.max_articles:
                logger.info("quota max_articles=%d atteint, arret de la collecte", config.max_articles)
                break

            stats.articles_recus += 1

            try:
                article = newsdata_to_article(result, config.language, run.date_collecte)
            except Exception as exc:
                logger.exception("erreur mapping article id=%s", result.get("id"))
                stats.erreurs.append({
                    "etape": "mapping",
                    "article_id": result.get("id"),
                    "erreur": f"{type(exc).__name__}: {exc}",
                })
                continue

            if not article["url_originale"]:
                stats.articles_sans_url += 1
                logger.debug("article sans url, ignore (url_originale obligatoire) id=%s", article["id"])
                continue

            if article["id"] in ids_vus:
                stats.articles_doublons += 1
                logger.debug("article doublon, ignore id=%s", article["id"])
                continue
            ids_vus.add(article["id"])

            # Texte complet : si le plan API ne fournit pas 'content' (gratuit), on scrape
            # la page de l'article (robots.txt verifie). Si le scraping echoue ou est
            # interdit, l'article n'est PAS sauvegarde : on passe a l'article suivant.
            if config.scrape_articles and not content_complet(result):
                try:
                    texte_complet = fetch_article_text(
                        http, robots, article["url_originale"],
                        min_chars=config.min_scrape_chars,
                        min_paragraph_chars=config.min_paragraph_chars,
                    )
                except RobotsBlockedError as exc:
                    stats.textes_robots_bloques += 1
                    logger.warning("scraping interdit par robots.txt, article NON sauvegarde id=%s: %s", article["id"], exc)
                    continue
                except ScrapingError as exc:
                    stats.textes_scrapes_echoues += 1
                    logger.warning("scraping echoue, article NON sauvegarde id=%s: %s", article["id"], exc)
                    stats.erreurs.append({
                        "etape": "scraping",
                        "article_id": article["id"],
                        "url": article["url_originale"],
                        "erreur": str(exc),
                    })
                    continue
                article["texte"] = clean_text(result.get("title") or "", texte_complet)
                stats.textes_scrapes += 1
                logger.debug("texte complet scrape id=%s (%d caracteres)", article["id"], len(texte_complet))

            try:
                process_article(http, robots, article, config, run, stats)
            except Exception as exc:
                logger.exception("erreur traitement article id=%s", article["id"])
                stats.erreurs.append({
                    "etape": "traitement_article",
                    "article_id": article["id"],
                    "erreur": f"{type(exc).__name__}: {exc}",
                })

            stats.articles_lus += 1
            articles.append(article)
            logger.debug(
                "article traite id=%s source=%s langue=%s statut_image=%s",
                article["id"], article["source"], article["langue"], article["statut_image"],
            )

    except ApiQuotaError as exc:
        # quota journalier / rate limit atteint : arret propre, resultats partiels sauvegardes
        logger.error("quota journalier (ou rate limit) de l'API atteint, arret de la collecte: %s", exc)
        stats.quota_atteint = True
        stats.erreurs.append({"etape": "api", "type": "quota", "erreur": str(exc)})
    except Exception as exc:
        # ex. HTTP 422 filtre invalide : on trace et on sauvegarde les resultats partiels
        logger.error("collecte API interrompue: %s", exc)
        stats.erreurs.append({"etape": "api", "erreur": f"{type(exc).__name__}: {exc}"})

    stats.pages_requetees = client.pages_requetees
    stats.credits_restants = client.credits_restants

    rapport = make_rapport(
        run,
        "presse:newsdata",
        config,
        stats,
        extra={
            "requete": {
                "endpoint": API_BASE_URL,
                "source_url": config.source_url,
                "language": config.language,
                "query": config.query or None,
                "category": config.category or None,
                "country": config.country or None,
                "size": config.size,
                "max_pages": config.max_pages or None,
                "max_articles": config.max_articles,
            },
            "scraping": {
                "active": config.scrape_articles,
                "min_scrape_chars": config.min_scrape_chars,
                "min_paragraph_chars": config.min_paragraph_chars,
                "note": "texte complet recupere sur la page article (robots.txt) quand le champ "
                        "'content' de l'API est indisponible (plan gratuit) ; article ignore sinon",
            },
            "powered_by": POWERED_BY,
        },
    )
    logger.info(
        "run %s - %d articles ecrits / %d recus, %d page(s), credits restants=%s",
        run.run_ts, len(articles), stats.articles_recus, stats.pages_requetees, stats.credits_restants,
    )
    return finalize_run(config, run, articles, rapport, stats, prefix=prefix)
