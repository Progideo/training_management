# Écrans d'administration : menus, fiches et tableau de bord (lots 1 à 5)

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

## Fiche d'une session (lot 3)

- En-tête : un seul bouton principal par état (Confirmer, Démarrer, Marquer comme
  réalisée, Clôturer), plus « Envoyer les convocations ». Modifier les dates,
  Confirmer avec dérogation, Annuler la session et Lancer un défi sont dans le
  menu Actions (actions serveur liées au formulaire, réservées au coordinateur).
- Boutons intelligents : Inscriptions (occupées / capacité), Séances, Présences,
  Évaluations, Satisfaction, Clôture, Réclamations, Engagement ; chacun ouvre les
  enregistrements de la session, selon les droits de l'utilisateur.
- Deux colonnes (programme, type, modalité, responsable / dates en un seul
  sélecteur, fuseau, places) et sept onglets dans l'ordre du travail :
  Participants, Planification, Préparation, Contenus, Évaluation et qualité,
  Commercial et accès, Historique.
- Vues liste, kanban (par état) et calendrier des sessions.
- Les séances restent en lecture seule dans la fiche (bouton « Modifier la
  séance » par ligne) : leur saisie en date et heure standard relève du lot 6.

## Tableau de bord (lot 4)

Le menu Tableau de bord affiche des cartes « à traiter » (`training.work.queue`),
chacune avec son compteur et la phase concernée : demandes d'inscription,
réservations expirées, sessions sous le seuil, séances sans formateur, accès à
ouvrir, présences à contrôler, évaluations à valider, dossiers de clôture ouverts,
campagnes à clôturer, réclamations et actions d'amélioration en retard. Une carte
n'est visible que des rôles concernés ; son compteur ne compte que les
enregistrements lisibles par l'utilisateur. L'ancien « Tableau de suivi » est dans
Suivi.

## Fiches secondaires (lot 5)

- Inscription : participant en titre, bandeau « Prochaine étape » (prérequis,
  confirmation, autorisation commerciale, compte, ouverture de l'accès), boutons
  Présences, Évaluations et Dossier de clôture, deux colonnes, onglets Préparation
  individuelle et Activités et accompagnement.
- Réclamation et action d'amélioration : deux colonnes (origine / suivi),
  échéance en jours restants, ruban « En retard », textes longs dans des onglets
  (Demande, Traitement ; Origine et décision, Mise en œuvre, Efficacité). Les
  exports de synthèse et la réouverture passent dans le menu Actions. Ces
  dossiers restent sans fil de messages : leur historique privé est volontaire.
- Dossier de clôture : inscription en titre, deux colonnes ; réaffectation et
  exports dans le menu Actions.
- Campagne de satisfaction : période ouverture–échéance en un seul sélecteur.
- Version de programme : boutons Sessions et Supports PDF privés ; « Créer un
  examen blanc » dans le menu Actions.
- Présences : état en couleur, minutes sans décimales.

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
6. Ouvrir une session : boutons intelligents, onglets et menu Actions (Modifier les dates, Annuler).
7. Tableau de bord : les compteurs correspondent aux listes ouvertes ; un utilisateur interne sans rôle ne voit aucune carte.
8. Ouvrir une inscription demandée : le bandeau indique « Validez les prérequis » ; ouvrir une réclamation : onglets Demande et Traitement, menu Actions.
