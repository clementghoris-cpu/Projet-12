"""Configuration, constantes et compteurs de run de l'extracteur Presse NewsData.io."""

import argparse
import logging
import os
from dataclasses import dataclass
from pathlib import Path

from ...commun.config import PROJECT_ROOT, BaseConfig
from ...commun.stats import StatsRunImages

logger = logging.getLogger(__name__)

ENV_FILE = PROJECT_ROOT / ".env"

DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "ressources" / "data" / "raw" / "presse" / "newsdata"
DEFAULT_USER_AGENT = "CheckItAI-Pipeline/0.1 (Projet-12, extraction Presse NewsData.io)"

# API v2 (https://newsdata.io/documentation) : endpoint /2/news, filtre par source_url
API_BASE_URL = "https://newsdata.io/api/2/news"

DEFAULT_MAX_ARTICLES = 30
DEFAULT_SIZE = 10  # nb d'articles par page (plan gratuit : max 10)

# Filtre retenu (rapport section 3.2.3.1) : les sources BBC.
# En v2, le parametre source_url prend l'URL de la source (bbc.com), pas son id.
DEFAULT_SOURCE_URL = "bbc.com"
DEFAULT_LANGUAGE = "en"


@dataclass
class Config(BaseConfig):
    """Parametres d'une run d'extraction Presse NewsData.io."""

    source_url: str = DEFAULT_SOURCE_URL  # filtre source_url (ex. 'bbc.com')
    language: str = DEFAULT_LANGUAGE  # filtre language (ex. 'en')
    query: str = ""  # q : requete texte libre (optionnelle)
    category: str = ""  # filtre category (ex. 'technology')
    country: str = ""  # filtre country, codes pays (ex. 'us,gb')
    size: int = DEFAULT_SIZE  # nb d'articles par page
    max_articles: int = DEFAULT_MAX_ARTICLES  # nb max d'articles conserves
    max_pages: int = 0  # nb max de pages requetees, 0 = illimite (le quota arrete)
    scrape_articles: bool = True  # texte complet via scraping de la page si le contenu API manque
    min_scrape_chars: int = 200  # seuil de texte extrait considere comme un article complet
    min_paragraph_chars: int = 40  # fallback scraping : ignore les <p> plus courts (nav/pied de page)
    api_key: str = ""  # resolu dans parse_args (NEWSDATA_API_KEY)
    output_dir: Path = DEFAULT_OUTPUT_DIR
    user_agent: str = DEFAULT_USER_AGENT

    def to_dict(self) -> dict:
        d = super().to_dict()
        d["api_key"] = "***" if self.api_key else ""  # jamais de cle en clair dans le rapport
        return d


@dataclass
class StatsRun(StatsRunImages):
    """Compteurs KPIs d'une run NewsData.io (base commune + images + API)."""

    pages_requetees: int = 0  # appels /2/news effectues (1 page = 1 credit)
    quota_atteint: bool = False  # True si l'API a repondu 429/quota -> resultats partiels sauvegardes
    credits_restants: int | None = None  # X-API-Limit-Remaining de la derniere reponse
    articles_recus: int = 0  # articles retournes par l'API (avant filtres client)
    articles_sans_url: int = 0  # article sans url (url_originale obligatoire)
    articles_doublons: int = 0  # id deja vu dans la run (anti-doublon)
    textes_scrapes: int = 0  # texte complet recupere par scraping de la page article
    textes_scrapes_echoues: int = 0  # scraping echoue -> article ignore (NON sauvegarde)
    textes_robots_bloques: int = 0  # robots.txt interdit la page -> article ignore (NON sauvegarde)


def load_newsdata_api_key(env_file: Path = ENV_FILE) -> str:
    """Lit NEWSDATA_API_KEY directement depuis ce module (gestion de cle propre au script).

    Priorite : variable d'environnement NEWSDATA_API_KEY, puis entree
    NEWSDATA_API_KEY du fichier .env (racine du projet).
    La valeur n'est jamais logguee. Si la cle est introuvable : log ERROR
    puis arret du script (SystemExit).
    """
    if os.environ.get("NEWSDATA_API_KEY"):
        return os.environ["NEWSDATA_API_KEY"]
    value = ""
    if env_file.is_file():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            if key.strip() == "NEWSDATA_API_KEY":
                value = val.strip().strip("\"'")
                break
    if not value:
        logger.error(
            "Cle API 'NEWSDATA_API_KEY' introuvable : ni variable d'environnement "
            "NEWSDATA_API_KEY, ni entree dans %s. Arret du script.",
            env_file,
        )
        raise SystemExit(2)
    logger.info("cle NEWSDATA_API_KEY chargee depuis %s", env_file)
    return value


def parse_args(argv: list[str] | None = None) -> Config:
    parser = argparse.ArgumentParser(
        prog="python -m src.extract.presse.newsdata",
        description=(
            "Extraction Presse via NewsData.io (API v2 /2/news), filtree sur les sources BBC. "
            "Ex. : --source-url bbc.com --language en --max-articles 30"
        ),
    )
    parser.add_argument("--source-url", default=DEFAULT_SOURCE_URL,
                        help=f"Filtre source_url v2, URL de la source (defaut: {DEFAULT_SOURCE_URL})")
    parser.add_argument("--language", default=DEFAULT_LANGUAGE,
                        help=f"Filtre language (defaut: {DEFAULT_LANGUAGE})")
    parser.add_argument("--query", default="",
                        help="Requete texte libre, param q (optionnel)")
    parser.add_argument("--category", default="",
                        help="Filtre category (ex. technology, optionnel)")
    parser.add_argument("--country", default="",
                        help="Filtre country, codes pays separes par des virgules (ex. us,gb, optionnel)")
    parser.add_argument("--size", type=int, default=DEFAULT_SIZE, metavar="N",
                        help=f"Nb d'articles par page, max 10 en plan gratuit (defaut: {DEFAULT_SIZE})")
    parser.add_argument("--max-articles", type=int, default=DEFAULT_MAX_ARTICLES, metavar="N",
                        help=f"Nombre max d'articles conserves (defaut: {DEFAULT_MAX_ARTICLES})")
    parser.add_argument("--max-pages", type=int, default=0, metavar="N",
                        help="Nombre max de pages requetees, 0 = illimite (defaut: 0)")
    parser.add_argument("--max-images", type=int, default=0, metavar="N",
                        help="Nombre max d'images telechargees, 0 = illimite (defaut: 0)")
    parser.add_argument("--no-scrape", dest="scrape_articles", action="store_false",
                        help="Ne pas scraper les pages articles quand le contenu API manque (plan gratuit) : "
                             "l'article est alors sauvegarde avec la meta_description")
    parser.add_argument("--min-scrape-chars", type=int, default=200, metavar="N",
                        help="Seuil de caracteres extrait d'une page pour valider le texte scrape (defaut: 200)")
    parser.add_argument("--min-paragraph-chars", type=int, default=40, metavar="N",
                        help="Fallback scraping sans conteneur semantique : ignore les <p> plus courts que ce seuil (defaut: 40)")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR,
                        help=f"Repertoire de sortie (defaut: {DEFAULT_OUTPUT_DIR})")
    parser.add_argument("--delay", type=float, default=1.0,
                        help="Delai en secondes entre deux requetes HTTP (defaut: 1.0)")
    parser.add_argument("--timeout", type=float, default=10.0,
                        help="Timeout HTTP en secondes (defaut: 10.0)")
    parser.add_argument("--verbose", action="store_true", help="Logs niveau DEBUG (defaut: INFO)")
    args = parser.parse_args(argv)

    return Config(
        source_url=args.source_url,
        language=args.language,
        query=args.query,
        category=args.category,
        country=args.country,
        size=args.size,
        max_articles=args.max_articles,
        max_pages=args.max_pages,
        scrape_articles=args.scrape_articles,
        min_scrape_chars=args.min_scrape_chars,
        min_paragraph_chars=args.min_paragraph_chars,
        api_key=load_newsdata_api_key(),
        max_images=args.max_images,
        output_dir=args.output_dir.expanduser().resolve(),
        delay=args.delay,
        timeout=args.timeout,
        verbose=args.verbose,
    )
