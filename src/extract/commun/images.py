"""Strategie image commune : accessibilite (HEAD), robots.txt, telechargement.

Regles (rapport d'exploration, section 4) :
- url_image toujours conservee dans le JSON ;
- test d'accessibilite -> statut_image (accessible_telechargee /
  accessible_non_telechargee / morte) ;
- telechargement uniquement si le robots.txt du domaine l'autorise ;
- images stockees sous images/<source>/<date_collecte>/<id>.<ext>,
  format d'origine conserve (pas de conversion ni compression) ;
- chemin_image = chemin relatif au repertoire de sortie, null sinon.
"""

import logging
import re
from pathlib import Path
from urllib.parse import urlparse

import requests

from .config import BaseConfig
from .http import HttpClient
from .robots import RobotsRules, parse_robots
from .schema import extract_domain
from .stats import StatsRunImages

logger = logging.getLogger(__name__)

# Valeurs possibles du champ statut_image (schema cible du rapport)
STATUT_ACCESSIBLE_TELECHARGEE = "accessible_telechargee"
STATUT_ACCESSIBLE_NON_TELECHARGEE = "accessible_non_telechargee"
STATUT_MORTE = "morte"

_CONTENT_TYPE_EXT = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/gif": ".gif",
    "image/webp": ".webp",
    "image/svg+xml": ".svg",
    "image/bmp": ".bmp",
    "image/tiff": ".tiff",
}

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


class RobotsCache:
    """Cache domaine -> regles robots.txt parsees ; l'autorisation est evaluee PAR URL
    (les regles robots.txt dependent du chemin, on ne cache pas le verdict)."""

    def __init__(self, client: HttpClient):
        self.client = client
        self._cache: dict[str, RobotsRules | None] = {}

    def allows(self, domain: str, url: str) -> bool:
        if domain not in self._cache:
            content = self.client.fetch_robots_txt(domain)
            if content is None:
                # robots.txt illisible (erreur reseau, statut anormal) : conservateur
                self._cache[domain] = None
            else:
                # parser RFC 9309 maison (urllib.robotparser perd le groupe '*' sur
                # certains robots.txt, ex. bbc.co.uk avec une ligne vide apres User-agent)
                self._cache[domain] = parse_robots(content)
        rules = self._cache[domain]
        allowed = rules.can_fetch(self.client.user_agent, url) if rules is not None else False
        logger.debug(
            "robots.txt %s: autorise=%s pour %s (ua=%s)",
            domain, allowed, url, self.client.user_agent,
        )
        return allowed


def guess_extension(url: str, content_type: str | None) -> str:
    """Extension depuis l'URL, sinon depuis le Content-Type, sinon vide."""
    ext = Path(urlparse(url).path).suffix.lower()
    if ext and len(ext) <= 6 and ext[1:].isalnum():
        return ext
    if content_type:
        mime = content_type.split(";")[0].strip().lower()
        if mime in _CONTENT_TYPE_EXT:
            return _CONTENT_TYPE_EXT[mime]
    return ""


def safe_filename(article_id: str) -> str:
    return _SAFE_FILENAME_RE.sub("_", article_id)


def _set_non_telechargee(article: dict, stats: StatsRunImages) -> None:
    article["statut_image"] = STATUT_ACCESSIBLE_NON_TELECHARGEE
    stats.images_non_telechargees += 1


def process_image(client: HttpClient, robots: RobotsCache, article: dict, config: BaseConfig, date_dir: str, stats: StatsRunImages) -> None:
    """Remplit statut_image et chemin_image de l'article (mutation in place)."""
    url_image = article.get("url_image")
    if not url_image:
        return  # pas d'image referencee : les trois champs image restent None

    stats.images_avec_url += 1

    if not client.is_accessible(url_image):
        article["statut_image"] = STATUT_MORTE
        stats.images_mortes += 1
        logger.warning("image morte id=%s url=%s", article["id"], url_image)
        return
    stats.images_accessibles += 1

    if not config.download_images:
        _set_non_telechargee(article, stats)
        logger.debug("telechargement desactive, id=%s non telechargee", article["id"])
        return

    if config.max_images > 0 and stats.images_telechargees >= config.max_images:
        _set_non_telechargee(article, stats)
        logger.debug("quota images atteint (%d), id=%s non telechargee", config.max_images, article["id"])
        return

    domain = extract_domain(url_image) or ""
    if not robots.allows(domain, url_image):
        _set_non_telechargee(article, stats)
        stats.images_robots_bloquees += 1
        logger.warning("robots.txt bloque id=%s domaine=%s url=%s", article["id"], domain, url_image)
        return

    try:
        content, content_type = client.download(url_image)
    except requests.RequestException as exc:
        logger.warning("telechargement echoue id=%s url=%s (%s)", article["id"], url_image, exc)
        stats.erreurs.append({
            "etape": "download",
            "article_id": article["id"],
            "url": url_image,
            "erreur": f"{type(exc).__name__}: {exc}",
        })
        _set_non_telechargee(article, stats)
        return

    # Un 200 ne garantit pas une image : le serveur peut renvoyer du HTML.
    mime = (content_type or "").split(";")[0].strip().lower()
    if not mime.startswith("image/"):
        _set_non_telechargee(article, stats)
        stats.images_contenu_non_image += 1
        logger.warning("contenu non image id=%s url=%s content-type=%s", article["id"], url_image, content_type)
        return

    ext = guess_extension(url_image, content_type)
    rel_path = f"images/{article['source']}/{date_dir}/{safe_filename(article['id'])}{ext}"
    target = config.output_dir / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)

    article["statut_image"] = STATUT_ACCESSIBLE_TELECHARGEE
    article["chemin_image"] = rel_path
    stats.images_telechargees += 1
    logger.info("image telechargee id=%s -> %s (%d octets)", article["id"], rel_path, len(content))
