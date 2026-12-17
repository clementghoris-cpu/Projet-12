"""Parser robots.txt conforme RFC 9309 (remplace urllib.robotparser).

Pourquoi pas urllib.robotparser : il abandonne un groupe des qu'il voit une
ligne vide apres 'User-agent:' (avant toute regle), ce qui fait perdre tout
le groupe 'User-agent: *' de sites comme bbc.co.uk (ligne vide entre les
Sitemap: et le premier Disallow:) -> can_fetch() repond alors 'autorise'
a des chemins pourtant interdits.

Regles implementees ici :
- les groupes sont delimites par les lignes User-agent ; lignes vides et
  commentaires ignores ; plusieurs lignes User-agent consecutives forment
  un meme groupe ;
- un groupe s'applique a notre UA si l'un de ses agents est '*' ou est une
  sous-chaine (casse ignoree) du token UA (partie avant '/') ; un groupe
  specifique (non '*') prioritaire sur le groupe '*' ;
- regles Allow/Disallow avec joker '*' et ancre de fin '$' ; c'est la regle
  correspondante la plus longue qui gagne (a egale, Allow gagne) ;
- aucun groupe applicable ou aucune regle correspondante -> autorise.
"""

import re
from dataclasses import dataclass
from urllib.parse import urlsplit


@dataclass
class _Rule:
    pattern: str
    regex: re.Pattern
    allowance: bool  # True = Allow, False = Disallow

    @classmethod
    def compile(cls, pattern: str, allowance: bool) -> "_Rule":
        # '*' -> '.*', '$' final -> ancre de fin ; le reste est literal
        rx = "".join(".*" if c == "*" else re.escape(c) for c in pattern)
        if rx.endswith("\\$"):
            rx = rx[:-2] + "$"
        return cls(pattern=pattern, regex=re.compile(rx), allowance=allowance)

    def match_len(self, path: str) -> int | None:
        """Longueur du pattern si la regle correspond au chemin, None sinon."""
        if self.regex.match(path):
            return len(self.pattern)
        return None


@dataclass
class _Group:
    agents: list[str]
    rules: list[_Rule]

    def applies_to(self, ua_token: str) -> bool:
        return any(a == "*" or a in ua_token for a in self.agents)


class RobotsRules:
    """Regles robots.txt parsees ; interrogeables via can_fetch(user_agent, url)."""

    def __init__(self, groups: list[_Group]):
        self.groups = groups

    def can_fetch(self, user_agent: str, url: str) -> bool:
        token = user_agent.split("/")[0].lower()
        specific = [g for g in self.groups if "*" not in g.agents and g.applies_to(token)]
        group = specific[0] if specific else next(
            (g for g in self.groups if "*" in g.agents and g.applies_to(token)), None
        )
        if group is None:
            return True  # aucun groupe applicable -> autorise
        parts = urlsplit(url)
        path = parts.path or "/"
        if parts.query:
            path += "?" + parts.query
        best_len = -1
        allowed = True
        for rule in group.rules:
            n = rule.match_len(path)
            if n is None:
                continue
            if n > best_len or (n == best_len and rule.allowance):
                best_len = n
                allowed = rule.allowance
        return allowed


def parse_robots(content: str) -> RobotsRules:
    """Parse le contenu d'un robots.txt (lignes vides et commentaires ignores)."""
    groups: list[_Group] = []
    agents: list[str] = []
    rules: list[_Rule] = []
    for raw in content.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        field, _, value = line.partition(":")
        field = field.strip().lower()
        value = value.strip()
        if field == "user-agent":
            if rules:  # les regles precedente appartiennent au groupe precedent
                groups.append(_Group(agents, rules))
                agents, rules = [], []
            if value:
                agents.append(value.lower())
        elif field in ("allow", "disallow") and agents:
            if value:  # 'Disallow:' vide = tout autorise -> aucune regle
                rules.append(_Rule.compile(value, field == "allow"))
    if agents:
        groups.append(_Group(agents, rules))
    return RobotsRules(groups)
