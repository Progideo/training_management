# S07 — Tableau des présences et signatures personnelles

Référence : [#111](https://github.com/Progideo/training_management/issues/111),
PRE01–PRE03 et UX01. Complète [S07](s07-attendance.md).

## Utilisation

Les écrans et règles d'émargement en vigueur sont décrits dans
[les écrans de l'espace personnel](espace-personnel-ecrans.md#présences) :
nouvelle signature à chaque émargement, signature dès le début de la
demi-journée, grille commune formateur/superviseur/entreprise, signature unique
de la feuille par le formateur et saisie papier après la formation.

## Tableaux

La grille présente une ligne par participant et tous les jours travaillés,
matin et après-midi, sans filtre ni total. La page de contrôle par séance
conserve absence constatée, invalidation et correction.

Chaque cellule contient une pastille, un libellé, les minutes validées et les
signatures des déclarations actives du participant. La signature apparaît dès
sa déclaration, avant contrôle formateur. Elle ne prouve pas la validation finale.
Les détails donnent les séances, horaires, fuseaux et accès aux actions autorisées.
Les signatures identiques sont affichées une fois par cellule ; chaque événement
conserve sa propre copie. Une invalidation retire la déclaration de l'affichage
actif sans supprimer la preuve historique.

Le statut agrège les parties : futur, non planifié, à signer, papier attendu,
déclaration reçue/contrôle attendu, validation partielle x/y, présence ou absence
validée, présence mixte contrôlée, invalidation ou anomalie. Une absence de
déclaration ne devient jamais une absence validée. Les séances historiques
à intervalles restent séparées. Les durées et le découpage du planning restent
ceux du [parcours par demi-journée](review-experience-performance.md).

| Pastille | Lecture du statut |
| --- | --- |
| Verte | Présence validée par le formateur. |
| Orange | Déclaration en attente de contrôle, validation partielle ou présences et absences mélangées après contrôle de toutes les séances. Lire le libellé et le détail. |
| Rouge | Absence validée, déclaration invalidée ou anomalie à examiner. Le libellé distingue ces situations. |
| Grise | Demi-journée à venir, à signer ou papier attendu. |
| Contour vide | Aucune séance planifiée. |

La couleur complète toujours un libellé. Une signature visible avec une pastille
orange correspond à une déclaration reçue, pas encore à une présence validée.

Le superviseur consulte uniquement les réalisations affectées et peut saisir
la feuille papier ; il ne valide pas les signatures en ligne. Chaque formateur
signe uniquement la feuille des séances qui lui sont affectées. Les droits cumulés restent possibles.

## Signature et preuve

« Ma signature » conserve un dessin personnel facultatif ; il n'est plus
réutilisé pour émarger, chaque émargement exigeant un tracé nouveau. Le composant natif
`web.NameAndSignature`, présent dans l'image Community `20.0-20261015` épinglée
dans la CI, est réutilisé en mode dessin. Aucune dépendance Enterprise.

Le dessin est privé et remplaçable/supprimable pour les usages futurs. Sa
suppression ne supprime pas les copies déjà utilisées dans des preuves.
Chaque déclaration ou signature de feuille affiche le contexte et un cadre
de signature vide ; le bouton exige une action personnelle. L'absence utilise un engagement adapté. Un formateur peut
constater une absence sans fabriquer de signature du participant.

Chaque événement signé conserve dessin normalisé PNG, version, empreinte,
compte auteur, date serveur, texte, statut et liens séance/inscription/période.
Le contrôle formateur reste distinct, sans auto-validation. Les signatures
personnelles n'ont aucun droit ORM public ; seuls les services privés accèdent
au profil du compte connecté. Les images d'événements revérifient l'accès
participant ou l'affectation du personnel à chaque requête, sans cache public
ni jeton autonome. Le téléchargement binaire natif des dessins est refusé.

Le serveur refuse signature périmée/absente, futur, accès retirés, clôture,
texte/planning périmé et double décision. Le verrou de la réalisation précède
celui du compte signataire ; l'édition du dessin verrouille seulement le compte.
Les corrections et pièces papier suivent toujours les règles S07 existantes.

Ce dessin complète la preuve de déclaration et de contrôle interne. Il ne
constitue aucune revendication de signature qualifiée ou certifiée.

## Mise à jour et recette courte

La mise à jour ajoute un profil privé et des champs facultatifs aux événements.
Elle ne crée aucune signature pour les anciennes déclarations ou pièces papier.
Les attestations et minutes existantes restent calculées sur les décisions S07.

1. Suivre la [recette des écrans](espace-personnel-ecrans.md#recette-courte)
   pour l'émargement, la grille, la feuille formateur et le papier.
2. Avec deux formateurs sur une même demi-journée, vérifier x/y puis l'état final,
   les minutes et le refus hors affectation ou auto-validation.
3. Invalider puis régulariser sans antidatage ; anciennes preuves inchangées.
4. Vérifier accès pair/client/autre société, superviseur en lecture, retrait
   d'affectation, suspension et liens directs vers les images sans cache public.
5. Vérifier mobile, tactile, clavier, chargement PNG alternatif, double clic,
   changement planning/texte, concurrence et clôture.
6. Installer sur base vierge puis mettre à jour une base avec historiques ;
   rapprocher les minutes et attestations. Les résultats restent dans la PR.

Pour la recette tactile, utiliser un téléphone ou une tablette physique : tracer,
enregistrer, signer une demi-journée, puis recharger et vérifier dessin et statut.
Une largeur mobile simulée ne démontre pas le tracé au doigt. Consigner appareil,
navigateur et résultat dans la PR, sans données personnelles réelles.
