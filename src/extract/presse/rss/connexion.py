"""Connexion a un flux RSS : telechargement via le client HTTP commun, puis feedparser."""

import logging

import feedparser

from ...commun.http import HttpClient

logger = logging.getLogger(__name__)


def fetch_feed(client: HttpClient, url: str, tentatives: int = 3) -> feedparser.FeedParserDict:
    """Telecharge le flux (User-Agent, throttle, timeout du client HTTP) et le parse.

    Quelques WAF repondent 403 par intermittence : on retente avant d'abandonner.
    Leve RuntimeError si HTTP != 200 apres les tentatives, ou si le flux est
    illisible sans aucune entree.
    """
    resp = None

    for attempt in range(1, tentatives + 1):
        resp = client.get(url)

        if resp.status_code == 200:
            break

        logger.warning("flux RSS %s -> HTTP %d (tentative %d/%d)", url, resp.status_code, attempt, tentatives)

    if resp is None or resp.status_code != 200:
        raise RuntimeError(f"flux RSS {url} -> HTTP {resp.status_code if resp is not None else 'n/a'}: {(resp.text[:300] if resp is not None else '')}")
    
    feed = feedparser.parse(resp.content)

    if feed.bozo and not feed.entries:
        raise RuntimeError(f"flux RSS {url} illisible: {feed.bozo_exception}")
    
    logger.info("flux %s parse: %d entree(s), titre=%r", url, len(feed.entries), feed.feed.get("title"))
    return feed
