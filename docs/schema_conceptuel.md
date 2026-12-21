# Schéma conceptuel du dataset

Modèle conceptuel des données transformées par le pipeline `src/transform/`.

## 1. Entités et relations

```mermaid
erDiagram
    ARTICLE ||--o| IMAGE : "illustre (0..1)"
    ARTICLE }o--|| SOURCE : "publié par"

    ARTICLE {
        string id "PK - identifiant déterministe, unique"
        string texte "contenu nettoyé (titre + corps)"
        datetime date_publication "date de publication"
        string langue "ISO 639-1 (en, fr)"
        string url_originale "URL de l'article"
        string label_verdict "verdict brut (fake/real/verdict texte)"
        datetime date_collecte "date de collecte par le pipeline"
        int nb_mots "feature"
        int nb_caracteres "feature"
        bool has_image "l'article référence une image"
        bool image_telechargee "image présente localement"
        string type_source "fakenewsnet / factchecker / presse"
        int label_binaire "cible classification : 1=fake, 0=real, null=indéterminé"
        int annee_publication "feature temporelle"
        int mois_publication "feature temporelle"
        string source_fichier "traçabilité (fichier raw d'origine)"
    }

    IMAGE {
        string url_image "URL de l'image"
        string statut_image "accessible_telechargee / accessible_non_telechargee / morte"
        string chemin_image "chemin relatif du fichier local (null si non téléchargée)"
    }

    SOURCE {
        string domaine "domaine de la source (ex. snopes.com)"
        string type_source "fakenewsnet / factchecker / presse"
    }
```

## 2. Dictionnaire des champs

### Champs du schéma cible (issus de l'extraction, rapport d'exploration section 4)

| Champ | Type métier | Obligatoire | Rôle dans le cas d'usage | Description |
|---|---|---|---|---|
| **id** | Identifiant (string) | oui | Clé métier, anti-doublon | Identifiant déterministe (préfixé par source, ou hash SHA-256 de l'URL) |
| **texte** | Texte | oui | Entrée NLP | Contenu de l'article (titre + corps), nettoyé par le pipeline de transformation (NFKC, entités HTML, espaces) |
| **url_image** | URL (string) | non | Entrée multimodale | URL de l'image d'illustration de l'article |
| **statut_image** | Énumération | non | Métadonnée multimodale | `accessible_telechargee` / `accessible_non_telechargee` / `morte` — état de l'URL image au moment de la collecte |
| **chemin_image** | Chemin (string) | non | Entrée multimodale | Chemin relatif vers l'image téléchargée localement ; `null` si non téléchargée |
| **date_publication** | Date-heure UTC | oui | Métadonnée temporelle | Date de publication de l'article |
| **source** | Domaine (string) | oui | Métadonnée | Domaine de la source (ex. `snopes.com`, `addictinginfo.org`) |
| **langue** | Code ISO 639-1 | oui | Métadonnée | Langue de l'article (`en`, `fr`) |
| **url_originale** | URL (string) | oui | Traçabilité | URL de l'article original |
| **label_verdict** | Énumération / texte | non | Cible (brute) | Verdict de fact-checking : `fake` / `real` (FakeNewsNet) ou verdict textuel brut (fact-checkers, ex. "Mostly False") |
| **date_collecte** | Date-heure UTC | oui | Traçabilité | Date de collecte par le pipeline d'extraction |

### Champs dérivés (générés par le pipeline de transformation)

| Champ | Type métier | Rôle dans le cas d'usage | Description |
|---|---|---|---|
| **nb_mots** | Entier | Feature | Nombre de mots du texte nettoyé |
| **nb_caracteres** | Entier | Feature | Nombre de caractères du texte nettoyé |
| **has_image** | Booléen | Feature multimodale | `true` si l'article référence une image (`url_image` non null) |
| **image_telechargee** | Booléen | Feature multimodale | `true` si l'image est téléchargée et disponible localement |
| **type_source** | Énumération | Feature (stratification) | `fakenewsnet` / `factchecker` / `presse` — catégorie métier de la source |
| **label_binaire** | Entier nullable | Cible classification | `1` si `fake`, `0` si `real`, `null` sinon (verdicts textuels non normalisés ici) |
| **annee_publication** | Entier nullable | Feature temporelle | Année extraite de `date_publication` |
| **mois_publication** | Entier nullable | Feature temporelle | Mois extrait de `date_publication` |
| **source_fichier** | Texte | Traçabilité | Nom du fichier JSON raw d'où provient l'article |

## 3. Relations et contraintes métier

| Contrainte | Description |
|---|---|
| **Unicité de id** | Un article n'apparaît qu'une fois dans le dataset (déduplication par le pipeline) |
| **texte** non vide | Un article sans texte après nettoyage est rejeté |
| Cohérence image | Si `statut_image = accessible_telechargee`, alors `chemin_image` est renseigné et le fichier existe ; si `url_image` est null, `statut_image` et `chemin_image` sont null |
| **label_binaire** | Vaut `null` quand `label_verdict` n'est ni `fake` ni `real` (ex. verdicts textuels des fact-checkers, ou presse sans label) |
| **date_publication / date_collecte** | Format ISO 8601 UTC (`...Z`) |

## 4. Alignement sur le cas d'usage IA

| Usage | Champs mobilisés |
|---|---|
| Classification binaire fake/real | Cible : `label_binaire` ; entrées : `texte`, `nb_mots`, `nb_caracteres`, `has_image`, `image_telechargee`, `type_source`, `annee_publication`, `mois_publication`, `langue` |
| NLP (texte seul) | Entrée : `texte` (nettoyé) ; features : `nb_mots`, `nb_caracteres`, `langue` |
| Multimodal (texte + image) | Entrées : `texte` + `chemin_image` (quand `image_telechargee = true`) |
| Filtrage / stratification | `type_source`, `source`, `langue`, `annee_publication` |
| Traçabilité / audit | `id`, `url_originale`, `source_fichier`, `date_collecte` |
