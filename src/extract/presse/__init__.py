"""Extracteurs de la categorie Presse etablie (rapport d'exploration section 3.2.3).

Deux sources, deux scripts :
- newsdata/ : API NewsData.io v2 (/2/news), filtree sur les sources BBC (3.2.3.1) ;
- rss/      : flux RSS (feedparser), ex. Silicon.fr (3.2.3.2).

Le code commun (HTTP, images/robots.txt, schema cible, squelette de run) vit
dans src/extract/commun/.
"""
