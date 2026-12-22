"""Configuration du pipeline de transformation."""

import argparse
from dataclasses import asdict, dataclass
from pathlib import Path

# src/transform/config.py -> racine du projet (Projet-12)
PROJECT_ROOT = Path(__file__).resolve().parents[2]

DEFAULT_RAW_DIR = PROJECT_ROOT / "ressources" / "data" / "raw"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "ressources" / "data" / "transform"


@dataclass
class TransformConfig:
    """Parametres d'une run de transformation.

    raw_dir : repertoire contenant les sous-dossiers de sources (fakenewsnet/,
    factcheckers/, presse/) produits par src/extract/.
    output_dir : repertoire de sortie (Parquet/CSV + rapport + logs).
    format : 'parquet', 'csv' ou 'both'.
    replay : si True, relit aussi les raw suffixes '.processed' (rejeu de
    l'historique, ex. apres un fix de code) sans les renommer.
    """

    raw_dir: Path = DEFAULT_RAW_DIR
    output_dir: Path = DEFAULT_OUTPUT_DIR
    format: str = "parquet"  # parquet | csv | both
    verbose: bool = False
    max_texte_chars: int = 0  # 0 = pas de troncature du texte
    replay: bool = False

    def to_dict(self) -> dict:
        return {k: str(v) if isinstance(v, Path) else v for k, v in asdict(self).items()}


def parse_args(argv: list[str] | None = None) -> TransformConfig:
    parser = argparse.ArgumentParser(
        prog="src.transform",
        description="Transforme les articles bruts (raw/) en dataset exploitable (Parquet/CSV).",
    )
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR,
                        help="repertoire des donnees brutes (defaut: ressources/data/raw)")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR,
                        help="repertoire de sortie (defaut: ressources/data/transform)")
    parser.add_argument("--format", choices=["parquet", "csv", "both"], default="parquet",
                        help="format d'export (defaut: parquet)")
    parser.add_argument("--max-texte-chars", type=int, default=0,
                        help="tronque le texte a N caracteres (0 = pas de troncature)")
    parser.add_argument("--verbose", action="store_true", help="logs niveau DEBUG")
    parser.add_argument("--replay", action="store_true",
                        help="relit aussi les raw deja traites (suffixe .processed) sans les renommer")
    args = parser.parse_args(argv)
    return TransformConfig(
        raw_dir=args.raw_dir,
        output_dir=args.output_dir,
        format=args.format,
        verbose=args.verbose,
        max_texte_chars=args.max_texte_chars,
        replay=args.replay,
    )
