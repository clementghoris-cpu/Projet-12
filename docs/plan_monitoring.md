# Plan de monitoring

Ce document décrit les différents composants surveillés, les KPIs générés lors de l'exécution des différentes pipelines, les seuils d'alerte, la gestion des erreurs, la fréquence de vérification, les logs, la procédure d'intervention par alerte.  

## 1. Périmètre et composants surveillés

- Architecture : Airflow, PostgreSQL + pqAdmin, Dashboard Streamlit conteneurisés et orchestrés par docker-compose.yaml. 
- DAGs : 4 DAGs d'extraction tournent chaque jour à 7h UTC; transform_articles et load_articles sont déclenchés par asset (data-aware scheduling).

| Composant | Rôle | Plannifié / tentatives | Ce qu'on y surveille |
|---|---|---|---|
| DAG extract_rss | Extraction flux RSS « silicon » (presse) | Quotidien 7 h UTC ; 3 tentatives / 5 min | articles écrits, erreur flux rss, images |
| DAG extract_newsdata | Extraction API NewsData.io (BBC) | Quotidien 7 h UTC ; 3 tentatives / 5 min | articles écrits, crédits restants, quota atteint, scrapping textes échoués |
| DAG extract_factcheckers | Extraction Google Fact Check Tools API | Quotidien 7 h UTC ; 3 tentatives / 5 min | articles écrits, quota atteint |
| DAG extract_fakenewsnet | Extraction dataset Kaggle FakeNewsNet (CSV statiques) | Quotidien 7 h UTC ; 3 tentatives / 5 min | articles écrits, dates publication manquantes, url/images mortes |
| DAG transform_articles | Nettoyage, features, contrôle qualité, export Parquet | Asset-driven (ET sur les raw des sources actives) ; 2 tentatives / 2 min | articles lus, doublons écartés, problemes validation, articles rejetes, textes vides après nettoyage, fichiers raw en attente |
| DAG load_articles | Insertion Parquet → PostgreSQL, renommage *.processed* | Asset-driven (clean/articles) ; 3 tentatives / 1 min | total insérés, total doublons, erreurs (dont connexion), parquet en attente |
| PostgreSQL (base articles) | Stockage final | Healthcheck *pg_isready* toutes les 10 s, restart: always | Joignabilité |
| Dashboard | Visualisation des rapports de run | restart: unless-stopped; healthcheck HTTP */healthz* toutes les 30 s | Joignabilité, agrégation de tous les 'rapport_run_*.json', auto-refresh |
| Variable Airflow *active_sources* | Active/désactive les sources sans modifier le code | Admin > Variables (UI Airflow) | Cohérence entre sources actives et datasets attendus |

Point d'attention : une source **active** qui extrait 0 article émet quand même son dataset (tâche en succès, par conception). L'alerte « 0 article » doit donc reposer sur le KPI, pas sur l'état du run Airflow.


## 2. Indicateurs (KPIs) suivis

Deux sources de mesure : 
- Dashboard : Lis les rapports de run JSON produits à chaque run (rapport_run_*.json sous le dossier **ressources/data**). Il montre les KPIs métier de chaque run de pipeline.
- l'UI Airflow et les logs de tâche montrent l'état d'exécution des runs (sucess / failed / running / skipped / retries).

| KPI | Source de la mesure | Où le voir | Ce qu'il détecte |
|---|---|---|---|
| Taux de succès des runs Airflow (success / failed / retry) | État des runs (base Airflow) + logs *logs/dag_id=<dag>/run_id=<run>/task_id=<task>/attempt=<n>.log* | UI Airflow + logs de tâche | Erreurs d'exécution (infra, config) |
| `articles_ecrits` par source et par run | Rapports extract : *ressources/data/raw/<source>/rapport_run_\*.json* | Dashboard (colonnes `articles_lus` / `articles_produits`, onglets « Derniers runs » et « Historique ») | Source retournant 0 article alors qu'elle est active |
| `credits_restants` / `quota_atteint` (NewsData) | Rapports extract newsdata | Dashboard (colonne `credits_restants`) | Épuisement du quota API journalier |
| `images_mortes` / `images_telechargees` | Rapports extract (fakenewsnet, presse) | Dashboard (colonnes `images_avec_url` / `images_telechargees`) | Dégradation de la partie multimodale (URLs mortes) |
| `problemes_validation`, `articles_rejetes`, `textes_vides_apres_nettoyage` | Rapports transform : *ressources/data/transform/rapport_run_\*.json* | Dashboard (colonnes `problemes_validation`, `articles_rejetes`)| Données corrompues en entrée |
| `total_inseres` / `total_doublons` | Rapports load : *ressources/data/load/rapport_run_\*.json* | Dashboard (colonnes `articles_produits` / `doublons` pour l'étape load) | Doublons, échecs d'insertion |

## 3. Seuils d'alerte

Deux niveaux :
- Seuil orange : à surveiller
- Seuil rouge : alerte

| # | Alerte | Composant | Seuil orange | Seuil rouge | Impact | Où lire l'alerte ? |
|---|---|---|---|---|---| --- |
| 1 | Échec de run Airflow | Tous les DAGs | - | ≥ 1 échec dans la journée |  Disponibilité du pipeline | UI Airflow |
| 2 | Articles extraits par source active | DAGs d'extraction | 0 article | 0 article sur 2 runs consécutifs | Fraîcheur des données | Dashboard / rapports de run |
| 3 | Quota API NewsData | extract_newsdata | `credits_restants` < 20 | `quota_atteint = true` ou `credits_restants` = 0 | Fraîcheur presse | Dashboard / rapports de run |
| 4 | Images mortes (FakeNewsNet) | extract_fakenewsnet | > 35 % des images avec URL inaccessibles | > 50 % | Qualité multimodale | Dashboard / rapports de run |
| 5 | Problèmes de validation (transform) | transform_articles | > 25 % des articles lus | > 50 % |  Qualité des données | Dashboard / rapports de run |
| 6 | Fichiers en attente | `ressources/data/raw/` + `ressources/data/transform/` | > 0 fichier non `.processed` depuis plus de 24 h | > 0 depuis plus de 72 h, ou erreur de lecture répétée sur le même fichier | Fraîcheur des données | Dashboard / rapports de run |
| 7 | Base injoignable | PostgreSQL, load_articles | - | Incident direct : erreur « connexion » dans un rapport load, healthcheck `pg_isready` en échec, ou absence de nouveau `rapport_run_*.json` alors que des runs Airflow ont eu lieu | Tous les KPI | Docker compose ps (healthchecks) |
| 8 | Doublons au load | load_articles | > 30 % des lignes lues hors re-jeu volontaire | > 80 % |  Traçabilité / qualité | Dashboard / rapports de run |
| 9 | Dashboard indisponible | Service Docker dashboard | Conteneur unhealthy ou redémarré dans la journée | Indisponible après redémarrage (`http://localhost:8501/healthz` ne répond plus) | Visibilité / contrôle quotidien | Docker compose ps (healthchecks) |

## 4. Gestion des erreurs

Comportement réel du pipeline par type d'erreur et KPI dégradé.

| Type d'erreur | Exemples dans ce projet | Comportement actuel du pipeline | Nouvelle tentative ? | KPI dégradé |
|---|---|---|---|---|
| Temporaire (réseau, timeout, 5xx) | Flux RSS injoignable, timeout API | Timeout HttpClient | Oui, nouvelle tentative Airflow (max 3), puis échec du run → alerte 1 | Taux de succès des runs |
| Quota / rate limit (429, ou 403 avec « quota ») | Quota journalier NewsData, rate limit Google Fact Check | `ApiQuotaError` → arrêt propre : résultats partiels sauvegardés, `quota_atteint=true` tracé dans le rapport; pas de retry dans le code | Non | credits_restants, articles_ecrits |
| Définitive (404/403, image morte, robots.txt bloquant, URL sans article) | Image FakeNewsNet morte, robots.txt refusant le téléchargement | Comptée et écartée, le run continue : `images_mortes`, `images_robots_bloquees`, `articles_sans_url`, `textes_scrapes_echoues` dans les rapports | Non | articles_ecrits, images_telechargees |
| Fichier illisible (JSON invalide) | Raw corrompu à la lecture transform | Erreur tracée dans `fichiers_lus[].erreur` du rapport, fichier laissé en attente et repris au run suivant | Repris à chaque run → risque de blocage permanent, couvert par l'alerte 6 (rouge à 72 h) | Fichiers en attente |
| Configuration (clé API absente/invalide, Variable `active_sources` mal formée) | Clé NewsData expirée | Échec de la tâche → retries Airflow puis échec du run → alerte 1 ; correction manuelle requise (`.env` / UI Airflow), un retry n'y changera rien | Retries Airflow puis arrêt | Taux de succès des runs, articles de la source |
| Base injoignable | PostgreSQL injoignable, plus de rapports produits | Load trace l'erreur « connexion » et interrompt (`break`) ; healthchecks Docker avec `restart: always` ; l'absence de nouveau rapport alors que des runs ont eu lieu est détectée au contrôle quotidien | Oui, nouvelle tentative Airflow (max 3), puis échec du run → alerte 1 | Tous |

## 5. Fréquences de vérification

| Contrôle | Type | Fréquence | Responsable | Outil / configuration |
|---|---|---|---|---|
| Retry des tâches en échec | Automatique | À chaque échec | Airflow | `default_args` (`retries`, `retry_delay`) des DAGs |
| Healthchecks conteneurs (postgres, apiserver, scheduler, dag-processor, dashboard) | Automatique | Toutes les 10–30 s (`restart: always`, ou `unless-stopped` pour le dashboard) | Docker | `docker-compose.yaml` |
| Production des rapports de run JSON | Automatique | À chaque run de chaque pipeline | Pipelines | `ressources/data/**/rapport_run_*.json` |
| Extraction des sources | Automatique | Quotidien, 7 h UTC | Airflow | `dags/extract_*.py` (`0 7 * * *`) |
| Contrôle des seuils (section 3) sur les rapports du jour | Humain | Quotidien | Exploitant | Dashboard + UI Airflow |
| Coup d'œil aux runs de la veille | Humain | Quotidien | Exploitant | UI Airflow pour l'état des runs + dashboard pour les KPI |
| Revue des alertes, fichiers en attente, crédits API, images mortes | Humain | Hebdomadaire | Exploitant | Rapports de run + vue « historique » du dashboard |
| Revue des seuils (toujours pertinents au vu des mesures du mois ?) | Humain | Mensuelle | Exploitant + référent projet | Ce document, section 3 |

## 6. Logs et traçabilité

- **Logs Airflow** : `logs/dag_id=<dag>/run_id=<run>/task_id=<task>/attempt=<n>.log`
  (volume `./logs:/opt/airflow/logs` du docker-compose).
- **Logs applicatifs** : le pipeline transform écrit `run_<run_ts>.log` dans
  `ressources/data/transform/`; le pipeline extract  écrit `run_<run_ts>.log` dans
  `ressources/data/raw/` et load logue via `setup_logging`
  (`src/extract/commun/logs.py`), capturé dans les logs de tâche Airflow.
- **Rapports de run** : extract → `ressources/data/raw/<source>/rapport_run_*.json`;
  transform → `ressources/data/transform/rapport_run_<run_ts>.json`; load → `ressources/data/load/rapport_run_<run_ts>.json`.
  Tous agrégés automatiquement par le dashboard.
- **Rétention** : non définie à ce jour. Proposition à valider : logs Airflow 30 jours,
  rapports de run conservés sans limite (quelques Ko chacun), fichiers `.processed` archivables
  après 90 jours.

## 7. Procédure d'intervention par alerte

| Alerte | Canal de notification | Action immédiate | Action de fond |
|---|---|---|---|
| 1 — Échec de run | **Actuel** : constat manuel dans l'UI Airflow. **Cible** : e-mail/Slack via `on_failure_callback` | Ouvrir le log du dernier attempt (`logs/dag_id=<dag>/.../attempt=N.log`), identifier l'étape en erreur | Erreurs temporaires répétées : augmenter `retry_delay` ou désactiver la source via `active_sources` ; erreur de config : corriger `.env` / Variable puis relancer le run |
| 2 — Source muette | Idem | Lire le rapport de run de la source (`raw/<source>/rapport_run_*.json`) : champs `erreurs`, `articles_ecrits` | Tester la source; si hors service durable, désactiver via `active_sources` |
| 3 — Quota NewsData | Idem | Vérifier credits_restants / quota_atteint dans le dernier rapport newsdata | Réduire max_articles ou décaler le schedule ; surveiller la consommation |
| 4 / 5 — Dégradation qualité | Idem | Consulter la vue « historique » du dashboard pour identifier la source dégradée | FakeNewsNet : dégradation lente attendue (dataset < 2020) tant que < 50 % d'images mortes; au-delà, évaluer une source de remplacement |
| 6 — Fichiers en attente | Idem | Lister les fichiers non `.processed` dans `raw/` et `transform/` ; lire `fichiers_lus[].erreur` du dernier rapport transform | JSON invalide répété : investiguer le fichier, le corriger ou l'archiver manuellement; sinon vérifier que transform/load se sont bien déclenchés (assets) |
| 7 — Base injoignable | Idem | `docker compose ps`, healthcheck postgres, `docker compose logs postgres`; redémarrer le service | Vérifier que les runs suivants reprennent |
| 8 — Doublons au load | Idem | Vérifier si un `--replay` ou un re-jeu manuel a eu lieu (rapports transform/load) | Si non : rechercher la cause en amont (mêmes articles extraits plusieurs fois) |
| 9 — Dashboard indisponible | Idem | `docker compose ps dashboard`, `docker compose logs dashboard`, puis `docker compose up -d dashboard`; vérifier `http://localhost:8501/healthz` | Si récurrent : vérifier le volume `ressources/data` et la présence des rapports; en attendant le rétablissement, repli sur la lecture directe des `rapport_run_*.json` et de l'UI Airflow |


## 8. Canal d'alerte : actuel vs cible

- **Actuel** : aucune notification automatique — pas de SMTP ni de Slack configuré. Supervision manuelle via l'UI Airflow et le dashboard Streamlit. Les healthchecks Docker redémarrent les conteneurs mais n'alertent personne.
- **Cible** :
    1. callbacks Airflow `on_failure_callback` / `on_retry_callback` vers e-mail ou Slack pour les échecs de runs.
    2. un contrôle quotidien automatisé des seuils de la section 3 (script lisant les `rapport_run_*.json`, ou DAG Airflow de contrôle).
    3. une alerte spécifique « mesure impossible » si aucun nouveau rapport n'apparaît alors que des runs ont eu lieu.


