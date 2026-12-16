"""Construction de l'article (schema cible) a partir d'une ligne CSV FakeNewsNet."""

import html
import re
from datetime import UTC, datetime
from urllib.parse import urlparse

# Format d'export Mongo trouve dans publish_date : {'$date': 1474243200000}
_MONGO_DATE_RE = re.compile(r"\$date['\"]?\s*:\s*(\d+)")
_TAG_RE = re.compile(r"<[^>]+>")
_MULTI_BLANK_LINES_RE = re.compile(r"\n{3,}")


def parse_publish_date(raw: str) -> datetime | None:
    """Convertit {'$date': <ms>} en datetime UTC. None si absent ou illisible."""
    raw = (raw or "").strip()
    if not raw:
        return None
    match = _MONGO_DATE_RE.search(raw)
    if match:
        return datetime.fromtimestamp(int(match.group(1)) / 1000, tz=UTC)
    try:
        return datetime.fromisoformat(raw).astimezone(UTC)
    except ValueError:
        return None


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


def make_id(dataset: str, row_id: str) -> str:
    """Identifiant deterministe : stable d'une run a l'autre (anti-doublon)."""
    return f"fakenewsnet_{dataset}_{(row_id or '').strip()}"


def to_iso_utc(dt: datetime | None) -> str | None:
    """datetime -> chaine ISO 8601 UTC (...Z). None reste None."""
    if dt is None:
        return None
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


def clean_text(title: str, text: str) -> str:
    """Concatene titre + corps puis nettoie : entites HTML, balises, espaces."""
    parts = [part for part in (title.strip(), text.strip()) if part]
    raw = "\n\n".join(parts)
    raw = html.unescape(raw)
    raw = _TAG_RE.sub(" ", raw)
    raw = raw.replace("\r\n", "\n").replace("\r", "\n")
    raw = _MULTI_BLANK_LINES_RE.sub("\n\n", raw)
    return raw.strip()


def row_to_brut(row: dict, dataset: str, label: str) -> dict:
    """Transforme une ligne CSV (dict pandas) en article brut normalise."""
    return {
        "id": make_id(dataset, row.get("id", "")),
        "dataset": dataset,
        "label": label,
        "title": row.get("title", ""),
        "text": row.get("text", ""),
        "url": row.get("url", ""),
        "canonical_link": row.get("canonical_link", ""),
        "top_img": row.get("top_img", ""),
        "source": row.get("source", ""),
        "publish_date_raw": row.get("publish_date", ""),
    }


def build_article(brut: dict, date_collecte: datetime) -> dict:
    """Mappe un article brut vers le schema cible.

    Les champs image (statut_image, chemin_image) restent None : ils sont
    remplis ensuite par images.process_image.
    """
    domain = (
        extract_domain(brut["source"])
        or extract_domain(brut["url"])
        or extract_domain(brut["canonical_link"])
        or "unknown"
    )
    url_originale = (brut["url"] or brut["canonical_link"] or "").strip() or None
    return {
        "id": brut["id"],
        "texte": clean_text(brut["title"], brut["text"]),
        "url_image": (brut["top_img"] or "").strip() or None,
        "statut_image": None,
        "chemin_image": None,
        "date_publication": to_iso_utc(parse_publish_date(brut["publish_date_raw"])),
        "source": domain,
        "langue": "en",
        "url_originale": url_originale,
        "label_verdict": brut["label"],
        "date_collecte": to_iso_utc(date_collecte),
    }
