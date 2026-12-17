"""Pipeline Fact-checkers : API claims:search -> articles -> sauvegarde."""

import logging

from ..commun.http import HttpClient
from ..commun.pipeline import finalize_run, make_rapport, start_run
from .article import claim_to_article, normalize_verdict, pick_review
from .config import API_BASE_URL, Config, StatsRun
from .connexion import ApiQuotaError, FactCheckClient

logger = logging.getLogger(__name__)


def run_pipeline(config: Config) -> dict:
    """Execute une run complete et retourne un resume (run_ts, stats, sorties)."""
    prefix = f"{config.source}_"
    run = start_run(config, log_prefix=prefix)
    logger.info(
        "run %s demarree - source=%s publisher_site=%s langue=%s query=%r max_articles=%d",
        run.run_ts, config.source, config.publisher_site, config.language_code,
        config.query, config.max_articles,
    )

    http = HttpClient(config.user_agent, config.timeout, config.delay)
    client = FactCheckClient(http, config)
    stats = StatsRun()
    articles: list[dict] = []

    try:
        for claim in client.search_claims():
            if len(articles) >= config.max_articles:
                logger.info("quota max_articles=%d atteint, arret de la collecte", config.max_articles)
                break

            stats.claims_recus += 1

            review = pick_review(claim, config.publisher_site)

            if review is None:
                stats.claims_sans_review += 1
                logger.debug("claim sans claimReview, ignore")
                continue

            site = ((review.get("publisher") or {}).get("site") or "").lower()

            if site != config.publisher_site.lower():
                stats.claims_hors_source += 1
                logger.debug("claim hors source (site=%s), ignore", site)
                continue

            if not (review.get("url") or "").strip():
                stats.claims_sans_url += 1
                logger.debug("review sans url, ignore (url_originale obligatoire)")
                continue

            try:
                article = claim_to_article(claim, review, config.language_code, run.date_collecte)
            except Exception as exc:
                logger.exception("erreur mapping claim url=%s", review.get("url"))
                stats.erreurs.append({
                    "etape": "mapping",
                    "url": review.get("url"),
                    "erreur": f"{type(exc).__name__}: {exc}",
                })
                continue

            if article["date_publication"] is None:
                stats.dates_publication_manquantes += 1
                logger.debug("date_publication manquante id=%s", article["id"])

            verdict = article["label_verdict"] or ""
            stats.verdicts[verdict] = stats.verdicts.get(verdict, 0) + 1
            normalise = normalize_verdict(verdict)
            stats.verdicts_normalises[normalise] = stats.verdicts_normalises.get(normalise, 0) + 1

            stats.articles_lus += 1
            articles.append(article)
            logger.debug("article traite id=%s verdict=%r langue=%s", article["id"], verdict, article["langue"])

    except ApiQuotaError as exc:
        # quota journalier / rate limit atteint : arret propre, resultats partiels sauvegardes
        logger.error("quota journalier (ou rate limit) de l'API atteint, arret de la collecte: %s", exc)
        stats.quota_atteint = True
        stats.erreurs.append({"etape": "api", "type": "quota", "erreur": str(exc)})
    except Exception as exc:
        # ex. HTTP 400/500 : on trace et on sauvegarde les resultats partiels
        logger.error("collecte API interrompue: %s", exc)
        stats.erreurs.append({"etape": "api", "erreur": f"{type(exc).__name__}: {exc}"})

    stats.pages_requetees = client.pages_requetees

    rapport = make_rapport(
        run,
        f"factcheckers:{config.source}",
        config,
        stats,
        extra={
            "requete": {
                "endpoint": API_BASE_URL,
                "publisher_site_filter": config.publisher_site,
                "language_code": config.language_code,
                "query": config.query or None,
                "max_age_days": config.max_age_days or None,
                "page_size": config.page_size,
                "max_articles": config.max_articles,
            },
        },
    )
    logger.info(
        "run %s - %d articles ecrits / %d claims recus, %d page(s)",
        run.run_ts, len(articles), stats.claims_recus, stats.pages_requetees,
    )
    return finalize_run(config, run, articles, rapport, stats, prefix=prefix)
