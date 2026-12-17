"""Generation des colonnes derivees (features standard).

Ajoute a chaque article les champs exploitables pour la classification et le NLP :
- nb_mots, nb_caracteres : taille du texte nettoye ;
- has_image : l'article reference une image (url_image non null) ;
- image_telechargee : l'image a ete telechargee et est presente sur disque ;
- type_source : categorie metier (fakenewsnet / factchecker / presse) ;
- label_binaire : 1 si label_verdict == 'fake', 0 si 'real', None sinon
  (les verdicts textuels des fact-checkers ne sont PAS re-normalises ici,
  la normalisation reste dans src/extract/factcheckers/) ;
- annee_publication, mois_publication : extraits de date_publication.
"""

import logging
from datetime import datetime

logger = logging.getLogger(__name__)


def label_binaire(label_verdict: str | None) -> int | None:
    """Mappe label_verdict littéral 'fake'/'real' -> 1/0. None sinon."""
    if label_verdict is None:
        return None
    v = label_verdict.strip().lower()
    if v == "fake":
        return 1
    if v == "real":
        return 0
    return None


def parse_date_publication(raw: str | None) -> datetime | None:
    """Parse une date ISO 8601 UTC ('2026-12-16T06:00:14Z'). None si illisible."""
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None


def genere_features(article: dict) -> dict:
    """Retourne les colonnes derivees pour un article (dict de nouveaux champs)."""
    texte = article.get("texte") or ""
    dt = parse_date_publication(article.get("date_publication"))
    statut = article.get("statut_image")
    return {
        "nb_mots": len(texte.split()),
        "nb_caracteres": len(texte),
        "has_image": article.get("url_image") is not None,
        "image_telechargee": statut == "accessible_telechargee",
        "type_source": article.get("type_source", "unknown"),
        "label_binaire": label_binaire(article.get("label_verdict")),
        "annee_publication": dt.year if dt else None,
        "mois_publication": dt.month if dt else None,
    }
