"""Configuration de base commune aux extracteurs de sources."""

from dataclasses import asdict, dataclass
from pathlib import Path

# src/extract/commun/config.py -> racine du projet (Projet-12)
PROJECT_ROOT = Path(__file__).resolve().parents[3]

DEFAULT_USER_AGENT = "CheckItAI-Pipeline/0.1 (Projet-12)"


@dataclass
class BaseConfig:
    """Parametres communs d'une run d'extraction.

    Les extracteurs sous-classent en ajoutant leurs parametres specifiques
    (tous les champs doivent avoir une valeur par defaut).
    """

    output_dir: Path = PROJECT_ROOT / "ressources" / "data" / "raw"
    delay: float = 1.0  # delai en secondes entre deux requetes HTTP
    timeout: float = 10.0  # timeout HTTP en secondes
    verbose: bool = False  # True = logs niveau DEBUG
    user_agent: str = DEFAULT_USER_AGENT
    download_images: bool = True  # telecharge les images accessibles autorisees par robots.txt
    max_images: int = 0  # 0 = pas de limite de telechargement d'images

    def to_dict(self) -> dict:
        return {k: str(v) if isinstance(v, Path) else v for k, v in asdict(self).items()}
