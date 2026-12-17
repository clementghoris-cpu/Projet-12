"""Mapping d'un article NewsData.io v2 (results[] de /2/news) vers le schema cible (rapport section 4)."""

import logging
from datetime import datetime

from ...commun.schema import clean_text, extract_domain, make_article, parse_iso_datetime

logger = logging.getLogger(__name__)

# Plan gratuit : le contenu complet n'est pas fourni par l'API
_CONTENT_PLACEHOLDER = "ONLY AVAILABLE IN PAID PLANS"

# Champ 'language' v2 (nom anglais) -> code ISO 639-1
_LANGUAGE_TO_ISO = {
    "arabic": "ar", "chinese": "zh", "czech": "cs", "dutch": "nl", "english": "en",
    "french": "fr", "german": "de", "greek": "el", "hebrew": "he", "hindi": "hi",
    "italian": "it", "japanese": "ja", "korean": "ko", "polish": "pl", "portuguese": "pt",
    "russian": "ru", "spanish": "es", "swedish": "sv", "turkish": "tr", "ukrainian": "uk",
}


def normalize_langue(language: str | None, default: str) -> str:
    """Nom de langue v2 ('english') -> code ISO 639-1 ('en')."""
    lang = (language or "").strip().lower()
    if not lang:
        return default
    if len(lang) == 2:
        return lang
    return _LANGUAGE_TO_ISO.get(lang, default)


def content_complet(result: dict) -> str:
    """Champ 'content' de l'API s'il est reel (plan payant) ; '' si placeholder (plan gratuit)."""
    content = (result.get("content") or "").strip()
    if content.upper() == _CONTENT_PLACEHOLDER:
        return ""
    return content


def newsdata_to_article(result: dict, default_langue: str, date_collecte: datetime) -> dict:
    """Mappe un article brut de l'API vers le schema cible.

    - id deterministe prefixe 'newsdata:' (id natif v2, anti-doublon) ;
    - texte = titre + content, ou meta_description si le contenu est reserve
      aux plans payants (placeholder 'ONLY AVAILABLE IN PAID PLANS') ;
    - url_image = media.image_url ; statut_image/chemin_image sont remplis
      ensuite par le pipeline (commun.images.process_image) ;
    - presse sans label -> label_verdict = None.
    """
    url = (result.get("url") or "").strip()
    media = result.get("media") or {}
    source_info = result.get("source") or {}
    body = content_complet(result) or (result.get("meta_description") or "")
    source = (
        extract_domain(source_info.get("url") or "")
        or extract_domain(url)
        or "unknown"
    )
    return make_article(
        id=f"newsdata:{result.get('id') or ''}",
        texte=clean_text(result.get("title") or "", body),
        url_image=(media.get("image_url") or "").strip() or None,
        date_publication=parse_iso_datetime(result.get("published_at")),
        source=source,
        langue=normalize_langue(result.get("language"), default_langue),
        url_originale=url or None,
        label_verdict=None,
        date_collecte=date_collecte,
    )
