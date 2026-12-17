"""Compteurs de run, communs a toutes les sources."""

from dataclasses import asdict, dataclass, field


@dataclass
class StatsRun:
    """Compteurs KPIs communs d'une run. to_dict() produit les cles du rapport de run.

    Les extracteurs enrichissent en sous-classant (champs avec default).
    """

    articles_lus: int = 0
    articles_ecrits: int = 0
    dates_publication_manquantes: int = 0
    # Erreurs detaillees (contexte + exception), tracees aussi dans les logs
    erreurs: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class StatsRunImages(StatsRun):
    """StatsRun + compteurs de la strategie image (accessibilite, robots.txt, telechargement).

    Utilisee par les sources texte + image (FakeNewsNet, Presse).
    """

    images_avec_url: int = 0
    images_accessibles: int = 0
    images_mortes: int = 0
    images_telechargees: int = 0
    images_non_telechargees: int = 0
    images_robots_bloquees: int = 0
    images_contenu_non_image: int = 0
