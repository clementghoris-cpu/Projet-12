"""Lecture des articles bruts produits par src/extract/.

Parcourt raw_dir/<source>/articles_*.json, charge chaque fichier JSON,
et enrichit chaque article d'un champ 'type_source' (categorie metier) et
'source_fichier' (nom du fichier d'origine, pour tracabilite).
"""

import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def type_source_from_path(raw_dir: Path, article_file: Path) -> str:
    """Déduit la categorie metier de l'article depuis son chemin relatif a raw_dir.

    Ex. raw/fakenewsnet/articles_X.json -> 'fakenewsnet'
        raw/presse/newsdata/articles_X.json -> 'presse'
        raw/factcheckers/articles_X.json   -> 'factchecker'
    """
    rel = article_file.relative_to(raw_dir)
    top = rel.parts[0] if rel.parts else "unknown"
    if top == "presse":
        return "presse"
    if top == "factcheckers":
        return "factchecker"
    return top  # fakenewsnet, etc.


def load_articles(raw_dir: Path) -> tuple[list[dict], list[dict]]:
    """Charge tous les articles_*.json situes dans raw_dir et ses sous-dossiers.

    Retourne (articles, fichiers_lus) :
    - articles : liste de dicts, chacun avec les champs du schema cible +
      'type_source' et 'source_fichier' ajoutes ;
    - fichiers_lus : metadonnees par fichier (chemin, source, nb articles, erreurs).
    """
    articles: list[dict] = []
    fichiers_lus: list[dict] = []

    if not raw_dir.exists():
        logger.error("repertoire raw inexistant: %s", raw_dir)
        return articles, fichiers_lus

    pattern_files = sorted(raw_dir.rglob("articles_*.json"))
    logger.info("%d fichier(s) articles_*.json trouve(s) sous %s", len(pattern_files), raw_dir)

    for path in pattern_files:
        type_source = type_source_from_path(raw_dir, path)
        entry = {"fichier": str(path.relative_to(raw_dir)), "type_source": type_source, "articles": 0, "erreur": None}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            entry["erreur"] = f"{type(exc).__name__}: {exc}"
            logger.error("lecture echouee %s: %s", path, exc)
            fichiers_lus.append(entry)
            continue

        if not isinstance(data, list):
            entry["erreur"] = "contenu JSON inattendu (liste attendue)"
            logger.error("lecture echouee %s: contenu inattendu", path)
            fichiers_lus.append(entry)
            continue

        for art in data:
            if not isinstance(art, dict):
                continue
            art["type_source"] = type_source
            art["source_fichier"] = path.name
            # dossier relatif contenant le JSON (ex. 'presse/rss') : les chemins
            # images sont relatifs a ce dossier, pas a raw_dir
            art["source_dir"] = str(path.parent.relative_to(raw_dir))
            articles.append(art)

        entry["articles"] = len(data)
        fichiers_lus.append(entry)
        logger.info("lu %s: %d article(s) [type_source=%s]", path.name, len(data), type_source)

    logger.info("total: %d article(s) charge(s) depuis %d fichier(s)", len(articles), len(fichiers_lus))
    return articles, fichiers_lus
