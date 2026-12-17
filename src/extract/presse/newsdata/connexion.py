"""Client de l'API NewsData.io v2 : GET /2/news avec pagination (next_page -> param page)."""

import logging

from ...commun.http import HttpClient
from .config import API_BASE_URL, Config

logger = logging.getLogger(__name__)


class ApiQuotaError(RuntimeError):
    """Levee quand l'API signale un depassement de quota / rate limit :
    HTTP 429, corps 'error' avec code/message contenant quota/rate/credit,
    ou plus aucun credit journalier (X-API-Limit-Remaining: 0)."""


def _error_info(resp) -> tuple[str, str]:
    """Extrait (code, message) du corps d'erreur v2 {"status":"error","results":{...}}."""
    try:
        data = resp.json()
    except ValueError:
        return "", resp.text[:300]
    results = data.get("results")
    if isinstance(results, dict):
        return str(results.get("code") or ""), str(results.get("message") or "")
    return str(data.get("status") or ""), str(results)[:300]


class NewsDataClient:
    """Appelle /2/news page par page (page = next_page) et yield les articles bruts."""

    def __init__(self, client: HttpClient, config: Config):
        self.client = client
        self.config = config
        self.pages_requetees = 0
        self.credits_restants: int | None = None

    def _params(self, page: str | None = None) -> dict:
        params = {
            "apikey": self.config.api_key,
            "size": self.config.size,
        }
        if self.config.source_url:
            params["source_url"] = self.config.source_url
        if self.config.language:
            params["language"] = self.config.language
        if self.config.query:
            params["q"] = self.config.query
        if self.config.category:
            params["category"] = self.config.category
        if self.config.country:
            params["country"] = self.config.country
        if page:
            params["page"] = page
        return params

    def _check_quota(self, status_code: int, code: str, message: str) -> None:
        haystack = f"{code} {message}".lower()
        if status_code == 429 or "quota" in haystack or "rate limit" in haystack or "credit" in haystack:
            raise ApiQuotaError(f"quota/rate limit API atteint - HTTP {status_code} {code}: {message}")

    def search_news(self):
        """Yield les articles (dict) page par page, jusqu'a epuisement (next_page absent).

        Le filtrage/limitation du nombre d'articles se fait dans le pipeline.
        Leve ApiQuotaError si quota/rate limit atteint, RuntimeError pour toute
        autre erreur (ex. HTTP 422 filtre source_url invalide).
        """
        page = None
        while True:
            if self.config.max_pages > 0 and self.pages_requetees >= self.config.max_pages:
                logger.info("max_pages=%d atteint, arret de la pagination", self.config.max_pages)
                return
            self.pages_requetees += 1
            resp = self.client.get(API_BASE_URL, params=self._params(page))

            remaining = resp.headers.get("X-API-Limit-Remaining")
            if remaining is not None and remaining.isdigit():
                self.credits_restants = int(remaining)

            if resp.status_code != 200:
                code, message = _error_info(resp)
                self._check_quota(resp.status_code, code, message)
                raise RuntimeError(f"API /2/news -> HTTP {resp.status_code} {code}: {message}")

            data = resp.json()
            if data.get("status") != "success":
                code, message = _error_info(resp)
                self._check_quota(resp.status_code, code, message)
                raise RuntimeError(f"API /2/news statut={data.get('status')!r} {code}: {message}")

            results = data.get("results") or []
            logger.info(
                "page %d: %d article(s), next_page present=%s, credits restants=%s",
                self.pages_requetees, len(results), bool(data.get("next_page")), self.credits_restants,
            )

            yield from results

            page = data.get("next_page")
            if not page:
                logger.info("fin des resultats apres %d page(s)", self.pages_requetees)
                return
            if self.credits_restants == 0:
                raise ApiQuotaError("plus aucun credit journalier (X-API-Limit-Remaining: 0)")
