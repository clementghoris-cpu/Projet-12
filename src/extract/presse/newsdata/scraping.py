"""Scraping des pages d'articles pour recuperer le texte complet (NewsData.io).

Le plan gratuit de l'API ne fournit pas le champ 'content' des articles
(placeholder 'ONLY AVAILABLE IN PAID PLANS'). Quand le contenu API manque,
le pipeline tente de recuperer le texte complet directement sur la page de
l'article (url_originale), UNIQUEMENT si le robots.txt du domaine l'autorise
pour notre User-Agent (via commun.images.RobotsCache).

Extraction en stdlib (html.parser, aucune nouvelle dependance), robuste au
site (les balises dependent de chaque site) : texte des <p> du conteneur le
plus precis trouve, par ordre de priorite : <article>, [itemprop="articleBody"],
<main>. Si aucun de ces conteneurs n'existe (site quelconque), fallback
generique : tous les <p> de la page en filtrant les paragraphes trop courts
(< min_paragraph_chars, souvent navigation / pied de page). Si aucun <p>
au total, le texte est vide -> le seuil min_chars de fetch_article_text fait
lever ScrapingError (article ignore, pas sauvegarde).
"""

import logging
from html.parser import HTMLParser

import requests

from ...commun.http import HttpClient
from ...commun.images import RobotsCache
from ...commun.schema import extract_domain

logger = logging.getLogger(__name__)


class ScrapingError(RuntimeError):
    """Page non recuperee ou non exploitable (HTTP != 200, content-type non HTML, texte trop court)."""


class RobotsBlockedError(ScrapingError):
    """Le robots.txt du domaine interdit la page pour notre User-Agent."""


class _ArticleTextParser(HTMLParser):
    """Collecte le texte des <p>, en retenant le conteneur de priorite :
    <article> > [itemprop=articleBody] > <main> > (hors conteneur)."""

    _PRIORITY = ("article", "articleBody", "main")

    def __init__(self):
        super().__init__()
        self._stack: list[tuple[str, str | None]] = []  # (tag, conteneur) par balise ouvrante
        self._p_depth = 0
        self._p_container: str | None = None
        self._current: list[str] = []
        self.paragraphs: list[str] = []
        self.by_container: dict[str, list[str]] = {name: [] for name in self._PRIORITY}

    def _active_container(self) -> str | None:
        for _tag, container in reversed(self._stack):
            if container:
                return container
        return None

    def handle_starttag(self, tag, attrs):
        container = None
        if tag == "article":
            container = "article"
        elif tag == "main":
            container = "main"
        elif tag in ("div", "section") and dict(attrs).get("itemprop", "").lower() == "articlebody":
            container = "articleBody"
        self._stack.append((tag, container))
        if tag == "p":
            self._p_depth += 1
            self._p_container = self._active_container()
            self._current = []

    def handle_endtag(self, tag):
        if tag == "p" and self._p_depth:
            self._p_depth -= 1
            text = " ".join("".join(self._current).split())
            if text:
                self.paragraphs.append(text)
                if self._p_container:
                    self.by_container[self._p_container].append(text)
            self._current = []
            self._p_container = None
        # depile jusqu'a la balise ouvrante correspondante (tolere les balises non fermees)
        for i in range(len(self._stack) - 1, -1, -1):
            if self._stack[i][0] == tag:
                del self._stack[i:]
                break

    def handle_data(self, data):
        if self._p_depth:
            self._current.append(data)


def extract_article_text(html: str, min_paragraph_chars: int = 40) -> str:
    """Texte de l'article, robuste au site :

    - <p> de <article>, sinon de [itemprop=articleBody], sinon de <main> ;
    - sinon (aucun conteneur semantique) fallback generique : tous les <p>
      de la page en filtrant ceux < min_paragraph_chars (nav/pied de page),
      ou tous les <p> si le filtre ne garde rien ;
    - vide si la page n'a aucun <p>.
    """
    parser = _ArticleTextParser()
    parser.feed(html)
    for name in _ArticleTextParser._PRIORITY:
        if parser.by_container[name]:
            return "\n\n".join(parser.by_container[name]).strip()
    paragraphs = parser.paragraphs
    filtered = [p for p in paragraphs if len(p) >= min_paragraph_chars]
    return "\n\n".join(filtered or paragraphs).strip()


def fetch_article_text(http: HttpClient, robots: RobotsCache, url: str, min_chars: int = 200, min_paragraph_chars: int = 40) -> str:
    """Recupere le texte complet de la page article (robots.txt verifie avant).

    Leve RobotsBlockedError si le robots.txt interdit la page pour notre UA,
    ScrapingError si la page n'est pas recuperee ou si le texte extrait est
    trop court (< min_chars).
    """
    domain = extract_domain(url) or ""
    if not robots.allows(domain, url):
        raise RobotsBlockedError(f"robots.txt de {domain} interdit {url} pour {http.user_agent}")

    try:
        resp = http.get(url)
    except requests.RequestException as exc:
        raise ScrapingError(f"GET {url} echoue: {type(exc).__name__}: {exc}") from exc
    if resp.status_code != 200:
        raise ScrapingError(f"page {url} -> HTTP {resp.status_code}")
    content_type = (resp.headers.get("Content-Type") or "").lower()
    if "html" not in content_type:
        raise ScrapingError(f"page {url} content-type non HTML: {content_type or 'inconnu'}")

    text = extract_article_text(resp.text, min_paragraph_chars=min_paragraph_chars)
    if len(text) < min_chars:
        raise ScrapingError(f"texte extrait trop court ({len(text)} < {min_chars} caracteres) pour {url}")
    logger.info("texte complet scrape depuis %s (%d caracteres)", url, len(text))
    return text
