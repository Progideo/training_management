# Écrans de l'espace personnel — décisions de fonctionnement

Décisions du 3 décembre 2026, prises en validant les maquettes de l'espace
personnel (passation, corrigé, évaluation de la formation, émargement, grille).
Elles complètent [S06](s06-mock-exams.md), [S07](s07-attendance.md),
[tableau et signatures](s07-attendance-signatures.md) et [S09.2](s092-feedback.md),
et prévalent sur ces pages en cas d'écart.

## Examens blancs

- **Points partiels, au choix par question** : case « Points partiels » de la
  question (QCM, appariement, remise en ordre). Décochée par défaut : tout ou rien.
- **Règle QCM** : points × (bonnes cases cochées − mauvaises cases cochées)
  ÷ nombre de bonnes réponses, plancher à zéro. Appariement et ordre : points ×
  lignes justes ÷ nombre de lignes, sans pénalité. Le score est arrondi à
  l'affichage seulement ; le seuil s'applique au score exact.
- La consigne de chaque question indique la règle : « tout ou rien » ou
  « points partiels ».
- Passation : bandeau, temps restant (alerte à 5 minutes ou moins), palette des
  questions, puis « Terminer l'examen » ouvre un récapitulatif (répondues, sans
  réponse, marquées) avant « Remettre mes réponses ».
- Corrigé dans la même charte : score et seuil, « À revoir » par thème,
  correction question par question (réponses données, attendues, explication).
  Sur téléphone, « Repasser l'examen blanc » est placé juste sous le score.

## Évaluation de la formation

- Une question à choix unique dont les choix sont des nombres (2 à 11 choix,
  par exemple 1 à 5 ou 0 à 10) s'affiche comme une échelle de notation.
- Les libellés des deux extrémités se saisissent dans le groupe « Échelle de
  notation » de la question (questionnaire de retours uniquement).
- La page s'ouvre au début de la dernière demi-journée de la formation, comme
  le bouton de la page de la formation. Avant, elle indique la date d'ouverture.
- Après envoi, les réponses restent lisibles en lecture seule.

## Présences

### Émargement du participant (« Signer ma présence »)

- Le participant signe **dès le début de la demi-journée**, et après sans
  limite s'il a oublié (avant clôture, accès valides).
- Il trace une **nouvelle signature à chaque émargement** dans le cadre affiché ;
  la signature enregistrée n'est jamais réutilisée. Sans tracé, l'envoi est refusé.
- La liste de ses demi-journées montre sa propre signature pour celles déclarées
  présentes (même non confirmées), « Absent » ou « À signer » pour les autres.
  Rien n'y est dit de la confirmation par le formateur.

### Grille commune

- Une seule grille « Présences par demi-journée » pour le formateur, le
  superviseur et le représentant de l'entreprise, selon les droits de chacun :
  le formateur signe ses séances, le superviseur et l'entreprise lisent.
- Le représentant voit les participants de ses lots, **signatures comprises**.
- Tous les jours travaillés sont affichés côte à côte (une formation dure au plus
  5 à 6 jours) : pas de filtre semaine, pas de vue « Toute la formation », pas
  de colonne Total.
- Chaque cellule signée montre la signature et « ✓ Confirmée » ou « À confirmer ».
  Une présence saisie depuis le papier porte « Présent · papier ».
- **Une seule grille** (décision du 4 décembre 2026) : l'ancienne page de
  présences par séance est supprimée et son adresse redirige vers la grille.
  Une case s'ouvre sur son historique ; le formateur y invalide une case signée
  (motif obligatoire) ou note absente une case non signée. Superviseur et
  entreprise lisent l'historique, sans action.
- Le **mode d'émargement** (électronique, papier, mixte) se règle **sur la
  formation** ; toutes ses séances le suivent. Il ne change plus une fois des
  présences enregistrées.
- Case sans signature : « Non signée » en émargement électronique, réglée par le
  formateur ; « Sur feuille papier » en mixte, réglée par la saisie papier.

### Signature du formateur

- Le formateur ne confirme plus cellule par cellule : il **signe la feuille
  d'émargement une fois**, avec une signature nouvelle, à partir du début de la
  dernière demi-journée qu'il anime, sans date limite.
- Cette signature confirme toutes les déclarations de ses séances. En émargement
  électronique, les demi-journées terminées et « Non signées » sont listées,
  cochées « absent » par défaut ; une case décochée reste « Non signée » et peut
  encore être signée. En mixte, cette liste n'apparaît pas.
- Dans « Mes cours » et dans « À faire » de la formation, l'action « Signer la
  feuille d'émargement » apparaît à partir de ce moment et ouvre la grille.
- Vues formateur et superviseur : l'agenda n'a plus de lien par séance ; un
  bouton « Grille de présence » ouvre la grille.
- La page « Ma signature » et sa tuile sont retirées : on signe à nouveau à
  chaque fois.

### Papier et mixte

- Papier : la feuille signée est saisie **une seule fois, après la formation**,
  par le formateur ou le superviseur : scan obligatoire (10 Mo au plus) et case
  « présent » par personne et demi-journée. Pas de signature du formateur ou du
  superviseur : les signatures sont sur le papier.
- Mixte : chacun peut signer en ligne ; ensuite, la même saisie papier marque
  présents ceux qui n'ont pas signé en ligne. Les demi-journées déjà signées en
  ligne ne sont pas modifiées.
- L'import d'une pièce par le coordinateur dans le back-office reste disponible.

## Activités du cours en ligne (décisions du 4 décembre 2026)

Pages fournies par le module eLearning (`training_elearning`), sauf le lecteur
interactif, commun aux deux dépôts (`training_interactive`).

- **Lecture, PDF, vidéo** : bandeau du cours (fil d'Ariane jusqu'au chapitre, type,
  Obligatoire / Facultatif, état, « Chapitre X sur Y · activité k sur n · durée »),
  activités du chapitre à gauche, encadré de fin, activité précédente et suivante.
  En fin de chapitre, la suivante est la première activité du chapitre d'après,
  grisée tant qu'il est fermé. Sur téléphone, barre fixe ← / J'ai terminé / →.
- Déclarer une activité terminée laisse la personne sur l'activité, avec un
  message et le bouton « Activité suivante ».
- **PDF** : affiché dans la page avec le lecteur PDF.js d'Odoo, servi par la même
  route privée ; liens « Ouvrir dans un nouvel onglet » et « Télécharger le PDF ».
- **Vidéo** : obligatoire, « J'ai terminé cette vidéo » ; facultative, « Marquer
  comme vue ». « Pourquoi la regarder » reprend la description de l'activité.
- **Activité interactive** : objectif et seuil, meilleur score comparé au seuil,
  « Reprendre le module » tant que la dernière tentative n'est pas finie (sinon
  « Refaire le module »), « Recommencer à zéro », tentatives en pourcentage.
- **Lecteur interactif** : une barre avec « ← Quitter le module » (retour à la
  page de l'activité en ligne, à la formation pour TM), le titre, « Tentative N » et
  « ✓ Enregistré à HH:MM » après chaque sauvegarde confirmée.

## Documents, évaluations, tutorat, mise en pratique (décisions du 4 décembre 2026)

- **Documents** : une section par formation (attestations triées : réalisation,
  acquis, présence), « En cours » tant qu'aucune n'est émise ; les documents
  partagés avec l'entreprise cliente restent dans « Partagés avec votre entreprise ».
- **Évaluations** : plus de liste « Mes évaluations » ; l'ancienne adresse renvoie
  à « Mes formations », chaque formation listant les siennes.
- **Répondre à une évaluation** : présentation d'examen blanc, plein écran,
  une question à la fois, palette, date de remise. Chaque réponse est enregistrée
  dès qu'elle est choisie ; un récapitulatif signale les questions sans réponse
  avant la remise. Pas de « Marquer à revoir ». Sans JavaScript, le formulaire
  complet reste utilisable.
- **Résultat** : score et seuil, ou verdict sur l'échelle Non acquis /
  Partiellement acquis / Acquis ; avis du formateur, historique. « Et ensuite ? »
  seulement pour un acquis noté validé (attestation des acquis).
- **Correction par le formateur** : formulaire visible après la remise (à tout
  moment en évaluation observée). Questions ouvertes notées une à une, total et
  verdict en direct, « Valider le résultat » actif quand tout est noté ; avis
  facultatif ; motif obligatoire pour réviser. QCM seuls : validés à la remise.
- **Positionnement** : pas de validation. Le formateur lit les réponses ; à
  droite, la liste des participants (Nouvelles réponses, Vu, Non remis, en retard).
- **Tutorat** : quota de réservations incluses, prochaine séance (Rejoindre,
  Annuler), créneaux par jour ; un bloc « Tutorat » sur la page de la formation.
- **Mise en pratique** : actions à faire d'abord, puis réalisées, puis closes ;
  états « en attente du retour du formateur » / « retour reçu ».

## Formateur et tuteur, pages en doublon (décisions du 4 décembre 2026)

- Les listes « Mes séances », « Tableaux de suivi », « Mes parcours » (TM et
  eLearning) et « Mes cours autonomes » renvoient au bloc correspondant de
  « Mes formations » (côté eLearning, seulement si Training Management est installé).
- « J'anime » : séances à venir, puis formations terminées vers leur tableau de
  suivi. Une séance ouvre le tableau de suivi de sa formation, sur sa ligne.
- Tuteur : bloc « J'accompagne » (une ligne par participant : à corriger,
  question, à jour) et éléments dans « À faire ». Page d'un participant : « À
  traiter » (remises à corriger avec décision Validé / À reprendre, retour et
  fichier corrigé ; questions), activités et progression, fil des échanges.
  « Mes accompagnements » renvoie au bloc.

## Pages secondaires du lot 5 (décisions du 4 décembre 2026)

- Réclamations : liste et formulaire « Nouvelle réclamation » sur une même page,
  étiquettes Reçue / En traitement / Répondue / Clôturée ; page d'une réclamation
  avec la réponse de l'organisme, le texte envoyé et le suivi des étapes.
- Avis public : note de 1 à 5 étoiles obligatoire pour un avis participant
  (pas pour un cas client), conservée dans la version consentie ; la page publique
  affiche la moyenne et le nombre d'avis, puis les étoiles de chaque avis.
- Alertes de nouvelles dates, points et badges (gamification native d'Odoo),
  synthèse de l'évaluation de la formation : mise en forme des pages existantes,
  sans nouvelle règle.
- Achat mandaté (eLearning) : option A, la coordination valide les bénéficiaires
  proposés ; chaque achat apparaît dans le bloc « Mon entreprise » de « Mes
  formations » (bouton « Gérer »).
- Rendu de TP, historique, attestations eLearning et tentative interrompue :
  pages mises en forme ; un dépôt refusé est expliqué sur la page du TP.
- Redirections : tentatives d'examen, évaluations de la formation et publications
  vers « Mes formations » ; liste des achats vers le bloc « Mon entreprise ».

## Avis, points, attestations en ligne et rôles (décisions des 5 et 7 décembre 2026)

- Fiche formation : seuls les avis vérifiés (donnés depuis l'espace personnel,
  consentis et modérés) ; plus de formulaire ni d'adresse d'envoi d'avis sur la
  fiche. La fiche affiche la moyenne, puis tous les avis de toutes les versions
  et modalités, les plus récents d'abord, 10 par page ; les cas clients suivent
  dans « Ils nous ont fait confiance », sans note et hors moyenne. L'ancienne
  page `/formations/<programme>/avis` renvoie à la section Avis de la fiche.
- Points : événement « Avis public publié » ; une fois par inscription, à la
  publication par le modérateur, retiré si plus aucun avis de l'inscription n'est
  publié ; jamais pour un cas client. Barème NeoPro : 10 points.
- Cours en ligne : la page « Mon historique pédagogique » renvoie à la page du
  cours ; après la fin d'accès, chaque chapitre garde les liens vers les rendus
  et les scores. Les emails pointent vers la page du cours.
- Attestations en ligne : « Demander mon attestation » délivre l'attestation sans
  étape d'aperçu ni d'accord ; téléchargement et vérification publique
  (désactiver, réactiver) sur la page du cours. Avec Training Management, la
  liste séparée renvoie à « Mes formations » et sa tuile disparaît de « Mon
  compte ».
- Rôles : « Administrateur » de Training Management avec tous les droits ;
  superviseur, modérateur, auteur de contenus interactifs et correcteur des TP en
  ligne sur des lignes propres, cumulables avec le rôle principal.
- Formation reprise d'un autre système : champ « Référence externe » (unique
  dans la société) ; une demi-journée terminée avant l'inscription n'est pas
  proposée à la signature et reste « non applicable » au tableau de suivi. Une
  formation passée peut ainsi recevoir ses inscrits après coup, passer à
  « Réalisée » et garder leurs accès.
- Bandeaux : le pseudo-élément vide du conteneur n'ajoute plus 24 px devant le
  texte des bandeaux en flex.

## Page d'une séance (7 décembre 2026)

`/my/training-sessions/<id>` renvoie vers le tableau de suivi de la formation, qui couvre le
formateur et le contrôle de présence délégué. Elle ne s'affiche que si ce tableau n'est pas
accessible (formation d'une autre société que le site) : bandeau de la page d'une formation
(rôle, cours, jour, horaires dans le fuseau de la séance, modalité, lieu, formateur si
délégué), section « Présences » mise en avant, participants et consignes, supports,
informations pratiques (heure locale si elle diffère, lien de classe virtuelle, équipements).

## Recette courte

1. Examen : une question QCM avec et une sans points partiels ; cocher une bonne
   et une mauvaise case, vérifier 0 et 0, puis deux bonnes sur trois.
2. Évaluation : question notée 1 à 5 avec libellés ; vérifier l'échelle,
   l'ouverture à la dernière demi-journée et la lecture seule après envoi.
3. Participant : signer pendant la demi-journée, puis une demi-journée passée ;
   refus sans tracé ; liste avec sa signature, « Absent », « À signer ».
4. Formateur : grille, signature de la feuille avant puis après le début de la
   dernière demi-journée ; cellules « ✓ Confirmée » ; une case non signée
   décochée reste « Non signée », cochée devient absente ; invalider avec motif
   depuis le panneau d'une case.
5. Séance mixte terminée : saisie papier par le superviseur ; les signés en ligne
   restent inchangés. Entreprise : grille en lecture avec signatures, autre lot refusé.
6. Cours en ligne : déclarer une lecture, rester sur la page, passer à la
   suivante ; lire un PDF dans la page ; marquer une vidéo facultative comme vue ;
   reprendre puis recommencer une activité interactive, quitter le lecteur.
7. Apprenant : répondre à une évaluation, recharger (réponses conservées),
   ouvrir le récapitulatif, remettre ; voir le résultat validé. Formateur : noter
   les questions ouvertes (bouton actif une fois tout noté), saisir un verdict
   non noté, réviser avec motif ; ouvrir un positionnement remis (« Vu »). Réserver puis
   annuler un tutorat ; déclarer une action de mise en pratique ; télécharger
   une attestation.
8. Formateur : ouvrir une séance de « J'anime » (tableau de suivi sur la ligne de
   la séance), une formation terminée ; anciennes adresses de listes redirigées.
   Tuteur : corriger une remise (À reprendre puis Validé), répondre à une question,
   vérifier « J'accompagne » et « À faire ».
9. Lot 5 : envoyer une réclamation, la traiter côté qualité puis lire la réponse ;
   envoyer un avis sans note (refusé) puis avec 4 étoiles, le publier et vérifier
   la moyenne publique ; se désabonner puis se réabonner à une alerte ; ouvrir la
   synthèse d'une évaluation clôturée ; attribuer un siège d'un achat mandaté ;
   déposer un fichier refusé sur un TP (message sur la page) ; ouvrir un rendu
   corrigé et une tentative interrompue.
10. Publier deux avis et un cas client : fiche avec moyenne, avis paginés et cas
    à part ; ancienne adresse des avis renvoyée vers la fiche ; points accordés
    une fois puis retirés au retrait. Cours en ligne : demander l'attestation
    (délivrée sans aperçu), désactiver puis réactiver la vérification publique ;
    après la fin d'accès, rouvrir un rendu depuis son chapitre. Fiche utilisateur :
    Coordinateur + Modérateur conservés ensemble.
