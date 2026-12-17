"""Configuration, presets des sources fact-checkers et compteurs de run.

La cle API Google est lue directement ici (voir load_google_api_key) :
variable d'environnement GOOGLE_API_KEY, puis le fichier .env a la racine
du projet. Si elle est introuvable : log ERROR + arret.
"""

import argparse
import logging
import os
from dataclasses import dataclass, field
from pathlib import Path

from ..commun.config import PROJECT_ROOT, BaseConfig
from ..commun.stats import StatsRun as BaseStatsRun

logger = logging.getLogger(__name__)

ENV_FILE = PROJECT_ROOT / ".env"

DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "ressources" / "data" / "raw" / "factcheckers"
DEFAULT_USER_AGENT = "CheckItAI-Pipeline/0.1 (Projet-12, extraction Fact-checkers)"

API_BASE_URL = "https://factchecktools.googleapis.com/v1alpha1/claims:search"

DEFAULT_MAX_ARTICLES = 30
DEFAULT_PAGE_SIZE = 30

# Deux sources retenues (rapport section 3.2.2) : Snopes pour l'anglais,
# AFP Factuel pour le francais. Chaque preset = filtre serveur
# reviewPublisherSiteFilter + languageCode de la requete API.
SOURCES: dict[str, dict[str, str]] = {
    "snopes": {"publisher_site": "snopes.com", "language_code": "en"},
    "afp-factuel": {"publisher_site": "factuel.afp.com", "language_code": "fr"},
}


@dataclass
class Config(BaseConfig):
    """Parametres d'une run d'extraction Fact-checkers (une source par run)."""

    source: str = "snopes"  # cle de SOURCES
    publisher_site: str = ""  # defaut: preset de source (reviewPublisherSiteFilter)
    language_code: str = ""  # defaut: preset de source (languageCode BCP-47)
    query: str = ""  # requete texte libre (optionnelle si filtre editeur)
    max_articles: int = DEFAULT_MAX_ARTICLES  # nb max d'articles conserves
    page_size: int = DEFAULT_PAGE_SIZE  # pageSize par appel API
    max_age_days: int = 0  # age max des resultats en jours, 0 = illimite
    api_key: str = ""  # resolu dans parse_args (GOOGLE_API_KEY)
    output_dir: Path = DEFAULT_OUTPUT_DIR
    user_agent: str = DEFAULT_USER_AGENT

    def __post_init__(self) -> None:
        preset = SOURCES.get(self.source)
        if preset is None:
            raise ValueError(f"source inconnue: {self.source!r} (attendu: {', '.join(sorted(SOURCES))})")
        if not self.publisher_site:
            self.publisher_site = preset["publisher_site"]
        if not self.language_code:
            self.language_code = preset["language_code"]

    def to_dict(self) -> dict:
        d = super().to_dict()
        d["api_key"] = "***" if self.api_key else ""  # jamais de cle en clair dans le rapport
        return d


@dataclass
class StatsRun(BaseStatsRun):
    """Compteurs KPIs d'une run Fact-checkers (base commune + specifique API)."""

    pages_requetees: int = 0  # appels claims:search effectues (1 appel = 1 requete contre le quota journalier)
    quota_atteint: bool = False  # True si l'API a repondu 429/403 quota -> resultats partiels sauvegardes
    claims_recus: int = 0  # claims retournes par l'API (avant filtre client)
    claims_sans_review: int = 0  # claims sans claimReview
    claims_hors_source: int = 0  # review d'un autre editeur (garde-fou client)
    claims_sans_url: int = 0  # review sans url (url_originale obligatoire)
    verdicts: dict[str, int] = field(default_factory=dict)  # textualRating brut -> effectif
    verdicts_normalises: dict[str | None, int] = field(default_factory=dict)  # fake/real/None -> effectif


def load_google_api_key(env_file: Path = ENV_FILE) -> str:
    """Lit GOOGLE_API_KEY directement depuis ce module.

    Priorite : variable d'environnement GOOGLE_API_KEY, puis entree
    GOOGLE_API_KEY du fichier .env (racine du projet).
    La valeur n'est jamais logguee. Si la cle est introuvable : log ERROR
    puis arret du script (SystemExit).
    """
    if os.environ.get("GOOGLE_API_KEY"):
        return os.environ["GOOGLE_API_KEY"]
    value = ""
    if env_file.is_file():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            if key.strip() == "GOOGLE_API_KEY":
                value = val.strip().strip("\"'")
                break
    if not value:
        logger.error(
            "Cle API 'GOOGLE_API_KEY' introuvable : ni variable d'environnement "
            "GOOGLE_API_KEY, ni entree dans %s. Arret du script.",
            env_file,
        )
        raise SystemExit(2)
    logger.info("cle GOOGLE_API_KEY chargee depuis %s", env_file)
    return value


def parse_args(argv: list[str] | None = None) -> Config:
    parser = argparse.ArgumentParser(
        prog="python -m src.extract.factcheckers",
        description=(
            "Extraction Fact-checkers via Google Fact Check Tools API (claims:search). "
            "Une invocation = une source : reviewPublisherSiteFilter n'accepte qu'un seul "
            "site par requete. Ex. : --source snopes --max-articles 30"
        ),
    )
    parser.add_argument("--source", choices=sorted(SOURCES), required=True,
                        help="Source fact-checker a extraire (preset editeur + langue)")
    parser.add_argument("--publisher-site", default="",
                        help="Override du reviewPublisherSiteFilter (defaut: preset de --source)")
    parser.add_argument("--language-code", default="",
                        help="Override du languageCode BCP-47 (defaut: preset de --source)")
    parser.add_argument("--query", default="",
                        help="Requete texte libre (optionnelle si filtre editeur pose)")
    parser.add_argument("--max-articles", type=int, default=DEFAULT_MAX_ARTICLES, metavar="N",
                        help=f"Nombre max d'articles conserves (defaut: {DEFAULT_MAX_ARTICLES})")
    parser.add_argument("--page-size", type=int, default=DEFAULT_PAGE_SIZE, metavar="N",
                        help=f"pageSize par appel API (defaut: {DEFAULT_PAGE_SIZE})")
    parser.add_argument("--max-age-days", type=int, default=0, metavar="N",
                        help="Age max des resultats en jours, 0 = illimite (defaut: 0)")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR,
                        help=f"Repertoire de sortie (defaut: {DEFAULT_OUTPUT_DIR})")
    parser.add_argument("--delay", type=float, default=1.0,
                        help="Delai en secondes entre deux requetes HTTP (defaut: 1.0)")
    parser.add_argument("--timeout", type=float, default=10.0,
                        help="Timeout HTTP en secondes (defaut: 10.0)")
    parser.add_argument("--verbose", action="store_true", help="Logs niveau DEBUG (defaut: INFO)")
    args = parser.parse_args(argv)

    return Config(
        source=args.source,
        publisher_site=args.publisher_site,
        language_code=args.language_code,
        query=args.query,
        max_articles=args.max_articles,
        page_size=args.page_size,
        max_age_days=args.max_age_days,
        api_key=load_google_api_key(),
        output_dir=args.output_dir.expanduser().resolve(),
        delay=args.delay,
        timeout=args.timeout,
        verbose=args.verbose,
    )
