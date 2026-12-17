"""Nettoyage avance du texte des articles.

Etend le clean_text() de l'extraction (deja applique a la source) par une
normalisation destinee au NLP : forme Unicode NFKC, suppression des caracteres
de controle, normalisation des quotes/tirets, espaces, troncature optionnelle.
"""

import logging
import re
import unicodedata

logger = logging.getLogger(__name__)

# Caracteres de controle C0/C1 sauf tabulation et saut de ligne
_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")
# Espaces multiples (espace, tab, retour chariot, saut de ligne repetes)
_MULTI_SPACE_RE = re.compile(r"[ \t\r\f\v]+")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")
# Quotes typographiques -> apostrophe droite, guillemets -> droits
_QUOTES_MAP = {
    "‘": "'", "’": "'", "‚": "'", "‛": "'",
    "“": '"', "”": '"', "„": '"', "‟": '"',
    "«": '"', "»": '"',
}
# Tirets/cadratin -> tiret simple
_DASHES_MAP = {
    "‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-", "―": "-",
}


def nettoie_texte(texte: str | None, max_chars: int = 0) -> str:
    """Normalise un texte pour le NLP.

    - None -> ''
    - forme Unicode NFKC (compatibilite : ligatures, exposés, etc.)
    - caracteres de controle supprimes (sauf \\n et \\t)
    - quotes typographiques -> ASCII, tirets -> '-'
    - espaces multiples reduits, sauts de ligne multiples reduits a '\n\n'
    - strip final
    - troncature a max_chars si > 0
    """
    if not texte:
        return ""
    t = unicodedata.normalize("NFKC", texte)
    t = _CTRL_RE.sub("", t)
    # separateurs de ligne/paragraphe Unicode -> saut de ligne standard
    t = t.replace("\u2028", "\n").replace("\u2029", "\n")
    for src, dst in {**_QUOTES_MAP, **_DASHES_MAP}.items():
        t = t.replace(src, dst)
    t = t.replace("\r\n", "\n").replace("\r", "\n")
    t = _MULTI_SPACE_RE.sub(" ", t)
    t = _MULTI_NEWLINE_RE.sub("\n\n", t)
    # supprime les espaces en debut/fin de chaque ligne
    t = "\n".join(line.strip() for line in t.split("\n"))
    t = t.strip()
    if max_chars > 0 and len(t) > max_chars:
        t = t[:max_chars].rsplit(" ", 1)[0] + "…"
        logger.debug("texte tronque a %d caracteres", max_chars)
    return t
