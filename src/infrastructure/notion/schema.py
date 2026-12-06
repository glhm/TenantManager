"""Noms des propriétés Notion : le seul endroit du code qui les connaît.

Les noms entre accolades viennent de l'ancienne version, où chaque propriété était recopiée telle
quelle comme placeholder dans les modèles. Un test vérifie ces noms contre le schéma réel.
"""


class Tenants:
    """Base « Locataires » : une ligne = un bail."""

    NAME = "{NOM_LOCATAIRE}"
    EMAIL = "Mail"
    PHONE = "Téléphone"
    BIRTH_DATE = "{DATE_NAISSANCE_LOCATAIRE}"
    BIRTH_PLACE = "{LIEU_NAISSANCE_LOCATAIRE}"

    ARRIVAL_DAY = "{JOUR_ARRIVEE}"
    ARRIVAL_MONTH = "{MOIS_ARRIVEE}"  # texte : « Septembre »
    ARRIVAL_YEAR = "{ANNEE_ARRIVEE}"
    DEPARTURE_DAY = "{JOUR_DEPART}"
    DEPARTURE_MONTH = "{MOIS_DEPART}"  # nombre : 6
    DEPARTURE_YEAR = "{ANNEE_DEPART}"
    CONTRACTUAL_END = "{DATE_FIN}"
    SPECIAL_RENT_CLAUSE = "MENTION_SPECIALE_LOYER"

    LEASE_TYPE = "TypeDeBail"
    GUARANTEE = "Garantie"
    VISALE_NUMBER = "{N_VISALE}"
    VISALE_CONTRACT = "{N_CONTRAT_VISALE}"
    VISALE_ISSUE_DATE = "{DATE_EMISSION_VISALE}"

    PROPERTY = "🏠 Biens"
    ROOM = "🛏️ Chambres"
    RENT = "💲 Loyers"
    GUARANTORS = "🪙 Garants"

    GENERATE_LEASE = "ActiverGeneration"
    GENERATE_RECEIPTS = "ActiverGenerationQuittances"
    RECEIPT_YEARS = "ANNEES"
    SEND_RECEIPT = "EnvoyerQuittance"
    SENDING_STATUS = "EnvoiQuittanceResult"
    SEND_FOR_SIGNATURE = "EnvoyerSignature"
    SIGNATURE_STATUS = "SignatureStatut"
    SIGNATURE_ID = "SignatureId"


class LeaseTypeOptions:
    FURNISHED = "Meuble"
    STUDENT = "Etudiant"


class GuaranteeOptions:
    VISALE = "Visale"
    PHYSICAL = "Physique"


class SendingStatusOptions:
    READY = "Reinit"
    SUCCESS = "Success"
    FAILURE = "Failure"


class SignatureStatusOptions:
    SENT = "Envoyé"
    FAILED = "Échec"
    SIGNED = "Signé"


class Properties:
    """Base « Biens »."""

    ADDRESS = "{ADRESSE_LOGEMENT}"
    DESIGNATION = "{DESIGNATION_BIEN}"
    HOUSING_TYPE = "{TYPE_HABITAT}"
    LEGAL_REGIME = "{REGIME_JURIDIQUE}"
    CONSTRUCTION_DATE = "{DATE_CONSTRUCTION}"
    LIVING_AREA = "{SURFACE_HABITABLE}"
    MAIN_ROOMS = "{NOMBRE_PIECES}"
    OTHER_PARTS = "{AUTRES_PARTIES_LOGEMENT}"
    EQUIPMENT = "{ELEMENTS_EQUIPEMENT_LOGEMENT}"
    COMMON_AREAS = "{ENUMERATION_COMMUNS}"
    HEATING = "{MODALITE_CHAUFFAGE}"
    HOT_WATER = "{MODALITE_EAU}"


class Rooms:
    """Base « Chambres »."""

    NAME = "Nom"
    LOCATION = "{LOCALISATION}"
    AREA = "{SURFACE_CHAMBRE}"
    VOLUME = "{VOLUME_HABITABLE}"


class Guarantors:
    """Base « Garants » (personnes physiques)."""

    NAME = "{NOM_GARANT}"
    ADDRESS = "{ADRESSE_GARANT}"
    BIRTH_DATE = "{DATE_NAISSANCE_GARANT}"
    BIRTH_PLACE = "{LIEU_NAISSANCE_GARANT}"
    EMAIL = "E-mail"
    PHONE = "Téléphone"


class Rents:
    """Base « Loyers »."""

    BASE = "{MONTANT_LOYER}"
    SANITATION = "{ASSAINISSEMENT}"
    WATER = "{EAU}"
    HEATING = "{CHAUFFAGE}"
    ELECTRICITY = "{ELEC}"
    INTERNET = "{WIFI}"
    CLEANING = "{MENAGE}"
    CHARGES_TOTAL = "{MONTANT_CHARGES}"  # formule = somme des six postes
    TOTAL_IN_WORDS = "{MONTANT_TOTAL_LETTRES}"
