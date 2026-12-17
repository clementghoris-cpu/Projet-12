"""Extracteur de la source Presse NewsData.io (API v2 /2/news, filtre BBC - rapport section 3.2.3.1).

Quand le champ 'content' de l'API est indisponible (plan gratuit), le texte complet
est recupere par scraping de la page article (robots.txt verifie) ; si le scraping
echoue ou est interdit, l'article n'est pas sauvegarde.
"""
