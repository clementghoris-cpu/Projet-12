"""Controles qualite des articles transformes.

Verifie les champs obligatoires du schema cible et la coherence des formats.
Retourne la liste des problemes detectes pour un article.
"""

import logging
import re

logger = logging.getLogger(__name__)

# Champs obligatoires du schema cible (rapport d'exploration, section 4)
CHAMPS_OBLIGATOIRES = ["id", "texte", "date_publication", "source", "langue", "url_originale", "date_collecte"]

_LANGUE_RE = re.compile(r"^[a-z]{2}$")
_ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")


def valide_article(article: dict) -> list[str]:
    """Verifie un article transforme. Retourne la liste des problemes (vide si OK)."""
    problemes: list[str] = []
    for champ in CHAMPS_OBLIGATOIRES:
        val = article.get(champ)
        if val is None or (isinstance(val, str) and not val.strip()):
            problemes.append(f"champ obligatoire manquant ou vide: {champ}")

    if article.get("langue") and not _LANGUE_RE.match(article["langue"]):
        problemes.append(f"langue non conforme ISO 639-1: {article['langue']!r}")

    for champ in ("date_publication", "date_collecte"):
        val = article.get(champ)
        if val is not None and not _ISO_RE.match(val):
            problemes.append(f"{champ} non ISO 8601: {val!r}")

    if article.get("texte") is not None and not article["texte"].strip():
        problemes.append("texte vide apres nettoyage")

    if problemes:
        logger.warning("article %s: %d probleme(s) de validation: %s",
                       article.get("id"), len(problemes), "; ".join(problemes))
    return problemes
