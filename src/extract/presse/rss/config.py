"""Configuration, presets des flux RSS et compteurs de run de l'extracteur Presse RSS."""

import argparse
from dataclasses import dataclass
from pathlib import Path

from ...commun.config import PROJECT_ROOT, BaseConfig
from ...commun.stats import StatsRunImages

DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "ressources" / "data" / "raw" / "presse" / "rss"
# UA identifiable, sans mot-cle bloque par le WAF de silicon.fr ('extraction ...')
DEFAULT_USER_AGENT = "CheckItAI-Pipeline/0.1 (Projet-12, presse RSS)"

DEFAULT_MAX_ARTICLES = 50  # le flux RSS expose ~20-50 dernieres entrees

FEEDS: dict[str, dict[str, str]] = {
    "silicon": {"url": "http://www.silicon.fr/feed", "langue": "fr"},
}


@dataclass
class Config(BaseConfig):
    """Parametres d'une run d'extraction Presse RSS (un flux par run)."""

    feed: str = "silicon"  # cle de FEEDS
    url: str = ""  # defaut: preset du flux
    langue: str = ""  # defaut: preset du flux
    max_articles: int = DEFAULT_MAX_ARTICLES  # nb max d'articles conserves
    output_dir: Path = DEFAULT_OUTPUT_DIR
    user_agent: str = DEFAULT_USER_AGENT

    def __post_init__(self) -> None:
        preset = FEEDS.get(self.feed)
        if preset is None:
            raise ValueError(f"flux inconnu: {self.feed!r} (attendu: {', '.join(sorted(FEEDS))})")
        if not self.url:
            self.url = preset["url"]
        if not self.langue:
            self.langue = preset["langue"]


@dataclass
class StatsRun(StatsRunImages):
    """Compteurs KPIs d'une run RSS (base commune + images + flux)."""

    entrees_lues: int = 0  # items lus dans le flux
    entrees_sans_url: int = 0  # entree sans link (url_originale obligatoire)
    entrees_doublons: int = 0  # id deja vu dans la run (anti-doublon)
    flux_erreur: bool = False  # True si le flux n'a pas pu etre recupere


def parse_args(argv: list[str] | None = None) -> Config:
    parser = argparse.ArgumentParser(
        prog="python -m src.extract.presse.rss",
        description=(
            "Extraction Presse via flux RSS (feedparser). "
            "Une invocation = un flux. Ex. : --feed silicon --max-articles 30"
        ),
    )
    parser.add_argument("--feed", choices=sorted(FEEDS), default="silicon",
                        help="Flux RSS a extraire (preset url + langue)")
    parser.add_argument("--url", default="",
                        help="Override de l'URL du flux (defaut: preset de --feed)")
    parser.add_argument("--langue", default="",
                        help="Override de la langue ISO 639-1 (defaut: preset de --feed)")
    parser.add_argument("--max-articles", type=int, default=DEFAULT_MAX_ARTICLES, metavar="N",
                        help=f"Nombre max d'articles conserves (defaut: {DEFAULT_MAX_ARTICLES})")
    parser.add_argument("--max-images", type=int, default=0, metavar="N",
                        help="Nombre max d'images telechargees, 0 = illimite (defaut: 0)")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR,
                        help=f"Repertoire de sortie (defaut: {DEFAULT_OUTPUT_DIR})")
    parser.add_argument("--delay", type=float, default=1.0,
                        help="Delai en secondes entre deux requetes HTTP (defaut: 1.0)")
    parser.add_argument("--timeout", type=float, default=10.0,
                        help="Timeout HTTP en secondes (defaut: 10.0)")
    parser.add_argument("--verbose", action="store_true", help="Logs niveau DEBUG (defaut: INFO)")
    args = parser.parse_args(argv)

    return Config(
        feed=args.feed,
        url=args.url,
        langue=args.langue,
        max_articles=args.max_articles,
        max_images=args.max_images,
        output_dir=args.output_dir.expanduser().resolve(),
        delay=args.delay,
        timeout=args.timeout,
        verbose=args.verbose,
    )
