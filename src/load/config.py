"""Configuration du pipeline de loading (Parquet -> PostgreSQL)."""

import argparse
import os
from dataclasses import asdict, dataclass
from pathlib import Path

# src/load/config.py -> racine du projet (Projet-12)
PROJECT_ROOT = Path(__file__).resolve().parents[2]

DEFAULT_INPUT_DIR = PROJECT_ROOT / "ressources" / "data" / "transform"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "ressources" / "data" / "load"


@dataclass
class LoadConfig:
    """Parametres d'une run de loading.

    input_dir : repertoire contenant les fichiers articles_*.parquet produits
    par src/transform/.
    output_dir : repertoire ou sont sauves les rapports de run JSON
    (rapport_run_<run_ts>.json).
    db_host, db_port, db_name, db_user, db_password : connexion PostgreSQL.
    Par defaut, les valeurs sont lues depuis les variables d'environnement
    POSTGRES_HOST, POSTGRES_PORT, POSTGRES_DB, POSTGRES_USER,
    POSTGRES_PASSWORD (compatibles docker-compose).
    verbose : logs niveau DEBUG.
    """

    input_dir: Path = DEFAULT_INPUT_DIR
    output_dir: Path = DEFAULT_OUTPUT_DIR
    db_host: str = "localhost"
    db_port: int = 5432
    db_name: str = "articles"
    db_user: str = "airflow"
    db_password: str = "airflow"
    verbose: bool = False

    def __post_init__(self) -> None:
        # Surcharge par variables d'environnement si presentes
        self.db_host = os.getenv("POSTGRES_HOST", self.db_host)
        self.db_port = int(os.getenv("POSTGRES_PORT", str(self.db_port)))
        self.db_name = os.getenv("POSTGRES_DB", self.db_name)
        self.db_user = os.getenv("POSTGRES_USER", self.db_user)
        self.db_password = os.getenv("POSTGRES_PASSWORD", self.db_password)

    @property
    def sqlalchemy_url(self) -> str:
        """URL de connexion SQLAlchemy."""
        return (
            f"postgresql+psycopg://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )

    def to_dict(self) -> dict:
        d = {k: str(v) if isinstance(v, Path) else v for k, v in asdict(self).items()}
        d["db_password"] = "***"  # ne jamais logger le mot de passe
        return d


def parse_args(argv: list[str] | None = None) -> LoadConfig:
    parser = argparse.ArgumentParser(
        prog="src.load",
        description="Charge les articles Parquet dans PostgreSQL.",
    )
    parser.add_argument("--input-dir", type=Path, default=DEFAULT_INPUT_DIR,
                        help="repertoire des fichiers Parquet (defaut: ressources/data/transform)")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR,
                        help="repertoire des rapports de run (defaut: ressources/data/load)")
    parser.add_argument("--db-host", default=None, help="hote PostgreSQL")
    parser.add_argument("--db-port", type=int, default=None, help="port PostgreSQL")
    parser.add_argument("--db-name", default=None, help="nom de la base")
    parser.add_argument("--db-user", default=None, help="utilisateur")
    parser.add_argument("--db-password", default=None, help="mot de passe")
    parser.add_argument("--verbose", action="store_true", help="logs niveau DEBUG")
    args = parser.parse_args(argv)

    config = LoadConfig(input_dir=args.input_dir, output_dir=args.output_dir, verbose=args.verbose)
    # Surcharge CLI prioritaire sur env
    if args.db_host is not None:
        config.db_host = args.db_host
    if args.db_port is not None:
        config.db_port = args.db_port
    if args.db_name is not None:
        config.db_name = args.db_name
    if args.db_user is not None:
        config.db_user = args.db_user
    if args.db_password is not None:
        config.db_password = args.db_password
    return config
