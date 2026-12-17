"""Helpers communs de mapping vers le schema cible du dataset (rapport section 4)."""

import hashlib
import html
import re
from datetime import UTC, datetime
from urllib.parse import urlparse

_TAG_RE = re.compile(r"<[^>]+>")
_MULTI_BLANK_LINES_RE = re.compile(r"\n{3,}")


def to_iso_utc(dt: datetime | None) -> str | None:
    """datetime -> chaine ISO 8601 UTC (...Z). None reste None."""
    if dt is None:
        return None
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


def parse_iso_datetime(raw: str | None) -> datetime | None:
    """Parse une date ISO 8601 / RFC 3339 (ex. '2026-12-16T17:00:00Z').

    Retourne un datetime UTC ; None si absent ou illisible. Une date sans
    fuseau horaire est supposee UTC.
    """
    raw = (raw or "").strip()
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def extract_domain(url: str) -> str | None:
    """Domaine nu (sans www.) d'une URL. None si l'URL est vide ou invalide."""
    url = (url or "").strip()
    if not url:
        return None
    if "://" not in url:
        url = "http://" + url
    host = urlparse(url).hostname
    if not host:
        return None
    return host.removeprefix("www.")


def clean_text(title: str, text: str) -> str:
    """Concatene titre + corps puis nettoie : entites HTML, balises, espaces."""
    parts = [part for part in (title.strip(), text.strip()) if part]
    raw = "\n\n".join(parts)
    raw = html.unescape(raw)
    raw = _TAG_RE.sub(" ", raw)
    raw = raw.replace("\r\n", "\n").replace("\r", "\n")
    raw = _MULTI_BLANK_LINES_RE.sub("\n\n", raw)
    return raw.strip()


def make_hash_id(prefix: str, url: str) -> str:
    """Identifiant deterministe quand la source n'a pas d'ID natif (rapport section 4).

    Ex. make_hash_id('factcheck:snopes.com', url) -> 'factcheck:snopes.com:<sha256[:16]>'
    """
    return f"{prefix}:{hashlib.sha256(url.encode()).hexdigest()[:16]}"


def make_article(
    *,
    id: str,
    texte: str,
    url_image: str | None,
    date_publication: datetime | None,
    source: str,
    langue: str,
    url_originale: str | None,
    label_verdict: str | None,
    date_collecte: datetime,
) -> dict:
    """Construit un article du schema cible (rapport section 4).

    statut_image / chemin_image restent None : ils sont remplis ensuite
    par commun.images.process_image (sources texte + image).
    """
    return {
        "id": id,
        "texte": texte,
        "url_image": url_image,
        "statut_image": None,
        "chemin_image": None,
        "date_publication": to_iso_utc(date_publication),
        "source": source,
        "langue": langue,
        "url_originale": url_originale,
        "label_verdict": label_verdict,
        "date_collecte": to_iso_utc(date_collecte),
    }
