"""Client de l'API Google Fact Check Tools : claims:search avec pagination."""

import logging

from ..commun.http import HttpClient
from .config import API_BASE_URL, Config

logger = logging.getLogger(__name__)


class ApiQuotaError(RuntimeError):
    """Levee quand l'API signale un depassement de quota / rate limit :
    HTTP 429, ou 403 avec 'quota' dans le corps de la reponse."""


class FactCheckClient:
    """Appelle claims:search page par page (pageToken) et yield les claims."""

    def __init__(self, client: HttpClient, config: Config):
        self.client = client
        self.config = config
        self.pages_requetees = 0

    def _params(self, page_token: str = "") -> dict:
        params = {
            "key": self.config.api_key,
            "reviewPublisherSiteFilter": self.config.publisher_site,
            "languageCode": self.config.language_code,
            "pageSize": self.config.page_size,
        }
        if self.config.query:
            params["query"] = self.config.query
        if self.config.max_age_days > 0:
            params["maxAgeDays"] = self.config.max_age_days
        if page_token:
            params["pageToken"] = page_token
        return params

    def search_claims(self):
        """Yield les claims (dict) page par page, jusqu'a epuisement des resultats.

        Le filtrage/limitation du nombre d'articles se fait dans le pipeline.
        Leve ApiQuotaError si quota/rate limit atteint (429 ou 403 'quota'),
        RuntimeError pour toute autre erreur HTTP (400/500/...).
        """
        page_token = ""
        while True:
            self.pages_requetees += 1
            resp = self.client.get(API_BASE_URL, params=self._params(page_token))

            if resp.status_code != 200:
                body = resp.text[:300]
                if resp.status_code == 429 or "quota" in body.lower():
                    raise ApiQuotaError(
                        f"quota/rate limit API atteint - HTTP {resp.status_code}: {body}"
                    )
                raise RuntimeError(
                    f"API claims:search -> HTTP {resp.status_code}: {body}"
                )
            
            data = resp.json()
            claims = data.get("claims") or []

            logger.info(
                "page %d: %d claim(s) retournes, nextPageToken present=%s",
                self.pages_requetees, len(claims), bool(data.get("nextPageToken")),
            )

            yield from claims
            
            page_token = data.get("nextPageToken") or ""

            if not page_token:
                logger.info("fin des resultats apres %d page(s)", self.pages_requetees)
                return
