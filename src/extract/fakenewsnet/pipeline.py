"""Pipeline FakeNewsNet : connexion -> article -> images -> sauvegarde."""

import json
import logging
import sys
from datetime import UTC, datetime
from pathlib import Path

from .article import build_article, row_to_brut, to_iso_utc
from .config import Config, StatsRun
from .connexion import HttpClient, load_sources
from .images import RobotsCache, process_image

logger = logging.getLogger(__name__)


def setup_logging(verbose: bool = False, log_file: Path | None = None) -> None:
    """Configure le root logger : console (stderr) + fichier log si log_file."""
    level = logging.DEBUG if verbose else logging.INFO
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stderr)]
    if log_file is not None:
        handlers.append(logging.FileHandler(log_file, encoding="utf-8"))
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
        force=True,
    )
    
    logging.getLogger("urllib3").setLevel(logging.WARNING)


def save_run(output_dir: Path, articles: list[dict], rapport: dict, run_ts: str) -> dict:
    """Ecrit articles_<run_ts>.json et rapport_run_<run_ts>.json dans output_dir."""
    output_dir.mkdir(parents=True, exist_ok=True)
    articles_path = output_dir / f"articles_{run_ts}.json"
    rapport_path = output_dir / f"rapport_run_{run_ts}.json"
    articles_path.write_text(json.dumps(articles, ensure_ascii=False, indent=2), encoding="utf-8")
    rapport_path.write_text(json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("sauvegarde: %s + %s", articles_path.name, rapport_path.name)
    return {"articles": str(articles_path), "rapport": str(rapport_path)}


def run_pipeline(config: Config) -> dict:
    """Execute une run complete et retourne un resume (run_ts, stats, sorties)."""
    date_collecte = datetime.now(UTC)
    run_ts = date_collecte.strftime("%Y%m%d_%H%M%S")
    date_dir = date_collecte.strftime("%Y-%m-%d")

    config.output_dir.mkdir(parents=True, exist_ok=True)
    setup_logging(config.verbose, log_file=config.output_dir / f"run_{run_ts}.log")
    logger.info(
        "run %s demarree - input=%s output=%s max_per_file=%d",
        run_ts, config.input_dir, config.output_dir, config.max_per_file,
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
                brut = row_to_brut(row, dataset, label)        # parsing
                article = build_article(brut, date_collecte)  # nettoyage + schema cible
                process_image(client, robots, article, config, date_dir, stats)
            except Exception as exc:
                logger.exception("erreur sur article id=%s", row.get("id", ""))
                stats.erreurs.append({
                    "etape": "traitement_article",
                    "article_id": row.get("id", ""),
                    "erreur": f"{type(exc).__name__}: {exc}",
                })
                continue
            if article["date_publication"] is None:
                stats.dates_publication_manquantes += 1
                logger.debug("date_publication manquante id=%s", article["id"])

            articles.append(article)
            logger.debug("article traite id=%s statut_image=%s", article["id"], article["statut_image"])

        stats.articles_lus += len(df)
        
    stats.articles_ecrits = len(articles)

    rapport = {
        "run_id": run_ts,
        "date_collecte": to_iso_utc(date_collecte),
        "source": "fakenewsnet",
        "config": config.to_dict(),
        "fichiers_traites": fichiers_traites,
        "stats": stats.to_dict(),
    }
    sorties = save_run(config.output_dir, articles, rapport, run_ts)
    logger.info(
        "run %s terminee - %d articles ecrits, %d erreur(s) tracee(s)",
        run_ts, stats.articles_ecrits, len(stats.erreurs),
    )

    return {"run_ts": run_ts, "stats": stats.to_dict(), "sorties": sorties}
