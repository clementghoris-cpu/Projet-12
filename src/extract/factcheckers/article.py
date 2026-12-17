"""Mapping d'un claim ClaimReview (API Fact Check) vers le schema cible (rapport section 4)."""

from datetime import datetime
import logging

from ..commun.schema import clean_text, extract_domain, make_article, make_hash_id, parse_iso_datetime

logger = logging.getLogger(__name__)

_FAKE_MARKERS = ("false", "faux", "hoax", "fake", "pants on fire", "mensonge", "invention", "desinformation", "désinformation")
_REAL_MARKERS = ("true", "vrai", "correct", "exact", "accurate")


def normalize_verdict(textual_rating: str | None) -> str | None:
    """Normalise un verdict textuel ClaimReview -> 'fake' | 'real' | None.

    Retourne None (null) si le verdict est absent ou non reconnu.
    Fonction de mapping previsionnelle (utilisee dans les stats de run via
    verdicts_normalises) ; a refactorer/affiner apres les premiers tests.
    """
    r = (textual_rating or "").strip().lower()
    if not r:
        return None
    if any(marker in r for marker in _FAKE_MARKERS):
        return "fake"
    if any(marker in r for marker in _REAL_MARKERS):
        return "real"
    return None


def pick_review(claim: dict, publisher_site: str) -> dict | None:
    """Parmi les claimReview du claim, retourne celui de l'editeur filtre
    (garde-fou cote client), sinon le premier. None si aucun review."""
    reviews = claim.get("claimReview") or []
    if not reviews:
        return None
    wanted = publisher_site.lower()
    for review in reviews:
        site = ((review.get("publisher") or {}).get("site") or "").lower()
        if site == wanted:
            return review
    return reviews[0]


def claim_to_article(claim: dict, review: dict, default_langue: str, date_collecte: datetime) -> dict:
    """Mappe un claim + sa claimReview vers le schema cible du dataset.

    Champs image (url_image, statut_image, chemin_image) = None : la source
    Fact-checkers ne fournit pas d'image (rapport section 3.2.2).
    """
    publisher = review.get("publisher") or {}
    url = (review.get("url") or "").strip()
    site = (publisher.get("site") or "").strip() or (extract_domain(url) or "unknown")
    langue = (review.get("languageCode") or "").split("-")[0].strip().lower() or default_langue
    date_pub = parse_iso_datetime(review.get("reviewDate")) or parse_iso_datetime(claim.get("claimDate"))
    return make_article(
        id=make_hash_id(f"factcheck:{site}", url),
        texte=clean_text(review.get("title") or "", claim.get("text") or ""),
        url_image=None,
        date_publication=date_pub,
        source=site,
        langue=langue,
        url_originale=url or None,
        label_verdict=(review.get("textualRating") or "").strip() or None,
        date_collecte=date_collecte,
    )
