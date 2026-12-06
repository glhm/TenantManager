# Architecture : baux-generateur

Document de conception du refactoring (branche `refacto/domain`, partie de `dev-rework-small-pieces`).
Objectif : un code présentable en entretien, maintenable, avec de **vrais objets métier** sur lesquels
itérer pour ajouter des fonctionnalités.

## 1. Ce que fait le système

À partir des bases Notion (Locataires, Biens, Chambres, Garants, Loyers), il :

1. génère le **bail** (et l'**acte de caution** si le garant est une personne physique) ;
2. génère l'**attestation de dépôt de garantie** et les **quittances** mensuelles des années demandées ;
3. **envoie** par mail la quittance du mois en cours quand on le demande dans Notion (Lambda AWS).

Les demandes viennent de cases à cocher Notion : `ActiverGeneration`, `ActiverGenerationQuittances`,
`EnvoyerQuittance` (avec `EnvoiQuittanceResult` = `Reinit`), et le résultat de l'envoi est réécrit dans
`EnvoiQuittanceResult` (`Success` / `Failure`).

## 2. Couches et règle de dépendance

```
entrypoints  →  infrastructure  →  application  →  domain
(cli, lambda,   (Notion, Google    (use cases,      (entités, value objects,
 composition)    Docs/Drive, Gmail) ports)           règles métier)
```

Les flèches pointent vers l'intérieur. Le domaine n'importe rien du projet, et aucune bibliothèque hors
`num2words` (montants « en toutes lettres », qui font foi en cas d'écart : règle métier) ; l'application
n'importe que le domaine ; seule la *composition root* (`entrypoints/composition.py`) connaît toutes les classes concrètes.

À l'exécution, l'application appelle l'infrastructure, mais seulement à travers ses ports ; l'infrastructure
n'appelle jamais un use case. Dans le code, la flèche est inversée : un adaptateur importe le port qu'il
implémente (inversion de dépendance). `entrypoints/` contient les adaptateurs pilotants (CLI, Lambda), qui
déclenchent les use cases ; `infrastructure/` les adaptateurs pilotés (Notion, Google, Gmail, Zoho Sign, INSEE, horloge).
`tests/unit/test_architecture.py` vérifie ces règles, dont : l'infrastructure n'importe de l'application
que `ports` et `messages`.

Test pour savoir où va un morceau de code :

| Question | Couche |
|---|---|
| Change-t-il si la loi ou une règle de calcul change (prorata, durée d'un bail étudiant) ? | `domain/` |
| Change-t-il si j'ajoute une fonctionnalité (relance d'impayé, signature électronique) ? | `application/` |
| Change-t-il si je remplace Notion par Postgres ou Google Docs par un moteur PDF ? | `infrastructure/` |
| Est-ce du câblage ou de la lecture de configuration ? | `entrypoints/` |

`application/` ne contient **que** des use cases, leurs ports et leurs messages d'entrée/sortie.
Pas de `dtos/`, `mappers/` ou `helpers/` : c'est ce qui en ferait un fourre-tout.

## 3. Modèle du domaine

La ligne « Locataires » de Notion est en réalité un **bail** : elle porte les dates, le type, la garantie,
le loyer et la chambre. Le locataire (la personne) n'en est qu'une partie. D'où l'agrégat :

```
Lease (agrégat racine)
├── Tenant              personne : nom, mail, téléphone, naissance
├── Property            le bien (description légale, surface habitable typée)
├── Room                la chambre louée (surface et volume typés)
├── Rent                loyer hors charges + Charges (6 postes) ; total = somme
├── LeaseType           FURNISHED (1 an, reconduction tacite) | STUDENT (9 mois, pas de reconduction)
├── Period              occupation : arrivée → départ (inclus, départ optionnel)
├── contractual_end     date de fin écrite au contrat (vraie date, postérieure à l'arrivée)
└── Guarantor?          PhysicalGuarantor | VisaleGuarantor (ou aucun)
```

Value objects : `Money` (Decimal, arrondi au centime ROUND_HALF_UP), `Area` / `Volume` (m², m³), `Month` (année + mois, nombre de
jours réel, années bissextiles comprises), `Period`, `RentShare` (part loyer + part charges d'un mois).

Comportements portés par le domaine (et non plus par les use cases ou les mappers) :

- `Lease.security_deposit` : deux loyers hors charges (clause du bail) ;
- `Lease.first_month_share` / `amount_due_at_signing` : prorata du mois d'entrée + dépôt de garantie ;
- `Lease.receipt_for(month)` / `receipts_for_year(year)` : l'échéancier des quittances ;
- `Lease.months_after_departure(year)` : les mois pour lesquels une quittance ne doit plus exister ;
- `Guarantor.requires_caution_act()` : polymorphisme au lieu de tests `isinstance` dispersés ;
- `Receipt.issue_date` : les quittances sont émises le 8 du mois (loyer payable avant le 5) ;
- `ContractClauses.for_lease` / `ReceiptDetail.for_receipt` : quelle clause s'applique selon le type de
  bail, la garantie et le mois. Les textes juridiques sont dans `domain/legal_texts.py` : ils changent
  avec la loi ou la pratique contractuelle, pas avec l'outil de rendu. Les `{{NOM}}` qu'ils contiennent
  sont une convention du bailleur pour noter des emplacements, remplis au rendu ;
- `SignaturePlan.for_lease(lease, landlord)` (`domain/signature.py`) : l'enveloppe de signature
  électronique. Signataires et ordre (locataire et garant physique d'abord, bailleur en dernier),
  vérification (SMS si un numéro est connu, sinon mail), pièce d'identité exigée (locataire, garant), et
  pour chaque document qui paraphe et qui signe (bail, acte de caution, annexes du bien). La position des
  champs sur les pages est un détail de l'adaptateur. `PhoneNumber` lit les formats saisis dans Notion ;
- `receipt_cover_letter` (`domain/correspondence.py`) : objet et corps du mail qui accompagne la quittance,
  décidés par le bailleur, indépendants du moyen d'envoi. L'alerte d'erreur au bailleur reste dans
  l'application (exploitation).

**Une seule formule de prorata.** L'ancien code avait trois branches (premier mois, mois plein, dernier
mois). Le domaine calcule l'intersection entre la période d'occupation et le mois : la part due vaut
`montant × jours occupés / jours du mois`. Les trois cas en découlent, ainsi que le cas « arrivée et
départ dans le même mois » que l'ancien code calculait faux. Le total d'une part est la somme de la part
loyer et de la part charges, pour que la quittance soit toujours cohérente au centime.

## 4. Application

Ports (classes abstraites : un adaptateur ou un faux de test qui oublie une méthode échoue dès
l'instanciation) :

| Port | Rôle | Adaptateur |
|---|---|---|
| `LeaseRepository` | charger les baux avec une demande en attente, enregistrer le résultat d'un envoi (quittance, signature : statut et ID de l'enveloppe) | Notion |
| `DocumentRenderer` | produire le PDF d'un document (bail, caution, attestation, quittance) | Google Docs |
| `DocumentArchive` | ranger, retrouver, supprimer, télécharger les documents ; donner les annexes du bien (diagnostics, notice) | Google Drive |
| `Mailer` | envoyer un mail | Gmail |
| `EnvelopeSender` | créer l'enveloppe de signature (`SignatureEnvelope` : PDF + `SignaturePlan`), poser les champs, l'envoyer ou la laisser en brouillon | Zoho Sign |
| `RentIndexSource` | les derniers IRL publiés ; `reference_index` (domaine) choisit le dernier paru le jour de la génération, cité par le bail et l'acte | INSEE (service SDMX de la BDM, sans clé) |
| `Clock` | la date du jour (quittance du mois en cours, IRL de référence) | horloge système |

Use cases : `GenerateLeaseDocuments`, `GenerateReceipts`, `SendMonthlyReceipt`, `RequestLeaseSignature`,
orchestrés par `ProcessPendingRequests`, qui traduit les cases à cocher en commandes et isole les erreurs
bail par bail (un bail incomplet n'empêche pas les autres d'être traités).

`RequestLeaseSignature` envoie ce qui est déjà rangé (bail, acte) plus les annexes du bien, jamais un
nouveau rendu ; refuse une enveloppe déjà envoyée (identifiant connu) ; enregistre « Envoyé » + identifiant
ou « Échec ». En brouillon, rien n'est enregistré. La signature est un mode à part de
`ProcessPendingRequests` (`--signature`), jamais déclenché par la génération ni par la Lambda.

Les use cases ne connaissent ni les IDs Google, ni les noms de fichiers, ni les placeholders : ils disent
« rends la quittance de mars pour ce bail » et « range-la ».

## 5. Infrastructure

- `notion/schema.py` : **tous** les noms de propriétés Notion à un seul endroit, vérifiés contre le schéma
  réel par un test. (La branche `small-pieces` lisait des noms qui n'existent pas dans le vrai Notion.)
- `notion/mappers.py` : pages Notion → objets du domaine. C'est le seul endroit qui sait que le mois
  d'arrivée est un texte français et le mois de départ un nombre. Aucune interprétation métier d'un champ
  vide : type de bail et garantie doivent être renseignés, sinon la ligne est rejetée.
- `google/templates.py` : objets du domaine → placeholders des modèles Google Docs (traduction et
  formatage uniquement, les clauses viennent du domaine). Les valeurs contenant des placeholders (`{{NOM_GARANT}}` dans la clause de caution, les prorata dans les
  paragraphes de quittance) sont développées en Python : le résultat ne dépend plus de l'ordre des requêtes
  envoyées à Google. Un test vérifie que chaque placeholder des 4 modèles réels est couvert.
- `google/drive_archive.py` + `naming.py` : arborescence Drive (dossier des baux ;
  `<bien>/<année>/Recettes/AT` pour les quittances) et convention de nommage, inchangée pour rester
  compatible avec l'existant. L'identité d'une quittance (bail, mois, date d'émission, montants) est du
  domaine ; sa sérialisation en nom de fichier est un détail de stockage, donc de l'adaptateur.
  Annexes du bien : IDs Drive dans `src/conf/info_apis.py` (`MAP_PAGE_NOTION_BIEN_TO_ANNEXES`), lus tels
  quels ; un nouveau diagnostic se dépose par « Gérer les versions » (même ID).
- `zoho/` : `client.py` (HTTP, jeton OAuth renouvelé en mémoire, erreurs Zoho traduites),
  `layout.py` (le seul endroit qui connaît la mise en page : coordonnées mesurées du bail et de l'acte,
  pourcentages pour les annexes de toutes tailles ; refuse un acte dont le nombre de pages a changé),
  `envelope_sender.py` (brouillon → champs → envoi ; en cas d'échec, l'erreur nomme le brouillon laissé dans
  Zoho). Le *quoi* (qui paraphe, qui signe) vient du `SignaturePlan` du domaine, le *où* de `layout.py`.

## 6. Patterns retenus, et ceux écartés

Retenus, parce qu'ils résolvent un problème réel ici :

- **Ports & Adapters / Repository** : 3 systèmes externes, 2 points d'entrée, tests sans toucher aux vrais
  locataires.
- **Aggregate + Value Objects** : invariants au même endroit (un bail a une chambre, un loyer, une date
  d'arrivée ; un montant est arrondi au centime une fois pour toutes).
- **Polymorphisme sur le garant** : Visale et caution physique n'exigent pas les mêmes documents.
- **Mapper / Factory** : construction de l'agrégat depuis 5 bases Notion, avec rejet explicite des lignes
  incomplètes.
- **Composition Root + injection par constructeur** : un seul endroit câble les dépendances.
- **Pattern matching (`match`) plutôt qu'un Visitor** pour les placeholders par type de garant : la
  hiérarchie est fermée et l'opération vit dans l'infrastructure ; `match` est l'idiome Python.

Écartés :

- **Builder** sur chaque entité (branche `small-pieces`) : en Python, une dataclass gelée avec arguments
  nommés et validation dans `__post_init__` fait la même chose.
- **Strategy par type de bail** (branche `rework-a`) : la seule différence métier est une donnée (durée,
  reconduction). Un `Enum` qui porte ces données suffit ; on passera à une Strategy le jour où le
  comportement divergera.
- **Strategy par type de mois** pour les quittances : remplacée par une formule unique (section 3).
- **Port de logging** (branche `rework-a`) : le module `logging` est déjà une abstraction.
- **Services de domaine sans contenu** (`TenantService`, `FinancialsService`).

## 7. Tests

1. **Domaine** : tests unitaires purs (prorata, échéancier, bissextile, départ, dépôt de garantie).
2. **Application** : use cases avec des faux en mémoire qui implémentent les ports (pas de `mock.patch`
   sur des chemins de modules, qui cassent au premier renommage).
3. **Infrastructure** : mappers sur des pages au format de l'API Notion avec les **vrais** noms de
   propriétés (données fictives) ; couverture des placeholders des modèles réels ; noms de fichiers.

## 8. Changements de comportement assumés (par rapport à `dev`)

- Février compte 29 jours les années bissextiles (l'ancien code comptait toujours 28).
- Regénérer les quittances d'un mois remplace les anciennes au lieu de créer des doublons (les doublons
  faisaient échouer l'envoi : « plusieurs fichiers trouvés »). De même, regénérer le bail, l'acte de
  caution ou l'attestation remplace le fichier existant (même ID Drive, ancienne version dans l'historique
  Drive) ; les doublons laissés par l'ancien code partent à la corbeille.
- La suppression des quittances postérieures au départ fonctionne aussi pour les mois 1 à 9 (la regex de
  l'ancien code ne les trouvait pas).
- Arrivée et départ dans le même mois : la quittance est calculée sur les jours réellement occupés.
- Montants dans les documents : virgule décimale, deux décimales, pas de séparateur de milliers
  (`1048,50`) au lieu d'un mélange `320` / `640.0`. L'unité (€, euros) est écrite dans le modèle.
- Surfaces et volumes : Notion ne contient que des nombres (`10,07`), le code les écrit avec une virgule
  et le modèle porte l'unité (`m²`, `m³`). Une valeur avec unité ou illisible fait rejeter la ligne.
- `{{DATE_CONTRAT}}` utilise l'année d'arrivée (l'ancien code prenait la première année cochée dans
  `ANNEES`).
- Les textes Notion composés de plusieurs segments (mise en forme) sont lus en entier, pas seulement le
  premier segment.
- Nouveau placeholder disponible `{{JOUR_FIN_QUITTANCE}}` : le modèle de quittance affiche aujourd'hui
  « au {{NOMBRE_JOUR_MOIS}} », donc la fin du mois, même le mois du départ.
- Une erreur Google (copie, remplissage, export) n'est plus avalée : elle remonte, le bail concerné est
  signalé en erreur et les autres sont traités. La copie temporaire du modèle est toujours supprimée.
- Une ligne Notion incomplète est rejetée avec un message précis ; si elle attendait l'envoi de sa
  quittance, le bailleur reçoit une alerte et le statut passe à `Failure`.
- « Le mois en cours » est calculé à l'heure de Paris (la Lambda tourne en UTC).
- Le statut d'envoi est écrit dans Notion par nom d'option (`Success`, `Failure`) au lieu d'IDs en dur.
- La pièce jointe du mail porte l'extension `.pdf`.
- `{DATE_FIN}` est lue comme une vraie date (« 28 février 2026 », « 1er mars 2026 », « 28/02/2026 »,
  casse et accents tolérés) et réécrite au même format que la date de début. Une date inexistante
  (« 31 juin 2025 ») ou antérieure à l'arrivée fait rejeter la ligne.
- Secrets : en local, `~/.config/baux-generateur/.env` et `token.json` (600) lus par la CLI elle-même ;
  sur la Lambda, SSM Parameter Store (`/baux-generateur/`), plus aucun jeton dans le zip. Le jeton Google
  passe du format pickle au format JSON officiel (conversion automatique, même autorisation). Les secrets
  sont exclus du `repr` de `Settings`.
