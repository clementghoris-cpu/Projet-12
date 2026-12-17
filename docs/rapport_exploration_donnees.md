# Rapport d'exploration des données
## 1. Contexte et objectifs
Dans le monde ultra connecté actuel, l'information et également la désinformation se propagent très rapidement sous forme multimodale (texte, image, vidéo). La société CheckItAI qui conçoit des solutions d'intelligence artificielle pour lutter contre les fake news souhaite enrichir son moteur d'analyse en créant un pipeline d'acquisition de données multimodales.  

La mission consiste donc à créer un système d'extraction automatisée permettant de récupérer des publications incluant à la fois du texte et des images, à partir d'une ou plusieurs sources accessibles (API, site web, ...).


## 2. Définitions et typologie de la désinformation multimodale
### 2.1 Distinctions fondamentales
Avant de qualifier les sources de données, il est important de différencier la désinformation, la mésinformation et les opinions controversées qui sont 3 notions souvent confondues dans le langage courant mais qui nécessitent des traitements différents :  
- La désinformation qui désigne un contenu objectivement faux, diffusé dans l'intention de tromper 
- La mésinformation qui correspond à la diffusion d'une information fausse sans l'intention de nuire (erreur, maladresse). Bien que l'intention soit différente de celle de la désinformation, le contenu est factuellement faux ou partialement faux et doit être traité comme tel
- Les opinions controversées qui sont des jugements subjectifs qui peuvent heurter ou diviser mais qui relèvent de la liberté d'expression. Elles ne sont ni vraies ni fausses au sens factuel et ne doivent donc pas être labellisées comme telles.

Cette distinction a une implication directe sur la constitution du dataset : seuls des verdicts factuels objectifs, émis par des professionnels du fact-checking sur des affirmations vérifiables, sont labellisables. Aucun jugement de valeur, aucune évaluation de biais éditorial ou d'angle de traitement ne peut servir de label. 

### 2.2 Cas typiques identifiés

| Cas | Modalités | Type de manipulation | Démenti / source | Signal |
| --- | --- | --- | --- | --- |
| Photo présentée comme montrant la ville de Chabahar (Iran) après des frappes, partagée par Trump sur Truth Social, 8 juil. 2026 | texte + image | Image hors contexte : photo retouchée et recyclée, prise à Téhéran plus d'un an auparavant| https://factuel.afp.com/doc.afp.com.C29X7NQ | reverse image search, métadonnées, incohérence date/lieu |
| Photo censée montrer l'auteur présumé de l'attentat de Cracovie avec un écusson ukrainien, sur X et Telegram, nov. 2026 | texte + image |Image générée par IA : scène entière synthétique, incohérences visuelles | https://factuel.afp.com/doc.afp.com.D7CX49E | vérification du compte d'origine, artefacts de génération dans le screenshot, absence de la publication sur le profil réel |
| Photo d'un « couple d'octogénaires dépouillés » lors des manifestations du 17 oct. 2026, virale sur X et Facebook | texte + image | Image générée/modifiée par IA sur la base d'une rumeur non vérifiée : photo d'événement qui n'a pas eu lieu | https://factuel.afp.com/doc.afp.com.D3QZ9NQ | contradiction avec les sources officielles (parquet), artefacts IA, absence de clichés d'agence de la scène |

### 2.3 Familles typologiques
- Image hors contexte
- Contenu généré par IA (deepfakes, images synthétiques)
- Faux documents (screenshots trafiqués ou générés par IA)
- Manipulation basique d'image (photo retouchée)
- Légende mensongère sur contenu authentique
- Autres : vidéos (vidéo tronquée, deepfake vidéo, ...)

## 3. Sources qualifiées
### 3.1 Grille de qualification
Chaque source est évaluée selon les critères cités ci-dessous :

| Critère | Question posée |
| --- | --- |
| Modalités | Texte seul, texte + image |
| Format | API, RSS, JSON, CSV |
| Langue | Couverture linguistique |
| Labels | Existence, nature (vrai / faux / nuancé), fiabilité |
| Mise à jour | Flux continu, données statiques |
| Champs disponibles | texte, image, date, URL, domaine, auteur, ... |
| Droits d'usage | CGU, rate limit |
| Méthode d'extraction | API REST, feedparser, Scrapy, téléchargement |

### 3.2 Types de sources
#### 3.2.1 Dataset académique (FakeNewsNet)
- **Source** : https://www.kaggle.com/datasets/mdepak/fakenewsnet/data
- **Principe** : La version Kaggle de FakeNewsNet fournit quatre fichiers CSV (deux catégories, gossip et politifact, chacune déclinée en un fichier fake et un fichier real). Le texte de l'article et le label (déterminé par le fichier d'origine, fake ou real) sont inclus dans le CSV, ainsi que l'url de l'image principale. Le script vérifie l'accessibilité de l'image et la télécharge uniquement si le *robots.txt* du site hébergeur l'autorise. Les images conservées ne peuvent pas être redistribuées (CGU des sites d'origine)
- **Modalités** : texte + image
- **Format** : CSV
- **Langue** : Anglais
- **Labels** : Oui; Fake / Real
- **Mise à jour** : Données statiques
- **Champs disponibles** : id, title, text, url, top_img, authors, source, publish_date, movies, images, canonical_link, meta_data
- **Droits d'usage** : (Date consultation CGU : 15/12/26) Dataset Kaggle, licence de recherche, citation requise. Les médias sont hébergés par des sites tiers -> droits vérifiés par domaine via robots.txt 
- **Méthode d'extraction** : Téléchargement des fichiers sources (CSV). Lecture avec pandas, puis téléchargement des images référencées avec contrôle *robots.txt*
- **Limites** : Dataset daté, dernière mise à jour en 2020 - risque d'articles obsolètes. URL d'images partiellement mortes -> taux de récupération partiel, à suivre en KPI.

#### 3.2.2 Fact-checkers (multiples sources via Google Fact Check Tools API)
- **Source** : https://developers.google.com/fact-check/tools/api?hl=fr
- **Principe** : l'API indexe les ClaimReview (schéma schema.org), le balisage standardisé que les fact-checkers professionnels (AFP Factuel, PolitiFact, Snopes, ...) publient sur chacun de leurs articles. 
- **Modalités** : texte (claim, verdict, métadonnées), pas d'image
- **Format** : réponse JSON retournée par l'API
- **Langue** : Anglais, Français (filtrable)
- **Labels** : Oui; hétérogène selon les éditeurs ("Faux", "Mostly False", ...)
- **Mise à jour** : Flux continu
- **Champs disponibles** : text, claiment, claimDate, claimReview (publisher, url, title, reviewDate, textualRating,  languageCode)
- **Droits d'usage** : (Date consultation CGU : 15/12/26) API Google gratuite avec clé Google Cloud, usage soumis au CGU de l'API (user agent identifiable, interdiction de contourner le rate limit imposé par Google, ne pas imposer le dataset comme un service de fact-checking tiers, Google peut monitorer l'usage et suspendre l'accès sans préavis en cas de violation)
- **Méthode d'extraction** : API REST, mapping des champs vers le schéma cible
- **Limites** : Limité explicitement à deux sources (Snopes pour l'anglais et AFP Factuel pour le français). Pas d'url d'image dans les résultats. verdicts textuels nécessitant une normalisation

#### 3.2.3 Presse établie
##### 3.2.3.1 NewsData.io (filtré sur les sources BBC)
- **Source** : https://newsdata.io/documentation
- **Principe** : NewsData.io agrège les articles de milliers de sources mondiales et les expose via une API REST. Le script interroge l'API avec un filtre sur les sources BBC et reçoit la liste d'articles
- **Modalités** : texte + image
- **Format** : réponse JSON retournée par l'API
- **Langue** : Anglais
- **Labels** : Non
- **Mise à jour** : Flux continu
- **Champs disponibles** :  id, title, meta_description, content, url, published_at, fetched_at, datatype, language, country, category, keyword, creator, duplicate, media (image_url, video_url), source, ai
- **Droits d'usage** : (Date consultation CGU : 15/12/26) Projet académique autorisé, diffusion du dataset interdit. NewsData s'engage à respecter les restrictions de crawl (robots.txt, sites protégés), obligation d'afficher "Powered by NewsData.io API" avec un lien url à côté de toute implémentation ou affichage des données.
- **Méthode d'extraction** : API REST, mapping des champs vers le schéma cible
- **Limites** : quota gratuit limité à 200 crédits par jour (1 - 10 articles par crédit). Historique de maximum 48 heures, données différées de 12 heures

##### 3.2.3.2 Flux RSS Silicon.fr (actualité tech)
- **Source** : http://www.silicon.fr/feed
- **Principe** : Silicon.fr est un média en ligne français dédié aux actualités tech et numériques. Le script parse le flux de la rubrique Monde avec feedparser et récupère chaque item. Le RSS étant un canal officiel prévu par l'éditeur, aucune question de scraping ne se pose.
- **Modalités** : texte + image
- **Format** : réponse JSON retournée par l'API
- **Langue** : Français
- **Labels** : Non
- **Mise à jour** : Flux continu
- **Champs disponibles** : author, author_detail, authors, comments, content, guidislink, id, link, links, published, published_parsed, slash_comments, summary, summary_detail, tags, title, title_detail, wfw_commentrss
- **Droits d'usage** : (Date consultation CGU : 15/12/26)
    - Consultation et usage des informations pour les besoins personnels ET/OU professionnels, sous réserve de ne pas concurrencer l'éditeur ni porter atteinte à ses droits. 
    - Aucune mention d'interdiction de collecte, de stockage, ou d'entraînement de modèles. 
    - Déclinaison de responsabilité sur l'exactitude
    - CGU modifiables à tout moment
- **Méthode d'extraction** : feedparser, mapping des champs vers le schéma cible
- **Limites** : RSS limité aux ~20-50 dernières entrées par requête; couverture thématique restreinte à la tech/numérique 

## 4. Schéma de données cible
| Champ | Type | Obligatoire | Dataset académique (FakeNewsNet) | Fact-checkers (Snopes, AFP Factuel) | Presse (BBC, Silicon.fr) | Description|
| --- | --- | --- | --- | --- | --- | --- |
| id | string | oui | oui | oui | oui | Identifiant déterministe pour éviter les doublons si on relance la run dans le même jour |
| texte | string | oui | oui | oui | oui | Contenu de l'article (texte) |
| url_image | string | non | oui | non | oui | Lien url vers l'image accompagnant l'article |
| statut_image | enum | non | oui | non | oui | accessible_telechargee / accessible_non_telechargee / morte |
| chemin_image | string | non | oui | non | oui | Chemin vers l'image téléchargée |
| date_publication | datetime | oui | oui | oui | oui | Date de publication de l'article |
| source  | string | oui  | oui | oui | oui | Source de l'article |
| langue | ISO 639-1 | oui | oui | oui | oui | Langue de l'article (en, fr) |
| url_originale | string | oui | oui | oui | oui | Lien url de l'article |
| label_verdict | enum | non | oui | oui | non | Label fakenews ou réel |
| date_collecte | datetime | oui | oui | oui | oui | Date à laquelle l'agent a récupéré l'article |

- **Identifiant déterministe** : Pour chaque article, on génère un identifiant déterministe pour éviter les doublons si le script récupère deux fois le même article. deux options :
        - l'ID natif de la source, péfixé : 
            <code>
                id = f"fakenewsnet:{article_id}"      # id du CSV Kaggle
                id = f"newsdata:{response['articleId']}"  # NewsData.io fournit un article_id
            </code>
        - un hash déterministe quand la source n'a pas d'ID :
            <code>
                import hashlib
                id = "silicon:" + hashlib.sha256(url_originale.encode()).hexdigest()[:16]
            </code>
- **Format de stockage recommandé** : JSON horodaté (raw/); images téléchargées dans un stockage organisé par {source}/{date}/{id}, format d'origine conservé (pas de conversion ni de compression), reliées à la base par chemin_image.
- **Stratégie pour les images** : url_image toujours stockée; test d'accessibilité (requête HEAD) alimentant statut_image; téléchargement uniquement si le *robots.txt* du domaine d'origine l'autorise -> chemin_image rempli en cas de succès, null sinon.
- **Limite d'usage des images** : Les images téléchargées sont conservées pour un usage strictement privé et ne peuvent pas être redistribuées : les CGU des sites d'origine en interdisent la reproduction et la diffusion.

## 5. Conclusion
Nous avons au total 5 sources d'informations différentes (EN et FR) réparties en 3 catégories :
- Le dataset académique FakeNewsNet contenant des informations multimodales (texte + image) + des labels pouvant servir au futur entraînement du modèle. Cependant, les articles sont datés (avant 2020).
- Les fact-checkers contenant uniquement du texte + des labels ClaimReview nécessitant une normalisation. Les articles sont cependant récents.
- La presse contenant des informations multimodales (texte + image) mais ne contenant pas de labels. Elle apportera du contenu pour la prédiction du modèle.

Différents types de sources qui nécessiteront pour chacun une méthode d'extraction appropriée. Les données extraites devront suivre un schéma de données commun nécessaire pour la suite du projet.

Le scraping web a volontairement été évité car souvent interdit dans les conditions générales d'utilisation des sites web et jugé "trop fragile" dans sa méthode de fonctionnement. Un simple changement dans les balises HTML du site peut rendre le script inutilisable.
