"""Mapping d'une entree de flux RSS (feedparser) vers le schema cible (rapport section 4)."""

import logging
import re
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

from ...commun.schema import clean_text, extract_domain, make_article, make_hash_id

logger = logging.getLogger(__name__)

_IMG_SRC_RE = re.compile(r"<img[^>]+src=[\"']([^\"']+)[\"']", re.IGNORECASE)


def entry_html(entry: dict) -> str:
    """Contenu HTML de l'entree : content[0].value, sinon summary."""
    content = entry.get("content") or []
    if content and content[0].get("value"):
        return content[0]["value"]
    return entry.get("summary") or ""


def entry_image_url(entry: dict) -> str | None:
    """URL de l'image de l'entree : link/enclosure image, media:content/thumbnail, ou 1er <img> du HTML."""
    for link in entry.get("links") or []:
        if (link.get("type") or "").startswith("image/") and link.get("href"):
            return link["href"]
    for enc in entry.get("enclosures") or []:
        if (enc.get("type") or "").startswith("image/") and enc.get("href"):
            return enc["href"]
    for media in entry.get("media_content") or []:
        if ((media.get("type") or "").startswith("image/") or media.get("medium") == "image") and media.get("url"):
            return media["url"]
    for thumb in entry.get("media_thumbnail") or []:
        if thumb.get("url"):
            return thumb["url"]
    match = _IMG_SRC_RE.search(entry_html(entry))
    if match:
        return match.group(1)
    return None


def entry_published(entry: dict) -> datetime | None:
    """Date de publication : published_parsed (struct_time, suppose UTC), sinon parsing du texte RFC 822."""
    parsed = entry.get("published_parsed")
    if parsed:
        try:
            return datetime(*parsed[:6], tzinfo=UTC)
        except (ValueError, TypeError):
            pass
    raw = (entry.get("published") or "").strip()
    if raw:
        try:
            dt = parsedate_to_datetime(raw)
        except (ValueError, TypeError):
            return None
        return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)
    return None


def entry_to_article(entry: dict, feed_key: str, langue: str, date_collecte: datetime) -> dict:
    """Mappe une entree RSS vers le schema cible.

    - id deterministe : hash de l'url_originale prefixe par le flux, car le flux
      n'a pas d'id natif fiable (rapport section 4 : ex. 'silicon:<sha256[:16]>') ;
    - texte = titre + contenu HTML nettoye ;
    - url_image = enclosure/media/<img> ; statut_image/chemin_image sont remplis
      ensuite par le pipeline (commun.images.process_image) ;
    - presse sans label -> label_verdict = None.
    """
    url = (entry.get("link") or "").strip()
    return make_article(
        id=make_hash_id(feed_key, url),
        texte=clean_text(entry.get("title") or "", entry_html(entry)),
        url_image=entry_image_url(entry),
        date_publication=entry_published(entry),
        source=extract_domain(url) or "unknown",
        langue=langue,
        url_originale=url or None,
        label_verdict=None,
        date_collecte=date_collecte,
    )
