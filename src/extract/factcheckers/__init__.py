"""Extracteur de la source Fact-checkers (Google Fact Check Tools API, claims:search).

Une invocation du script extrait UNE source : le parametre d'API
reviewPublisherSiteFilter n'accepte qu'un seul site par requete, donc on
appelle le script deux fois (ex. --source snopes puis --source afp-factuel).
"""
