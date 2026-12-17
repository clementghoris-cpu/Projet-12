"""Client HTTP commun : User-Agent identifiable, timeout, delai entre requetes."""

import logging
import time

import requests

logger = logging.getLogger(__name__)


class HttpClient:
    """Client HTTP : User-Agent identifiable, timeout, delai entre requetes."""

    def __init__(self, user_agent: str, timeout: float, delay: float):
        self.user_agent = user_agent
        self.timeout = timeout
        self.delay = delay
        self.session = requests.Session()
        self.session.headers["User-Agent"] = user_agent
        self._last_request = 0.0

    def _throttle(self) -> None:
        wait = self.delay - (time.monotonic() - self._last_request)
        if wait > 0:
            time.sleep(wait)
        self._last_request = time.monotonic()

    def get(self, url: str, params: dict | None = None) -> requests.Response:
        """GET avec params query. Les cles d'API ('key', 'apikey') sont masquees dans les logs."""
        self._throttle()
        resp = self.session.get(url, params=params, timeout=self.timeout)
        safe_params = {k: ("***" if k.lower() in ("key", "apikey") else v) for k, v in (params or {}).items()}
        logger.debug("GET %s params=%s -> %d", url, safe_params, resp.status_code)
        return resp

    def is_accessible(self, url: str) -> bool:
        """True si l'URL repond (HEAD, avec repli GET si HEAD non supporte)."""
        try:
            self._throttle()
            resp = self.session.head(url, allow_redirects=True, timeout=self.timeout)
            if resp.status_code == 405:  # HEAD refuse : tester en GET stream
                self._throttle()
                with self.session.get(url, stream=True, timeout=self.timeout) as g:
                    logger.debug("GET %s -> %d", url, g.status_code)
                    return g.status_code < 400
            logger.debug("HEAD %s -> %d", url, resp.status_code)
            return resp.status_code < 400
        except requests.RequestException as exc:
            logger.debug("HEAD %s echoue: %s", url, exc)
            return False

    def fetch_robots_txt(self, domain: str) -> str | None:
        """Contenu du robots.txt du domaine.

        Retourne "" si le site n'en a pas (404 -> tout autorise, standard robots),
        None en cas d'erreur reseau ou statut anormal (conservateur : on bloque).
        """
        for scheme in ("https", "http"):
            try:
                self._throttle()
                resp = self.session.get(f"{scheme}://{domain}/robots.txt", timeout=self.timeout)
                logger.debug("robots.txt %s://%s -> %d", scheme, domain, resp.status_code)
                if resp.status_code == 200:
                    return resp.text
                if resp.status_code == 404:
                    return ""
            except requests.RequestException as exc:
                logger.debug("robots.txt %s://%s echoue: %s", scheme, domain, exc)
                continue
        logger.warning("robots.txt illisible pour %s -> telechargement bloque (conservateur)", domain)
        return None

    def download(self, url: str) -> tuple[bytes, str | None]:
        """Telecharge le contenu binaire. Retourne (contenu, content-type)."""
        self._throttle()
        with self.session.get(url, stream=True, timeout=self.timeout) as resp:
            resp.raise_for_status()
            content, content_type = resp.content, resp.headers.get("Content-Type")
        logger.debug("GET %s -> %d octets (%s)", url, len(content), content_type)
        return content, content_type
