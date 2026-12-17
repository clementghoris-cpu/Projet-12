"""Construction de l'article (schema cible) a partir d'une ligne CSV FakeNewsNet."""

import re
from datetime import UTC, datetime

from ..commun.schema import clean_text, extract_domain, make_article

# Format d'export Mongo trouve dans publish_date : {'$date': 1474243200000}
_MONGO_DATE_RE = re.compile(r"\$date['\"]?\s*:\s*(\d+)")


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


def make_id(dataset: str, row_id: str) -> str:
    """Identifiant deterministe : stable d'une run a l'autre (anti-doublon)."""
    return f"fakenewsnet_{dataset}_{(row_id or '').strip()}"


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
    """Mappe un article brut vers le schema cible (commun.schema.make_article).

    Les champs image (statut_image, chemin_image) restent None : ils sont
    remplis ensuite par commun.pipeline.process_article.
    """
    domain = (
        extract_domain(brut["source"])
        or extract_domain(brut["url"])
        or extract_domain(brut["canonical_link"])
        or "unknown"
    )
    url_originale = (brut["url"] or brut["canonical_link"] or "").strip() or None
    return make_article(
        id=brut["id"],
        texte=clean_text(brut["title"], brut["text"]),
        url_image=(brut["top_img"] or "").strip() or None,
        date_publication=parse_publish_date(brut["publish_date_raw"]),
        source=domain,
        langue="en",
        url_originale=url_originale,
        label_verdict=brut["label"],
        date_collecte=date_collecte,
    )
