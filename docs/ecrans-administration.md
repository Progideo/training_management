# Écrans d'administration : menus et options (lots 1 et 2)

Revue ergonomique du 8 décembre 2026 : les menus suivent le cycle de vie d'une
formation, au standard des applications Odoo. Décisions du même jour.

## Menus de l'application Formations

| Menu | Contenu |
| --- | --- |
| Tableau de bord | Ancienne « Vue d'ensemble » |
| Catalogue | Formations, versions de programme, parcours, examens blancs (privés et partagés), diagnostics d'orientation, ressources et affectations interactives |
| Commercial | Versions intra client, lots de places, habilitations du portail entreprise, propositions de participants, documents client autorisés |
| Planification | Sessions (anciennes « Formations organisées »), agenda des séances, inscriptions |
| Suivi | Évaluations affectées, parcours suivis, campagnes de satisfaction, dossiers de clôture, tutorat, mise en pratique, activités interactives |
| Qualité | Réclamations, actions d'amélioration, contrôles PDF, intervenants et veille, avis et cas clients |
| Configuration | Paramètres, référentiels, modèles d'évaluation et de questionnaires ; sous-menu Technique (historique des exports) |

Le libellé français de l'objet `training.delivery` devient « Session » ; les
séances (`training.session`) gardent leur nom. Avec Training Management,
l'application « Catalogue de formations » est masquée : une seule fiche de
formation, celle du catalogue, complétée du bouton « Versions de programme ».

## Options (Configuration › Paramètres)

- **Tutorat** : le groupe technique `group_training_tutoring`, impliqué par le
  coordinateur, affiche les menus du tutorat. Actif sur une nouvelle base et
  conservé à la mise à jour ; le décocher masque les menus sans toucher aux données.

## Apprentissage autonome (dépôt eLearning)

Menus regroupés en Contenus, Apprenants, Suivi et Configuration (sous-menu
Technique pour les journaux de notifications). L'application eLearning standard
est réservée à l'administrateur technique.

## Mise à jour

Les migrations rechargent les traductions françaises des seuls enregistrements
renommés (menus, actions, libellés, vues concernées) : aucune option
`--i18n-overwrite` n'est nécessaire.

## Recette courte

1. Mettre à jour les modules ; vérifier les menus en français ci-dessus.
2. Ouvrir Planification › Sessions : dates, responsable et état en couleur.
3. Ouvrir une formation depuis Catalogue : fiche du catalogue et bouton Versions de programme.
4. Paramètres › Formations : décocher Tutorat, enregistrer ; les menus du tutorat disparaissent pour un coordinateur.
5. Ouvrir une séance dont le formateur a un justificatif manquant : l'alerte occupe toute la largeur.
