"""Configuration, constantes et compteurs de run de l'extracteur FakeNewsNet."""

import argparse
from dataclasses import dataclass
from pathlib import Path

from ..commun.config import PROJECT_ROOT, BaseConfig
from ..commun.stats import StatsRunImages

DEFAULT_INPUT_DIR = PROJECT_ROOT / "ressources" / "FakeNewsNet"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "ressources" / "data" / "raw" / "fakenewsnet"

DEFAULT_USER_AGENT = "CheckItAI-Pipeline/0.1 (Projet-12, extraction FakeNewsNet)"

# Fichiers source retenus : (nom du fichier, dataset, label_verdict).
# PolitiFact_fake_news_content.csv est volontairement exclu : il est
# byte-identique a PolitiFact_real_news_content.csv (meme md5 constate le
# 2026-12-16), le label serait donc faux pour un contenu identique.
SOURCE_FILES: tuple[tuple[str, str, str], ...] = (
    ("BuzzFeed_fake_news_content.csv", "buzzfeed", "fake"),
    ("BuzzFeed_real_news_content.csv", "buzzfeed", "real"),
    ("PolitiFact_real_news_content.csv", "politifact", "real"),
)


@dataclass
class Config(BaseConfig):
    """Parametres d'une run d'extraction FakeNewsNet."""

    input_dir: Path = DEFAULT_INPUT_DIR
    output_dir: Path = DEFAULT_OUTPUT_DIR
    max_per_file: int = 0  # 0 = tous les articles de chaque fichier CSV
    # download_images / max_images sont herites de BaseConfig (fixes, non exposes en CLI)
    user_agent: str = DEFAULT_USER_AGENT


@dataclass
class StatsRun(StatsRunImages):
    """Compteurs KPIs d'une run FakeNewsNet (base commune + images, via StatsRunImages)."""


def parse_args(argv: list[str] | None = None) -> Config:
    parser = argparse.ArgumentParser(
        prog="python -m src.extract.fakenewsnet",
        description=(
            "Extraction FakeNewsNet : lecture des CSV locaux, test/telechargement "
            "des images (robots.txt), sauvegarde en JSON horodate + rapport de run."
        ),
    )
    parser.add_argument("--input-dir", type=Path, default=DEFAULT_INPUT_DIR, help=f"Repertoire des CSV d'entree (defaut: {DEFAULT_INPUT_DIR})")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR, help=f"Repertoire de sortie (defaut: {DEFAULT_OUTPUT_DIR})")
    parser.add_argument("--max-per-file", type=int, default=0, metavar="N", help="Nombre max d'articles lus par fichier CSV (0 = illimite, defaut: 0)")
    parser.add_argument("--delay", type=float, default=1.0, help="Delai en secondes entre deux requetes HTTP (defaut: 1.0)")
    parser.add_argument("--timeout", type=float, default=10.0, help="Timeout HTTP en secondes (defaut: 10.0)")
    parser.add_argument("--verbose", action="store_true", help="Logs niveau DEBUG (defaut: INFO)")
    args = parser.parse_args(argv)

    return Config(
        input_dir=args.input_dir.expanduser().resolve(),
        output_dir=args.output_dir.expanduser().resolve(),
        max_per_file=args.max_per_file,
        delay=args.delay,
        timeout=args.timeout,
        verbose=args.verbose,
    )
