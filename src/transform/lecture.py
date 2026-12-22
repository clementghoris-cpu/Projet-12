"""Lecture des articles bruts produits par src/extract/.

Parcourt raw_dir/<source>/articles_*.json, charge chaque fichier JSON,
et enrichit chaque article d'un champ 'type_source' (categorie metier) et
'source_fichier' (nom du fichier d'origine, pour tracabilite).

Les fichiers deja traites par le pipeline portent le suffixe '.processed'
et sont ignores par defaut ; include_processed=True (mode replay) les relit
en ignorant le suffixe pour 'source_fichier'.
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


def load_articles(raw_dir: Path, include_processed: bool = False) -> tuple[list[dict], list[dict]]:
    """Charge les articles_*.json en attente sous raw_dir et ses sous-dossiers.

    Par defaut, seuls les fichiers non suffixes '.processed' sont lus (les
    autres ont deja ete traites par une run precedente). Avec
    include_processed=True (replay), ils sont relus en ignorant le suffixe
    pour le champ 'source_fichier'.

    Retourne (articles, fichiers_lus) :
    - articles : liste de dicts, chacun avec les champs du schema cible +
      'type_source' et 'source_fichier' ajoutes ;
    - fichiers_lus : metadonnees par fichier (chemin relatif reel sur disque,
      source, nb articles, erreur de lecture eventuelle).
    """
    articles: list[dict] = []
    fichiers_lus: list[dict] = []

    if not raw_dir.exists():
        logger.error("repertoire raw inexistant: %s", raw_dir)
        return articles, fichiers_lus

    pattern = "articles_*.json*" if include_processed else "articles_*.json"
    pattern_files = sorted(raw_dir.rglob(pattern))
    logger.info("%d fichier(s) '%s' trouve(s) sous %s", len(pattern_files), pattern, raw_dir)

    for path in pattern_files:
        type_source = type_source_from_path(raw_dir, path)
        # en replay, 'articles_X.json.processed' est trace comme 'articles_X.json'
        source_fichier = path.name
        if source_fichier.endswith(".processed"):
            source_fichier = source_fichier[: -len(".processed")]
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
            art["source_fichier"] = source_fichier
            # dossier relatif contenant le JSON (ex. 'presse/rss') : les chemins
            # images sont relatifs a ce dossier, pas a raw_dir
            art["source_dir"] = str(path.parent.relative_to(raw_dir))
            articles.append(art)

        entry["articles"] = len(data)
        fichiers_lus.append(entry)
        logger.info("lu %s: %d article(s) [type_source=%s]", path.name, len(data), type_source)

    logger.info("total: %d article(s) charge(s) depuis %d fichier(s)", len(articles), len(fichiers_lus))
    return articles, fichiers_lus


def mark_processed(raw_dir: Path, relative_path: str) -> str:
    """Renomme un fichier raw traite en suffixant '.processed'.

    Le suffixe exclut le fichier du glob 'articles_*.json' des prochaines runs.
    Retourne le nouveau chemin relatif a raw_dir.
    """
    path = raw_dir / relative_path
    processed = path.with_name(path.name + ".processed")
    path.rename(processed)
    nouveau = str(processed.relative_to(raw_dir))
    logger.info("raw marque comme traite : %s -> %s", relative_path, nouveau)
    return nouveau
