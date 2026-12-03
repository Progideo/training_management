# Page « Mes cours »

Décision du 28 novembre 2026 : l'espace formation devient une page dédiée,
séparée de « Mon compte ».

## Règles

- **« Mes cours »** (`/my/trainings`) regroupe, en lignes pleine largeur :
  « À faire maintenant », « Mes formations avec formateur », « J'anime »,
  « Mon entreprise », « Mes parcours » (une ligne par parcours vers sa page de suivi), et « Mes cours en ligne » fourni par un module autonome
  (eLearning) via le modèle commun `training.my.courses` du catalogue, sans
  dépendance à Training Management. Cinq lignes au plus par bloc ; « Toutes… » déplie ou
  renvoie à la liste complète. Lignes encadrées séparées par un espace,
  étiquettes à plat (En cours, À venir, Terminée, À régulariser).
- **Pages liées** (décision du 28 nov.) : plus de rubrique « Autres pages ».
  Les pages du participant (documents, examens, satisfaction, réclamations,
  publications, parcours, mise en pratique, tutorat) sont liées depuis chaque
  formation (`portal_training_more_links`) ; celles du formateur (évaluations
  à valider, accompagnements) depuis chaque séance (`portal_session_more_links`),
  avec le tableau de suivi de la formation. Un tuteur a le bloc « J'accompagne ». Un superviseur ou un responsable qualité a le bloc « Je supervise » : une ligne par formation qui lui est explicitement attribuée, vers son tableau de suivi, et rien d'autre.
- **« À faire maintenant »** : présences à signer (demi-journées commencées,
  sans déclaration), feuille d'émargement à signer (formateur, dès sa dernière demi-journée, séances des 30 derniers jours, vers la grille),
  évaluations ouvertes à remettre, évaluations remises à valider, plans de mise
  en pratique prévus. Chaque action renvoie à la page qui l'autorise. Un module
  ajoute ses actions en surchargeant `_courses_todo` du contrôleur participant.
- **Menu principal** : entrée « Mes cours » ajoutée une fois par site (installation
  ou migration 20.0.3.9.0), placée juste après l'entrée du catalogue, affichée seulement à une personne connectée ayant un
  cours (`training.portal.navigation._has_courses`).
- **Après connexion** : un utilisateur portail ayant un cours arrive sur « Mes cours » ;
  les autres gardent le comportement d'Odoo. Les utilisateurs internes vont au back-office.
- **« Mon compte »** reste la page standard d'Odoo. Les tuiles « Mes cours »,
  « Ma signature », « Alertes de nouvelles dates » et, avec la gamification,
  « Mes points et badges » y sont des `portal.entry`, affichées selon les compteurs natifs.

## Recette courte

1. Apprenant avec une séance passée non signée : `/my/trainings` montre la
   formation et « Signer » ; après signature, l'action passe au formateur.
2. Personne sans cours : pas d'entrée « Mes cours » au menu ; arrivée sur `/my`.
3. `/my` : tuiles formation présentes seulement pour les personnes concernées.

## Limites

- Un site créé après l'installation ne reçoit pas l'entrée de menu : l'ajouter
  dans l'éditeur (URL `/my/trainings`).
- Questionnaires de satisfaction et examens blancs : actions à raccorder par
  leurs modules ; cours eLearning : à fournir par `training_elearning`.

## Page d'une formation (`/my/trainings/<id>`)

Décisions du 28 novembre 2026 :

- Colonne principale : bandeau (état, programme, durée, dates, formateur,
  activités obligatoires faites, accès aux supports), prochaine séance,
  « À faire » de cette formation, agenda avec présences par demi-journée,
  supports sous l'agenda, activités. Colonne latérale : évaluations, aide
  privée, pages liées.
- Lien de classe virtuelle actif de 15 minutes avant le début à la fin de la
  séance ; avant, la page indique l'heure d'ouverture.
- Bouton « Ouvrir » commun à tous les contenus ; pas de lien de réservation
  de tutorat sur la page ; pas de notion d'activité « en séance » (le
  formateur décide en séance, sans échéance).
- **Activités modèles** : onglet « Activités » de la fiche formation
  (coordinateur). Recopiées une fois à la création de chaque nouvelle
  réalisation (nom, consignes, type lecture / remise / validation par le
  formateur, facultative, échéance, préalables), puis adaptables sur la
  réalisation. Ni les réalisations existantes ni un modèle modifié ensuite ne
  changent. Le PDF lié et le seuil d'évaluation se règlent sur la réalisation.

## Formations terminées

Une inscription reste dans « Mes cours » quand son accès a été ouvert puis que la
formation est clôturée, l'inscription clôturée ou la période d'accès échue. Elle
porte l'étiquette « Terminée », se place après les formations actives, de la plus
récente à la plus ancienne, et son bouton s'intitule « Consulter ».

Sa page est en lecture seule : synthèse, présences par demi-journée, état des
évaluations sans lien, et documents de fin de formation que la politique des
documents autorise. Supports, activités, aide privée, actions à faire et liens
d'émargement n'y figurent plus. Une inscription annulée, remplacée, suspendue ou
révoquée n'est pas reprise et sa page reste introuvable.
