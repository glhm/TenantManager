# TenantManager : plan

## Objectif

Générer les baux et quittances depuis Notion (Google Docs/Drive) et envoyer automatiquement les quittances
par Gmail via une Lambda AWS, avec un code présentable en entretien et de vrais objets métier pour itérer.

## État (2026-12-01)

- **v1.0.0** : refactoring terminé (architecture hexagonale, `docs/architecture.md`), 143 tests unitaires.
- Validé en réel sur un locataire fictif : bail, attestation, quittances au prorata, regénération sans
  doublon de quittance, envoi Gmail et statut `Success` écrit dans Notion. Un bail réel regénéré et comparé
  à l'ancienne version : identique hors changements voulus, et un bug de l'ancien code corrigé (date de
  début prise dans la 1re année cochée au lieu de l'année d'arrivée).
- Repo public `glhm/TenantManager` : un seul commit (v1.0.0), sans l'historique d'origine ; l'ancien repo
  `glhm/Baux_Generateur` reste privé et garde tout l'historique.

## Prochaines étapes

- [ ] Redéployer la Lambda : 3 paramètres SSM + droit IAM (README), zip sans secret, déclencheur quotidien
      à 22 h (l'ancienne Lambda ne fonctionne plus).
- [ ] Supprimer `~/.config/baux-generateur/token.pickle` (converti en `token.json`).
- [ ] Décider : remplacer aussi le bail et l'attestation à la regénération (doublons aujourd'hui).
- [ ] Notion : une `{DATE_FIN}` vaut « 31 juin 2025 » (date inexistante, ligne rejetée si une action y est
      cochée) ; une ligne a 2025 coché dans `ANNEES` alors que l'arrivée est en 2026.
- [ ] Modèle de quittance (optionnel) : « au {{JOUR_FIN_QUITTANCE}} » au lieu de « au {{NOMBRE_JOUR_MOIS}} »
      (fin réelle le mois du départ) ; « le 8 » → `{{JOUR_EMISSION_QUITTANCE}}`.
- [ ] `{MONTANT_TOTAL_LETTRES}` saisi à la main : le vérifier ou le générer.
- [ ] Lambda (optionnel) : ne traiter que la page Notion qui a déclenché l'appel.
- [ ] `docs/architecture.md` en anglais pour le repo public (optionnel).

## Décisions

- Architecture hexagonale ; le domaine ne dépend de rien ; l'infrastructure n'importe de l'application que
  les ports et les messages (vérifié par test). Builders, Strategy par type de bail, port de logging :
  écartés (raisons dans `docs/architecture.md` §6).
- Règles métier dans le domaine : prorata unique, date d'émission des quittances (le 8), textes
  juridiques et choix des clauses, texte du mail au locataire. Nommage des fichiers Drive : adaptateur
  (sérialisation, pas règle métier).
- Formats : montants « 1048,50 » ; surfaces et volumes = nombres dans Notion, unité dans le modèle.
- Mapper Notion strict : type de bail et garantie obligatoires, aucune interprétation d'un champ vide.
- Secrets : `.env` et `token.json` locaux lus par la CLI ; SSM pour la Lambda ; jeton Google en JSON.
- Identifiants Notion/Drive de `src/conf/info_apis.py` publiés : rien n'est partagé par lien.
- Publication : un seul commit (état final vérifié contre toutes les données réelles de Notion), auteur en
  adresse GitHub masquée. Raison : un historique purgé par motifs avait laissé un reste d'adresse.

## Écarté

- Mois en minuscule dans les dates et « 1er » ; volumes de deux chambres (~1,6 m de hauteur) ; virgule
  finale d'une `{LOCALISATION}` ; retouches cosmétiques des modèles.
- Renommer `entrypoints/` en `adapters/driving` : nom courant et clair, renommage sans effet.
