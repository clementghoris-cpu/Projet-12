# Pipeline de transformation
## lecture -> traitement -> export
### Lecture
Le script charge les 'articles_*.json' en attente du dossier 'ressources/data/raw/' (et de ses sous-dossiers). Les fichiers déjà traités portent le suffixe '.processed' et sont ignorés ; l'option `--replay` les relit (suffixe ignoré pour la traçabilité) afin de rejouer l'historique, par exemple après une correction de code.  

### Marquage des raw traités
Après un export réussi, chaque fichier raw lu est renommé en 'articles_<run_ts>.json.processed' pour ne pas être relu à la run suivante (le renommage est tracé dans le rapport de run via le champ 'processed_as'). Un fichier illisible (JSON invalide) reste en attente pour investigation. Si aucun fichier lisible n'est en attente, la run se termine sans export.

### Traitement
#### Nettoyage du texte
Normalisation destinée au NLP : 
- Format unicode 
- Suppression des caractères de contrôle (caractères non imprimables du standard Unicode qui peuvent aparaître dans du texte scrapé).
- Normalisation des quotes / tirets
- Suppression des espaces multiples
- Troncature optionnelle si un nombre maximum de caractères a été défini en paramètre d'entrée du script

#### Validation image
Vérification de la cohérence des trois champs image (url_image, statut_image, chemin_image) :
- url_image null -> statut_image et chemin_image doivent être null
- statut_image == 'accessible_telechargee' -> chemin_image non null et fichier existant sous 'raw_dir/<chemin_image>
- statut_image renseigné -> url_image doit être renseigné

#### Génération de features
Ajotue pour chaque article des champs exploitables pour la classification :
- nb_mots, nb_caracteres : Nombre de mots/caractères dans le texte nettoye
- has_image : l'article reference une image (url_image non null)
- image_telechargee : l'image a ete telechargee et est presente sur disque
- type_source : categorie metier (fakenewsnet / factchecker / presse)
- label_binaire : 1 si label_verdict == 'fake', 0 si 'real', None sinon
- annee_publication, mois_publication : extraits de date_publication

#### Contrôle qualité
Vérifie les champs obligatoires du schéma et la cohérence des formats

#### Vérification de la duplicité
Vérifie qu'il n'y a pas plusieurs fois le même article (via l'id).