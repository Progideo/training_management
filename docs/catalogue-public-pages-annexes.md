# Catalogue public — pages annexes (lot 6)

Suite du [lot 5](catalogue-public-lot5.md) : les pages publiques ouvertes depuis la
fiche formation reprennent sa présentation (décision du 7 décembre 2026).

## Gabarit commun

Modèle `training_catalog.public_page_banner` et style `public_pages.scss`, réutilisés
par Training Management et eLearning :

- bandeau aux couleurs du thème : fil d'Ariane, surtitre, titre, filet d'accent, phrase d'introduction ;
- colonne principale : sections encadrées, titre souligné d'un filet ; la section qui demande une action a un cadre renforcé ;
- colonne latérale : récapitulatif (session, demande, alerte) et « Bon à savoir ».

## Pages concernées

| Page | Route | Récapitulatif |
| --- | --- | --- |
| Demande d'inscription (gratuite), inscription (payante), inscription enregistrée | `/formations/catalogue/<cours>/inscription/<session>` | Session : dates, horaires, modalité, lieu, tarif HT ; « Choisir une autre session ». Les dates figurent aussi dans le bandeau. |
| Demande guidée, demande reçue | `/formations/demande` | Formation demandée, réponse attendue, absence d'engagement. |
| Diagnostic d'orientation | `/formations/orientation` | Conseil humain. |
| Dates de sessions | `/formations/<programme>/sessions` | Alerte de nouvelles dates. Chaque date est écrite dans le fuseau de la session ; le décalage UTC de chaque borne n'est répété que s'il change (heure d'été). |
| Alerte de nouvelles dates (consentement, courriel envoyé, confirmation, désabonnement) | `/formations/<programme>/date-alert`, liens des courriels | Finalité et conservation. |
| Vérification d'une attestation | `/training/verify/<jeton>`, `/learning/certificates/<jeton>` | Mode de vérification. Sans en-tête ni script du site : styles du thème uniquement, aucun traceur. |

## Recette

1. Ouvrir chaque page ci-dessus en visiteur, sur ordinateur puis sur téléphone (390 px) : bandeau, cadres alignés sur le bandeau, colonne latérale sous le formulaire sur téléphone.
2. Inscription : les dates de la session sont visibles avant le formulaire.
3. Vérification : aucune balise `script` dans le code source de la page.
