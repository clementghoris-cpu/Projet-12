"""Validation de l'association texte-image.

Verifie la coherence des trois champs image (url_image, statut_image,
chemin_image) et l'existence du fichier telecharge sur disque quand
statut_image == 'accessible_telechargee'.
"""

import logging
from pathlib import Path

logger = logging.getLogger(__name__)

STATUT_TELECHARGEE = "accessible_telechargee"


def valide_image(article: dict, raw_dir: Path) -> list[str]:
    """Verifie la coherence image d'un article. Retourne la liste des problemes.

    Regles :
    - url_image null  -> statut_image et chemin_image doivent etre null ;
    - statut_image == 'accessible_telechargee' -> chemin_image non null ET
      le fichier existe sous raw_dir/<chemin_image> ;
    - chemin_image non null -> statut_image doit etre 'accessible_telechargee'
      et le fichier doit exister ;
    - statut_image renseigne -> url_image doit etre renseigne.
    """
    problemes: list[str] = []
    url_image = article.get("url_image")
    statut = article.get("statut_image")
    chemin = article.get("chemin_image")

    if url_image is None:
        if statut is not None or chemin is not None:
            problemes.append("url_image null mais statut_image/chemin_image renseignes")
    else:
        if statut is None:
            problemes.append("url_image renseignee mais statut_image null")
        elif statut == STATUT_TELECHARGEE:
            if not chemin:
                problemes.append("statut telechargee mais chemin_image null")
            else:
                # chemin_image est relatif au dossier de la source (source_dir,
                # ex. 'presse/rss'), pas a raw_dir
                source_dir = article.get("source_dir", "")
                fichier = raw_dir / source_dir / chemin
                if not fichier.exists():
                    problemes.append(f"fichier image introuvable: {source_dir}/{chemin}")
        if chemin and statut != STATUT_TELECHARGEE:
            problemes.append(f"chemin_image renseigne mais statut_image={statut!r} (attendu '{STATUT_TELECHARGEE}')")

    if problemes:
        logger.warning("article %s: %d probleme(s) image: %s", article.get("id"), len(problemes), "; ".join(problemes))
    return problemes
