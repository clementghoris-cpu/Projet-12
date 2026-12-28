"""Pipeline de transformation : lecture -> traitement -> export -> marquage.

Orchestre les etapes :
1. lecture   : charge les articles_*.json en attente de raw/ (lecture.py) ;
   les fichiers deja traites (suffixe '.processed') sont ignores, sauf en
   mode replay (config.replay) ;
2. traitement: nettoyage texte (nettoyage.py), validation image (images.py),
   generation des features (features.py), controles qualite (validation.py),
   deduplication par id ;
3. export    : DataFrame pandas -> Parquet/CSV + rapport de run (export.py) ;
4. marquage  : chaque fichier raw lu est renomme en '.processed' apres un
   export reussi, pour ne pas etre relu a la run suivante (ignore en replay).

Chaque transformation est journalisee via logging (console + fichier run_*.log).
"""

import json
import logging
from datetime import UTC, datetime
from pathlib import Path

from ..extract.commun.logs import setup_logging
from .config import TransformConfig
from .export import articles_to_dataframe, export_run
from .features import genere_features
from .images import valide_image
from .lecture import load_articles, mark_processed
from .nettoyage import nettoie_texte
from .validation import valide_article

logger = logging.getLogger(__name__)


def run_pipeline(config: TransformConfig) -> dict:
    """Execute une run complete de transformation. Retourne le resume (run_ts, stats, sorties)."""
    date_collecte = datetime.now(UTC)
    run_ts = date_collecte.strftime("%Y%m%d_%H%M%S")
    config.output_dir.mkdir(parents=True, exist_ok=True)
    setup_logging(config.verbose, log_file=config.output_dir / f"run_{run_ts}.log")

    logger.info("run %s demarree - raw=%s output=%s format=%s",
                run_ts, config.raw_dir, config.output_dir, config.format)

    stats = {
        "articles_lus": 0,
        "articles_apres_dedoublonnage": 0,
        "doublons_ecartes": 0,
        "textes_nettoyes": 0,
        "textes_vides_apres_nettoyage": 0,
        "problemes_image": 0,
        "problemes_validation": 0,
        "articles_rejetes": 0,
        "erreurs": [],
    }

    # --- 1. LECTURE ---
    articles, fichiers_lus = load_articles(config.raw_dir, include_processed=config.replay)
    stats["articles_lus"] = len(articles)
    logger.info("etape lecture: %d article(s) charge(s)", len(articles))

    # rien de lisible en attente : pas d'export (evite les parquets vides)
    if not any(e["erreur"] is None for e in fichiers_lus):
        logger.info("aucun fichier raw lisible en attente - run terminee sans export")
        return {"run_ts": run_ts, "stats": stats, "sorties": {}}

    # --- 2. TRAITEMENT ---
    vus: set[str] = set()
    traites: list[dict] = []

    for art in articles:
        try:
            # deduplication par id (premier arrivé gagne)
            art_id = art.get("id")
            if art_id in vus:
                stats["doublons_ecartes"] += 1
                logger.debug("doublon ecarté id=%s", art_id)
                continue
            vus.add(art_id)

            # nettoyage avance du texte
            texte_nettoye = nettoie_texte(art.get("texte"), config.max_texte_chars)
            if not texte_nettoye:
                stats["textes_vides_apres_nettoyage"] += 1
                logger.warning("texte vide apres nettoyage id=%s -> article rejeté", art_id)
                stats["articles_rejetes"] += 1
                continue
            art["texte"] = texte_nettoye
            stats["textes_nettoyes"] += 1

            # validation de l'association texte-image
            problemes_img = valide_image(art, config.raw_dir)
            stats["problemes_image"] += len(problemes_img)

            # generation des colonnes derivees
            art.update(genere_features(art))

            # controles qualite (champs obligatoires, formats)
            problemes_val = valide_article(art)
            stats["problemes_validation"] += len(problemes_val)

            traites.append(art)
            logger.debug("article traite id=%s type_source=%s label_binaire=%s",
                         art_id, art.get("type_source"), art.get("label_binaire"))

        except Exception as exc:
            logger.exception("erreur sur article id=%s", art.get("id", ""))
            stats["erreurs"].append({
                "etape": "traitement_article",
                "article_id": art.get("id", ""),
                "erreur": f"{type(exc).__name__}: {exc}",
            })

    stats["articles_apres_dedoublonnage"] = len(traites)
    logger.info(
        "etape traitement: %d article(s) retenus, %d doublon(s) écarté(s), "
        "%d texte(s) nettoyé(s), %d problème(s) image, %d problème(s) validation",
        len(traites), stats["doublons_ecartes"], stats["textes_nettoyes"],
        stats["problemes_image"], stats["problemes_validation"],
    )

    # --- 3. EXPORT ---
    df = articles_to_dataframe(traites)
    rapport = {
        "run_id": run_ts,
        "date_collecte": date_collecte.isoformat().replace("+00:00", "Z"),
        "pipeline": "transform",
        "duree_secondes": round((datetime.now(UTC) - date_collecte).total_seconds(), 3),
        "config": config.to_dict(),
        "fichiers_lus": fichiers_lus,
        "stats": stats,
        "colonnes": list(df.columns),
        "lignes": len(df),
    }
    sorties = export_run(config.output_dir, df, rapport, run_ts, config.format)

    # --- 4. MARQUAGE DES RAW TRAITES ---
    if not config.replay:
        renommes = False
        for entry in fichiers_lus:
            if entry["erreur"] is not None:
                # fichier illisible : laisse en attente pour investigation
                continue
            try:
                entry["processed_as"] = mark_processed(config.raw_dir, entry["fichier"])
                renommes = True
            except OSError as exc:
                logger.error("renommage echoue pour %s: %s", entry["fichier"], exc)
                stats["erreurs"].append({
                    "etape": "marquage_raw",
                    "fichier": entry["fichier"],
                    "erreur": f"{type(exc).__name__}: {exc}",
                })
        if renommes:
            # le rapport a ete ecrit avant les renommages : on le re-ecrit pour
            # y inclure le champ 'processed_as' de chaque fichier traite
            # (duree_secondes est recalculee pour couvrir aussi le marquage)
            rapport["duree_secondes"] = round((datetime.now(UTC) - date_collecte).total_seconds(), 3)
            Path(sorties["rapport"]).write_text(
                json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8")

    logger.info("run %s terminee - %d article(s) exporté(s), %d erreur(s) tracée(s)",
                run_ts, len(df), len(stats["erreurs"]))
    return {"run_ts": run_ts, "stats": stats, "sorties": sorties}
