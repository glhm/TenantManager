# TenantManager : plan

## Objectif

Générer les baux et quittances depuis Notion (Google Docs/Drive) et envoyer automatiquement les quittances
par Gmail via une Lambda AWS, avec un code présentable en entretien et de vrais objets métier pour itérer.

## État (2026-12-06)

- **v2.1.0** (2026-12-06) : signature électronique Zoho Sign (`--signature`), acte de caution conforme
  (plafond, mention tapée par le garant, art. 22-1), IRL de référence lu à l'INSEE, regénération qui
  remplace les documents. 285 tests unitaires. Détail : section « Signature électronique » ci-dessous.
- **v1.0.0** (2026-12-01) : refactoring terminé (architecture hexagonale, `docs/architecture.md`), 143 tests unitaires.
- Validé en réel sur un locataire fictif : bail, attestation, quittances au prorata, regénération sans
  doublon de quittance, envoi Gmail et statut `Success` écrit dans Notion. Un bail réel regénéré et comparé
  à l'ancienne version : identique hors changements voulus, et un bug de l'ancien code corrigé (date de
  début prise dans la 1re année cochée au lieu de l'année d'arrivée).
- Repo public `glhm/TenantManager` : un seul commit (v1.0.0), sans l'historique d'origine ; l'ancien repo
  `glhm/Baux_Generateur` reste privé et garde tout l'historique.

## Signature électronique Zoho Sign (livrée en v2.1.0, 2026-12-06)

But : remplacer le travail manuel (chercher le bail dans Drive, le charger dans Zoho, poser paraphes et
encarts) par une commande. Déclenchement : case `EnvoyerSignature` cochée dans Notion, puis CLI lancée en
local (`--signature`, avec `--dry-run`). Pas de Lambda pour la signature.

Règles retenues :

- Une seule enveloppe Zoho par bail : bail + acte de caution (garant physique) + annexes du bien.
- Signataires : bailleur, locataire, garant physique. Envoi séquentiel, bailleur en dernier (si Zoho
  permet locataire et garant en parallèle avant lui).
- Paraphes : chaque signataire paraphe chaque page du bail et de l'acte (3 paraphes, 2 avec Visale), sauf
  la page de signature du bail. Acte de caution : encart complet du garant (même encart que le bail) et 3 paraphes sur sa page. Annexes :
  paraphes du locataire et du garant sur chaque page, pas du bailleur (il en signe beaucoup).
- Page de signature du bail : signataires **en lignes** (un bloc pleine largeur par signataire), pas en
  colonnes. Raison : Zoho garde la hauteur de la case et élargit la signature, 3 colonnes se chevauchent.
- Encart sous chaque signature : nom écrit par le modèle sur la ligne de l'intitulé, signature, date de
  signature (Zoho, verrouillée). Pièce d'identité en pièce jointe obligatoire, une fois : locataire sur le
  bail, garant sur l'acte. Pas de lieu, pas de « lu et approuvé » (retiré des modèles).
- Vérification par SMS pour le locataire et le garant ; mail seul si l'offre Zoho ne le permet pas.
- Positions des champs : coordonnées en dur, mesurées sur un PDF réel avec une lib (pdfplumber), puis
  ajustées par itérations de brouillons Zoho (`--dry-run`).
- Annexes : IDs Drive des annexes de chaque bien (son diagnostic + la notice d'information) dans
  `src/conf/info_apis.py`, comme la table bien → dossier. Les fichiers restent où ils sont ; un nouveau
  diagnostic se dépose par « Gérer les versions » (même ID).
- Code dans TenantManager (`infrastructure/zoho/`) ; extraction en lib dans le projet `sign` le jour où
  un autre usage apparaît. Secrets Zoho lus dans `~/.config/zoho-sign/.env` (pas de copie).
- Essais : ligne TEST avec des alias Gmail pour locataire et garant.
- Envoi : à terme, `--signature` crée et envoie directement, sans brouillon ni relecture. `--dry-run`
  (brouillon Zoho, aucun envoi, Notion inchangé) sert seulement après une modification du logiciel.

Étapes :

- [x] 1. Regénération qui écrase : bail, acte et attestation remplacés en place dans Drive.
- [x] 0. API Zoho, vérifié par un brouillon réel (2026-12-06) : `POST /api/v1/requests` crée un brouillon
      (aucun mail) avec plusieurs fichiers (`file` répété) et renvoie `total_pages` par document ; champs
      par `PUT` (`image_fields` : Signature, Initial ; `text_fields` : Name, Email ; `date_fields` : Date ;
      `file_fields` : Attachment) ; `page_no` à partir de 0 ; **coordonnées en points PDF** (A4 = 595 x
      842) ; `signing_order` 1, 1, 2 accepté avec `is_sequential`. Offre gratuite : **SMS refusé** (code
      8024) et **champ pièce jointe ignoré** sans erreur. Liste des types : `GET /api/v1/fieldtypes`.
      Reste : effet réel de l'ordre 1-1-2, endpoint `submit`, taille maximale d'un fichier (diagnostic
      de 22 Mo). Origine des coordonnées **en haut à gauche**, confirmée à l'œil sur le brouillon.
      Site Zoho (pricing, credits, pricing-api, 2026-12-06) : API officiellement incluse en Enterprise ou
      dans l'offre « API seule » (sans abonnement, 5 crédits par enveloppe ; 1 crédit = 0,10 $, par lots
      de 500) ; code SMS = 0,5 crédit par SMS ; pièce jointe signataire à partir de Professional ; gratuit
      = 5 enveloppes par mois. Pièce jointe dans l'offre « API seule » : non trouvé. Envoi (`submit`)
      depuis le compte gratuit : à tester.
      Grille EUR (PDF Zoho, 2026-12-06), par utilisateur et par mois, mensuel / annuel : Free 0 ;
      Standard 12 / 10 (SMS) ; Professional 20 / 16 (+ pièces jointes des signataires) ; Enterprise
      28 / 22 (+ API et webhooks, crédits gratuits). Balises de texte : dès Free.
      Piste : l'API crée le brouillon complet (marche en Free) et le bailleur clique « Envoyer » dans
      l'app ; SMS et pièce jointe dépendent alors de l'abonnement de l'app, pas de l'API.
      Offre « API seule » (page pricing-api, collée par Guilhem) : via l'API, SMS (crédits), pièces
      jointes des signataires, workflows de signature, webhooks. `testing=true` : 50 documents de test
      par mois avec filigrane, sans crédit, réservé aux offres Enterprise et API (pas Free). Envoi depuis
      l'interface désactivé sur cette offre : l'envoi se fera par la CLI. Cible probable.
      Essai `submit` avec `testing=true` depuis le compte gratuit (2026-12-06) : refusé, code 12000
      « Achetez des crédits Zoho Sign pour envoyer des documents via API ». Rien n'est parti. Le bouton
      « Envoyer » de l'app est bloqué lui aussi sur ce brouillon créé par l'API : en Free, aucun envoi
      possible. Suite des essais avec des crédits (500 crédits, 50 €), en `testing=true`.
      Offre API activée (2026-12-06) : SMS accepté (`recipient_countrycode` + `recipient_phonenumber`),
      champs `Attachment` (`file_fields`) gardés, envoi `POST /requests/{id}/submit` avec `testing=true`
      (champ de formulaire, une seule fois) : OK. Ordre 1-1-2 : locataire et garant reçoivent en même
      temps (`UNOPENED`), le bailleur attend (`NOACTION`).
      Test signé par les 3 (2026-12-06, `completed`) : `GET /requests/{id}/pdf` renvoie un **zip** (documents
      signés + pièces jointes des signataires en fichiers séparés). Nom, mail, date : champs de formulaire
      remplis par Zoho (nom et mail de la demande, date du jour), police ~10 pt. Paraphes ~48 x 30.
      Signature électronique PDF par signataire + certification Zoho. Bandeau Zoho en haut (y 6 à 34).
      **À corriger au calibrage** : la signature garde sa hauteur (50) et s'élargit (jusqu'à ~340 pt),
      donc 3 colonnes de 180 pt se chevauchent ; les champs texte s'étendent jusqu'au bord droit de la
      page (`text_property.is_fixed_width` à essayer).
      Modèles modifiés (2026-12-06) : bail = saut de page avant « Signature du Bailleur », puis 3 intitulés
      empilés (Bailleur, Preneur, `{{SIGN_GARANT}}`) séparés de 6 lignes vides ; acte = « Signature de la
      caution : » aligné à gauche. Mesures sur un bail TEST réel (10 pages A4 + acte 1 page) : corps du
      texte jusqu'à y 762, numéro de page en bas à droite (x 511-523, y 793-804) ; intitulés de la page de
      signature à y 74 / 175 / 277 ; acte : intitulé à y 619. Notice d'information : 17 pages US Letter
      (612 x 792), texte jusqu'à y 734. Placement retenu pour l'essai : paraphes y 768, x 330 / 385 / 440
      (notice : y 745, x 430 / 485) ; encart = signature (72, haut + 16, 220 x 40), nom / mail / date sur
      une ligne à haut + 60, pièce jointe (470, haut + 18).
      Résultat signé (2026-12-06) : aucun chevauchement ; `text_property.is_fixed_width` respecté ;
      paraphes nets à gauche du numéro de page ; notice : 2 paraphes. Certificat d'achèvement :
      `GET /requests/{id}/completioncertificate` (PDF). Risque restant : une signature tapée garde la
      hauteur de la case (40) et s'élargit avec le nom ; un nom d'environ 40 caractères atteindrait la
      pièce jointe à x 470. Correctif prévu : pièce jointe sur la ligne de l'intitulé, signature en
      pleine largeur.
- [x] 2. Domaine : `SignaturePlan` (`src/domain/signature.py`) : signataires, ordre, vérification SMS ou
      mail, pièce d'identité, paraphes et encarts par document (bail, acte, annexes) ; `PhoneNumber`
      (formats français, ou « +indicatif numéro ») ; `Landlord` ; `Tenant.phone`. Un signataire sans
      mail ou un numéro illisible lève `SignatureNotPossible`.
- [x] 3. Notion (2026-12-06) : colonnes créées dans Locataires : `EnvoyerSignature` (case),
      `SignatureStatut` (Envoyé / Échec / Signé), `SignatureId` (texte), `Téléphone` (téléphone du
      locataire ; celui du garant est déjà dans Garants). Schéma, fixture, mapper (`Tenant.phone`,
      `PendingRequests.send_for_signature` / `signature_id`), filtre des lignes en attente,
      `record_signature_status` : « Envoyé » garde l'ID et décoche la case, « Échec » laisse la demande
      ouverte. Rien n'exécute encore la demande (étape 7) : une ligne cochée est chargée puis ignorée.
- [x] 4. Positions (`infrastructure/zoho/layout.py`) : coordonnées mesurées en dur pour le bail et l'acte ;
      correctif appliqué : pièce jointe au bout de la ligne de l'intitulé (x 470, haut - 8), signature en
      pleine largeur (72 à 523). Annexes en **pourcentage de la page** (`x_value`, `y_value`, `width`,
      `height`) car leurs tailles varient : **non encore vérifié chez Zoho**, à contrôler au premier
      brouillon. Garde-fou : acte d'un autre nombre de pages que prévu refusé (positions à remesurer). Tests : aucun
      chevauchement de champs, tout dans la page A4, rien sous le bandeau Zoho.
- [x] 5. Port `EnvelopeSender` + messages `SignatureEnvelope` / `EnvelopeDocument` ; `zoho/client.py`
      (jeton OAuth en mémoire renouvelé avant expiration, `testing` en champ de formulaire unique, codes
      12000 / 8024 traduits) ; `zoho/envelope_sender.py` (brouillon, champs, envoi ; signataires rapprochés par
      leur ordre et vérifiés par leur mail ; documents par leur nom sans `.pdf`). Aucun appel réel.
      Reste inconnu : taille maximale d'un fichier chez Zoho (diagnostics de 15 et 22 Mo).
- [x] 6. Drive : `DocumentArchive.find` (bail, acte rangés sous leur nom) et `property_annexes` (IDs du
      diagnostic du bien + notice dans `info_apis.py`, vérifiés : PDF, hors corbeille).
- [x] 7. Use case `RequestLeaseSignature` (`src/application/request_signature.py`) : documents déjà
      générés (sinon refus « le générer d'abord »), annexes du bien, plan, message d'invitation (domaine,
      `signature_invitation`), envoi ; refus si `SignatureId` existe ; « Envoyé » + ID ou « Échec » dans
      Notion ; brouillon : rien d'enregistré ; envoi réussi mais Notion en échec : erreur qui donne l'ID.
      `ProcessPendingRequests.run(signature=True, draft=...)` : mode à part, ne traite que les lignes
      `EnvoyerSignature` ; le mode par défaut et la Lambda n'envoient jamais d'enveloppe.
      CLI : `python main.py --signature` (envoi), `--dry-run` (brouillon), `--envoi-test` (Zoho
      `testing=true`). Identifiants lus dans `~/.config/zoho-sign/.env` (`ZOHO_SIGN_CONFIG_DIR`), hors
      du `repr`. Paraphes des annexes : locataire et garant sur toutes les pages, dernière comprise (test).
- [ ] 8. Essai réel sur la ligne TEST : brouillon vérifié dans Zoho, puis envoi avec accord.
      Préparation (2026-12-06) : garant fictif dans Garants (alias Gmail, téléphone de test), ligne TEST
      en garantie physique, mail en alias, bien n°2 ; bail et acte TEST regénérés (ligne TEST seule).
      `--signature --dry-run` : brouillon créé en 23 s avec le diagnostic de 21,8 Mo (91 pages) ;
      4 documents, 119 / 120 / 11 champs (locataire / garant / bailleur), SMS pour locataire et garant.
      **Pourcentages acceptés** : Zoho les convertit en points (x 430 / 485, y 745 sur ce diagnostic US
      Letter, comme la notice). Diagnostic du bien n°1 : formats mélangés (107 pages A4, 14 A3 paysage,
      1 plus grande) : brouillon sur ce bien (ligne TEST repassée en Visale) : Zoho convertit les
      pourcentages **page par page** (A3 paysage : paraphe x 837, 93 pt de large), tous dans la page.
      Brouillon relu par Guilhem sur téléphone : correct.
      `--signature --envoi-test` (Visale, bien n°1) : enveloppe envoyée, 2 signataires (locataire SMS,
      ordre 1, puis bailleur), pas d'acte ; 151 champs locataire (9 + 124 + 17 paraphes, encart) ; Notion :
      `Envoyé`, ID enregistré, case décochée. Reste : signer, puis contrôler le PDF signé (pages paysage).
      Retour de Guilhem : nom et mail de l'encart modifiables par le signataire. Corrigé : nom, mail et
      date en lecture seule (`text_property.is_read_only` ; la même clé au niveau du champ est refusée,
      code 9043) ; vérifié sur un brouillon. Envoi de test Visale rappelé (`POST /requests/{id}/recall`,
      statut `recalled`) ; nouvel envoi de test complet : garant physique, bien n°1, bail + acte +
      diagnostic + notice, 3 signataires (locataire et garant en même temps par SMS, bailleur ensuite),
      champs verrouillés ; Notion `Envoyé` + ID. Reste : signer, puis contrôler le PDF signé.
      Décision (2026-12-06) : pièce d'identité demandée une seule fois par signataire : locataire sur le
      bail, garant sur l'acte seulement (`PartSigning.identity_document_by`). L'envoi `…052750` date
      d'avant (garant : 2 pièces jointes).
      `…052750` signé par les 3 (`completed`) : rendu correct partout (paraphes A4 et cartes paysage,
      encarts, date, trombones), mais **nom et mail vides** : un champ Zoho Nom / Mail en lecture seule
      n'est pas rempli. Correctif (2026-12-06) : nom écrit dans les modèles sur la ligne de l'intitulé
      (« Signature du Bailleur : Guilhem GERBAULT », « … du Preneur : {{NOM_LOCATAIRE}} »,
      « {{SIGN_GARANT}} {{NOM_GARANT}} », acte « Signature de la caution : {{NOM_GARANT}} ») ;
      `NOM_GARANT` vide sans garant physique ; champs Zoho Nom et Mail retirés (mail : certificat Zoho) ;
      date verrouillée. Intitulés remesurés : y inchangés (74 / 175 / 277, acte 619). Reste : un envoi de
      test pour voir le rendu signé.
- [ ] 9. Acte de caution conforme (art. 22-1 loi de 1989 et art. 2297 C. civ., régime depuis le 1er janvier
      2022 ; TJ Grenoble 30 mars 2026 : caution sans plafond nulle).
      - [x] Plafond en chiffres et en lettres (2026-12-06) : loyer charges comprises × 12 × 8 ans
        (`Lease.caution_cap`, `CAUTION_YEARS` = les « 8 ans » du modèle), balises
        `{{MONTANT_MAX_CAUTION}}` / `{{MONTANT_MAX_CAUTION_LETTRES}}` dans le modèle d'acte. Montants en
        lettres par `num2words` (`Money.in_words`, dans le domaine ; son mode « currency » lit un entier comme des
        centimes, non utilisé). `{MONTANT_TOTAL_LETTRES}` désormais calculé : colonne supprimée de la base
        Loyers (accord de Guilhem). Acte TEST regénéré : 1 page, intitulé remesuré à y 638.
      - [x] Mention apposée par le garant lui-même (2026-12-06, choix de Guilhem : mention tapée, sans
        scan manuscrit ; art. 1174 C. civ.). Refaite après le premier parcours de Guilhem (phrases en
        double, noms techniques affichés, infobulles invisibles sur mobile) :
        - `CautionMention` (domaine) : **8 lignes** (`legal_texts.mention_caution`), coupées à une virgule
          ou à un « et » (choix de Guilhem, 2026-12-06 : plus fluide que 8 phrases avec un point chacune) ;
          bout à bout, deux phrases : al. 1 (caution solidaire, payer ce que doit le locataire en cas de
          défaillance, « dans la limite de la somme de … euros, principal et accessoires compris, soit en
          toutes lettres : … », durée) et al. 2 (renonciation, « reconnais ne pouvoir exiger du bailleur
          qu'il poursuive d'abord le locataire ou qu'il divise ses poursuites entre les cautions »), absent
          de la toute première version. 100 caractères au plus par ligne (sinon `InvalidLease`) ; pire cas
          mesuré : plafond 94 494 € en lettres → ligne 4 à 93 caractères, ligne 2 fixe à 95.
          « Sur mes revenus et mes biens » (ancienne formule d'avant 2022) retiré. « Principal et
          accessoires » : termes de la loi, détaillés en page 1 de l'acte (loyers, charges, réparations
          locatives, impôts et taxes, frais de procédure).
        - Acte, page 2 : consigne « Recopiez au clavier, à l'identique, les 8 lignes ci-dessous, chacune
          dans le champ du même numéro. », bloc des lignes numérotées (`{{MENTION_CAUTION}}`, 9 pt, gris,
          italique, « au début de la ligne 1 et » à la fin de la ligne 8), zone vide des champs (espace de
          200 pt au-dessus de la légende), légende « Le texte en bleu ci-dessus a été saisi au clavier par
          la caution elle-même … (articles 1174 et 2297) ». Mesuré : bloc jusqu'à y 396, légende y 599,
          signature y 643.
        - Zoho : 8 champs « Ligne N » (y 404 + 24 n, texte bleu `1F4E9F` 9 pt), infobulle = la ligne,
          `validation: {validation_type: CUSTOM, validation_regex, validation_error_message}` (clés non
          documentées, trouvées par essais) : Zoho refuse une ligne différente ; tolère espaces en trop,
          apostrophe ’, guillemets, « lettres: ». Limites mesurées : regex 255, message 100 caractères.
        - Noms de champs lisibles (l'app mobile affiche le nom dans le champ vide, pas l'infobulle) :
          « Pièce d'identité du garant (recto verso) », « Date du locataire, bail n° 1, page 10 »…
          Infobulle de la pièce jointe : « Chargez votre pièce d'identité (carte d'identité ou passeport,
          recto verso) » (sans elle, Zoho affiche « Charger une pièce jointe »).
        - Mail d'invitation : ce que chacun doit faire (locataire, garant, bailleur).
        - Plafond **arrondi à l'euro inférieur, écrit sans centimes** (« 39216 euros », choix de Guilhem) :
          avec centimes, la phrase en lettres dépassait 100 caractères (86 185,92 € → 108).
        - Mail : actions du garant séparées entre le bail (avec ses annexes) et l'acte.
        - Brouillon `…057640` de l'enveloppe TEST accepté par Zoho (2026-12-06), puis mis à la corbeille
          (périmé après le plafond sans centimes).
      - [x] Avant-dernier alinéa de l'art. 22-1 reproduit en tête de la page 2 (texte cité de mémoire :
        **Guilhem le vérifie sur Légifrance**).
      - [x] Loyer : « ne sera pas révisé » remplacé par la clause de révision IRL du bail, mot pour mot.
      - [x] Brouillon Zoho `…056244` (2026-12-06) : champs texte du garant acceptés (page 2, y entiers,
        obligatoires), infobulles enregistrées. Un PUT de champs s'**ajoute** aux champs existants (les
        essais successifs les ont doublés) : brouillon à supprimer par Guilhem.
      - [x] Envoi de test `…055330` (ancien acte) rappelé, 8 brouillons d'essai mis à la corbeille Zoho
        (2026-12-06, accord de Guilhem). Toutes les enveloppes du compte étaient des essais TEST.
      - [x] Envoi de test `…056305` (ancienne mention, 6 lignes) : parcours testé par Guilhem, rendu refusé
        (voir ci-dessus). Rappelé le 2026-12-06.
      - [x] Envoi de test `…058127` (mention en 8 phrases, version précédente) : rappelé le 2026-12-06.
      - [x] Mention en 8 lignes : modèle d'acte modifié (consigne), acte TEST regénéré et mesuré, brouillon
        Zoho `…054488` accepté (regex de 64 à 156 caractères, infobulles, mail) puis mis à la corbeille.
      - [x] Envoi de test `…054884` : rappelé le 2026-12-06 (page 1 de l'acte modifiée entre-temps).
      - [x] Infobulle des paraphes « Entrez vos initiales. » (2026-12-06, demande de Guilhem ; sans elle, Zoho
        affiche « Entrez votre initiale. ») : brouillon `…060294` accepté (315 paraphes), mis à la corbeille.
        L'enveloppe `…056729`, partie avant, garde le texte de Zoho.
      - [ ] Envoi de test `…056729` (2026-12-06, accord de Guilhem, ligne TEST seule, acte regénéré avec la
        nouvelle page 1) : mention en 8 lignes,
        champs « Ligne 1 » à « Ligne 8 ». Guilhem vérifie le refus d'une ligne fausse, les infobulles sur PC et
        l'infobulle de la pièce jointe ; puis contrôler le PDF signé.
      - [x] Vérification juridique (2026-12-06, textes relus par Guilhem sur Légifrance) : art. 2290 à 2297,
        1174, 1175 (version 2022 : les sûretés ne sont plus exclues de la forme électronique), 22-1 loi
        89-462 (4 formalités présentes dans l'acte). Pas de GLI chez Guilhem (1er alinéa du 22-1).
      - [x] Acte, page 1 (2026-12-06, accord de Guilhem) : loyer hors charges, charges et total détaillés
        (`{{MONTANT_LOYER}}`, `{{MONTANT_CHARGES}}` ajoutés au contrat de l'acte) ; « Je m'engage à payer au
        bailleur ce que lui doit le locataire » remplace l'ancienne formule « sur mes revenus et sur mes
        biens ». Modèle exporté : toujours 2 pages.

      - [x] IRL de référence (2026-12-06, accord de Guilhem) : n'est plus écrit en dur (2ᵉ trimestre 2025)
        dans le bail et l'acte. `reference_index` (domaine) : dernier IRL paru au Journal officiel le jour
        de la génération (art. 17-1). Port `RentIndexSource`, adaptateur `infrastructure/insee.py` (service
        SDMX de la BDM, série 001515333, sans clé ; INSEE injoignable ou réponse illisible : rien n'est
        généré). Balises `{{IRL_TRIMESTRE}}`, `{{IRL_DATE_JO}}`, `{{IRL_VALEUR}}` dans les deux modèles.
        TEST regénéré : « 3ᵉ trimestre 2026, Journal officiel du 16 Octobre 2026, 148,06 ».
        Attention : le modèle de bail est partagé avec `main`, dont le code laisserait ces balises.

### À faire plus tard (signature)

- [ ] Finir le parcours de l'envoi de test `…056729` (ligne fausse refusée, infobulles sur PC, signature),
      puis contrôler le PDF signé.
- [ ] Mail d'invitation Zoho : aujourd'hui un seul message (`notes`) pour tous les signataires, avec les
      consignes du locataire, du garant et du bailleur. Le séparer : un message personnel par signataire
      (piste : `private_notes` de chaque action Zoho, à vérifier sur un brouillon).
- [ ] Mail Zoho reçu : « Guilhem Gerbault de None vous demande de signer Bail de location - … de None ».
      « None » : nom d'organisation vide dans le compte Zoho (probable, à vérifier dans les réglages du
      compte) ou valeur Python `None` passée à l'API ; corriger, et revoir le titre de l'enveloppe
      (`signature_invitation`, « Bail de location - <locataire> »).
- [ ] Relire la synthèse juridique (`~/workspace/media/baux-generateur/juridique/`
      `2026-12-06-cautionnement-signature-electronique-synthese.pdf`, hors git) et lister ce qui manque.
      Points déjà repérés :
      - durée de 8 ans : date de fin écrite dans l'acte et couverture expresse des reconductions et
        renouvellements (art. 2294 ; Cass. 1re civ., 4 octobre 2000) ;
      - preuve de la remise du bail à la caution (bail dans la même enveloppe : à dire dans l'acte ?) ;
      - niveau de signature réellement fourni par l'offre Zoho (simple, avancée, qualifiée) et preuves à
        conserver : certificat d'achèvement, journal, pièces d'identité (avec le PDF signé dans Drive) ;
      - pendant le bail : commandement de payer signifié au garant sous 15 jours (art. 24) ; information
        annuelle avant le 31 mars (art. 2302) et avis de premier incident (art. 2303), par prudence en
        meublé (LMNP, risque de « créancier professionnel ») ; fiche patrimoine et revenus du garant
        (art. 2300).
- [ ] PDF signé rangé dans Drive (avec le certificat d'achèvement) et statut `Signé` dans Notion.
- [ ] Annulation d'une enveloppe par la CLI (aujourd'hui : `POST /requests/{id}/recall` à la main).
- [ ] Retirer le contrat Visale des annexes du bail (texte `{{DOC_VISA}}` et clause Visale qui le dit
      « joint en annexe »).

## Prochaines étapes

- [ ] Redéployer la Lambda : 3 paramètres SSM + droit IAM (README), zip sans secret, déclencheur quotidien
      à 22 h (l'ancienne Lambda ne fonctionne plus).
- [ ] Supprimer `~/.config/baux-generateur/token.pickle` (converti en `token.json`).
- [ ] Notion : une `{DATE_FIN}` vaut « 31 juin 2025 » (date inexistante, ligne rejetée si une action y est
      cochée) ; une ligne a 2025 coché dans `ANNEES` alors que l'arrivée est en 2026.
- [ ] Modèle de quittance (optionnel) : « au {{JOUR_FIN_QUITTANCE}} » au lieu de « au {{NOMBRE_JOUR_MOIS}} »
      (fin réelle le mois du départ) ; « le 8 » → `{{JOUR_EMISSION_QUITTANCE}}`.
- [ ] Lambda (optionnel) : ne traiter que la page Notion qui a déclenché l'appel.
- [ ] `docs/architecture.md` en anglais pour le repo public (optionnel).

## Décisions

- Architecture hexagonale ; le domaine ne dépend de rien sauf `num2words` (montants en lettres = règle
  métier, art. 2297 C. civ. ; lib plutôt que conversion réécrite, choix de Guilhem le 2026-12-06) ; l'infrastructure n'importe de l'application que
  les ports et les messages (vérifié par test). Builders, Strategy par type de bail, port de logging :
  écartés (raisons dans `docs/architecture.md` §6).
- Règles métier dans le domaine : prorata unique, date d'émission des quittances (le 8), textes
  juridiques et choix des clauses, texte du mail au locataire. Nommage des fichiers Drive : adaptateur
  (sérialisation, pas règle métier).
- Formats : montants « 1048,50 » ; surfaces et volumes = nombres dans Notion, unité dans le modèle ;
  montants en lettres calculés (`num2words`), plus saisis dans Notion.
- Mapper Notion strict : type de bail et garantie obligatoires, aucune interprétation d'un champ vide.
- Secrets : `.env` et `token.json` locaux lus par la CLI ; SSM pour la Lambda ; jeton Google en JSON.
- Regénérer un document le remplace dans Drive (même ID, historique Drive) ; les doublons vont à la
  corbeille. Raison : un seul fichier par document, condition de l'envoi en signature (2026-12-06).
- Identifiants Notion/Drive de `src/conf/info_apis.py` publiés : rien n'est partagé par lien.
- Publication : un seul commit (état final vérifié contre toutes les données réelles de Notion), auteur en
  adresse GitHub masquée. Raison : un historique purgé par motifs avait laissé un reste d'adresse.

## Écarté

- Mois en minuscule dans les dates et « 1er » ; volumes de deux chambres (~1,6 m de hauteur) ; virgule
  finale d'une `{LOCALISATION}` ; retouches cosmétiques des modèles.
- Renommer `entrypoints/` en `adapters/driving` : nom courant et clair, renommage sans effet.
