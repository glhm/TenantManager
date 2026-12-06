# TenantManager (dossier local : baux-generateur)

Génère les baux, actes de caution, attestations de dépôt et quittances de Guilhem depuis Notion (Google
Docs/Drive) et envoie chaque mois la quittance par Gmail via une Lambda AWS.

- Plan et état d'avancement : `PLAN.md` (à tenir à jour).
- Médias lourds (exports, données) : `~/workspace/media/baux-generateur/`, hors git.
  Toujours y accéder par ce chemin absolu, y compris depuis un worktree.

## Repo

- GitHub : `glhm/TenantManager` (**public**), branche `main`. Ancien repo `glhm/Baux_Generateur` : privé,
  archive de l'historique d'origine.
- Repo public : aucune donnée réelle (nom, adresse, mail, capture) dans le code, les tests, les commits ou
  les images ; toujours des valeurs inventées.

## Fonctionnement

- Architecture hexagonale, détaillée dans `docs/architecture.md` (à lire avant de modifier le code) :
  `src/domain` (agrégat `Lease`, value objects, règles métier, textes juridiques ; seule dépendance : `num2words`),
  `src/application` (ports + use cases), `src/infrastructure` (adaptateurs pilotés : Notion, Google
  Docs/Drive, Gmail, Zoho Sign, IRL de l'INSEE, horloge), `src/entrypoints` (adaptateurs pilotants : CLI, Lambda, composition root).
  `tests/unit/test_architecture.py` vérifie la règle de dépendance.
- Données : bases Notion (Locataires = un bail par ligne, Biens, Chambres, Garants, Loyers). Tous les noms
  de propriétés sont dans `src/infrastructure/notion/schema.py`, vérifiés contre `tests/fixtures/notion_schema.json`.
  La requête SQL du connecteur Notion peut renvoyer des valeurs périmées : l'API Notion fait foi.
- Documents : 4 modèles Google Docs (bail, caution, attestation de dépôt, quittance) ; leur contrat de
  placeholders est `TEMPLATE_PLACEHOLDERS` dans `src/infrastructure/google/templates.py`.
- Points d'entrée : `python main.py` (tout) / `--envoi-seulement` ; Lambda `main.lambda_handler` (envois).
- Tests : `python -m pytest` (unitaires, sans réseau). Build Lambda : `scripts/build_lambda_zip.py`.
- Une ligne Notion de test « TEST Locataire FICTIF » (adresse mail de Guilhem) sert aux essais réels.

## Règles

- **Données réelles** : les bases Notion et les envois Gmail touchent de vrais locataires.
  Ne jamais lancer un use case qui écrit dans Notion, crée des documents ou envoie un mail sans l'accord
  explicite de Guilhem. Pour un essai, ne laisser cochée que la ligne de test.
- **Secrets** : `~/.config/baux-generateur/.env` et `token.json` (600), lus par le programme lui-même ;
  SSM Parameter Store pour la Lambda. Ne jamais les lire, les afficher ni les commiter.
- Dépendances : `requirements.txt` (prod), `requirements-dev.txt` (tests).
