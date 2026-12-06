"""Position des champs Zoho Sign sur les pages : le seul endroit qui connaît la mise en page des modèles.

Unités Zoho : points PDF, origine en haut à gauche, pages numérotées à partir de 0.

Bail et acte (modèles Google Docs, A4 595 x 842), mesurés sur un bail réel avec pdfplumber puis validés
par une enveloppe signée (2026-12-06) :
- texte jusqu'à y 762, numéro de page en bas à droite (x 511-523, y 793-804) : paraphes à y 768, à
  gauche du numéro ;
- page de signature du bail (saut de page avant) : intitulés « Signature du Bailleur / du Preneur / du
  garant » à y 74 / 175 / 277 ;
- acte (2 pages, saut de page avant l'article 22-1, mesuré le 2026-12-06) : la mention de la caution,
  8 lignes numérotées en 9 pt, finit à y 396 ; la zone vide réservée aux champs de saisie va jusqu'à la
  légende (y 599) ; « Signature de la caution : » à y 643. Une ligne ne passe jamais à la ligne (longueur
  bornée par le domaine), donc ces positions ne bougent pas.
Annexes (diagnostics, notice) : PDF de toutes tailles, donc positions en pourcentage de la page.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from src.domain.signature import EnvelopePart, PartSigning, SignaturePlan, SignerRole

TENANT, GUARANTOR, LANDLORD = SignerRole.TENANT, SignerRole.GUARANTOR, SignerRole.LANDLORD

Box = Tuple[float, float, float, float]  # x, y, largeur, hauteur

INITIAL_Y = 768
INITIAL_X = {TENANT: 330, GUARANTOR: 385, LANDLORD: 440}
INITIAL_SIZE = (48, 26)

# Pages mesurées : la mention et l'encart de l'acte ne sont justes que si l'acte a exactement 2 pages.
MEASURED_PAGES = {EnvelopePart.CAUTION_ACT: 2}

BLOCK_TOP = {
    EnvelopePart.LEASE: {LANDLORD: 74, TENANT: 175, GUARANTOR: 277},
    EnvelopePart.CAUTION_ACT: {GUARANTOR: 643},
}

# Mention de la caution : un champ de saisie par ligne, sous le bloc imprimé. Le texte tapé s'écrit en bleu
# (la légende de l'acte le dit) et Zoho refuse une ligne qui n'est pas celle attendue.
MENTION_FIRST_Y = 404
MENTION_PITCH = 24
MENTION_FIELD = (72, 451, 20)  # x, largeur, hauteur
MENTION_TEXT = {"text_property": {"is_fixed_width": True, "font_size": 9, "font_color": "1F4E9F"}}

# Notice d'information (US Letter 612 x 792) : paraphes à x 430 / 485, y 745, ramenés en pourcentage.
ANNEX_INITIAL_X_PCT = {TENANT: 70.3, GUARANTOR: 79.2}
ANNEX_INITIAL_Y_PCT = 94.1
ANNEX_INITIAL_SIZE_PCT = (7.8, 3.3)

# Date de signature : remplie par Zoho, non modifiable. Le nom du signataire est écrit dans le modèle, sur
# la ligne de l'intitulé (un champ Nom en lecture seule reste vide chez Zoho, constaté le 2026-12-06).
LOCKED_DATE = {"text_property": {"is_fixed_width": True, "font_size": 9, "is_read_only": True}}

# Libellés des champs. Le nom du champ (`_Placer._name`), affiché par l'app mobile dans le champ vide, part
# de ce libellé : l'app n'affiche pas les infobulles.
LABELS = {
    "Signature": "Signature",
    "Initial": "Paraphe",
    "Date": "Date",
    "Textfield": "Texte",
    "Attachment": "Pièce d'identité (recto verso)",
}

GROUPS = ("image_fields", "text_fields", "date_fields", "file_fields")
_GROUP_OF = {
    "Signature": "image_fields",
    "Initial": "image_fields",
    "Date": "date_fields",
    "Textfield": "text_fields",
    "Attachment": "file_fields",
}

# Infobulles : sans elles, Zoho affiche « Charger une pièce jointe » et « Entrez votre initiale. ».
ID_TOOLTIP = "Chargez votre pièce d'identité (carte d'identité ou passeport, recto verso)"
INITIAL_TOOLTIP = "Entrez vos initiales."


@dataclass(frozen=True)
class PlacedDocument:
    """Un document tel que Zoho l'a reçu : son identifiant et son nombre de pages."""

    part: EnvelopePart
    document_id: str
    total_pages: int


Fields = Dict[SignerRole, Dict[str, List[Dict[str, Any]]]]


def fields_for(plan: SignaturePlan, documents: Sequence[PlacedDocument], action_ids: Dict[SignerRole, str]) -> Fields:
    """Champs de chaque signataire, groupés comme l'attend Zoho (`actions[].fields`)."""
    fields: Fields = {s.role: {group: [] for group in GROUPS} for s in plan.signers}
    for index, document in enumerate(documents):
        part = plan.part(document.part)
        if part is None:
            raise ValueError(f"Document sans règle de signature : {document.part.value}")
        expected = MEASURED_PAGES.get(document.part)
        if expected is not None and document.total_pages != expected:
            raise ValueError(f"{document.part.value} de {document.total_pages} pages au lieu de {expected} : "
                             "mise en page changée, positions des champs à remesurer")
        placer = _Placer(document, index, action_ids, fields)
        _initials(placer, part)
        for role in part.signed_by:
            if part.mention is not None:
                placer.mention(role, part.mention.lines)
            placer.block(role, BLOCK_TOP[document.part][role], role in part.identity_document_by)
    return fields


def _initials(placer: _Placer, part: PartSigning) -> None:
    pages = placer.document.total_pages - (0 if part.initials_on_last_page else 1)
    for page in range(pages):
        for role in part.initialled_by:
            if part.part is EnvelopePart.ANNEX:
                width, height = ANNEX_INITIAL_SIZE_PCT
                placer.add_relative(role, "Initial", page, (ANNEX_INITIAL_X_PCT[role], ANNEX_INITIAL_Y_PCT, width, height),
                                    description_tooltip=INITIAL_TOOLTIP)
            else:
                placer.add(role, "Initial", page, (INITIAL_X[role], INITIAL_Y, *INITIAL_SIZE),
                           description_tooltip=INITIAL_TOOLTIP)


class _Placer:
    def __init__(self, document: PlacedDocument, index: int, action_ids: Dict[SignerRole, str], fields: Fields) -> None:
        self.document = document
        self._index = index
        self._action_ids = action_ids
        self._fields = fields

    def block(self, role: SignerRole, top: float, with_attachment: bool) -> None:
        """Encart sous l'intitulé (qui porte le nom du signataire) : pièce jointe au bout de la ligne de
        l'intitulé, signature en pleine largeur (une signature tapée s'élargit avec le nom), date dessous."""
        page = self.document.total_pages - 1
        if with_attachment:
            self.add(role, "Attachment", page, (470, top - 8, 30, 24), description_tooltip=ID_TOOLTIP)
        self.add(role, "Signature", page, (72, top + 16, 451, 40))
        self.add(role, "Date", page, (455, top + 60, 70, 16), date_format="dd/MM/yyyy", **LOCKED_DATE)

    def mention(self, role: SignerRole, lines: Sequence[str]) -> None:
        """Champs obligatoires où le signataire recopie la mention, une ligne par champ, avant de signer.
        Le nom du champ (« Ligne 1 ») s'affiche dans le champ vide ; la ligne est aussi en infobulle."""
        page = self.document.total_pages - 1
        x, width, height = MENTION_FIELD
        for number, line in enumerate(lines, start=1):
            y = MENTION_FIRST_Y + (number - 1) * MENTION_PITCH
            self.add(role, "Textfield", page, (x, y, width, height), field_label=f"Ligne {number}",
                     field_name=f"Ligne {number}", description_tooltip=line,
                     validation=exact_copy(line, number), **MENTION_TEXT)

    def add(self, role: SignerRole, kind: str, page: int, box: Box, **extra: Any) -> None:
        # Points entiers : Zoho refuse 288.0 ou 329.4 (« You have entered too many characters », code 9011).
        x, y, width, height = (round(value) for value in box)
        self._append(role, kind, page, {"x_coord": x, "y_coord": y, "abs_width": width, "abs_height": height}, extra)

    def add_relative(self, role: SignerRole, kind: str, page: int, box: Box, **extra: Any) -> None:
        x, y, width, height = box
        self._append(role, kind, page, {"x_value": x, "y_value": y, "width": width, "height": height}, extra)

    def _name(self, role: SignerRole, kind: str, page: int) -> str:
        """Nom unique dans l'enveloppe, lisible par le signataire : l'app l'affiche dans le champ vide."""
        if kind == "Attachment":  # une seule par signataire
            return f"Pièce d'identité du {role.value} (recto verso)"
        part = self.document.part.value
        return f"{LABELS[kind]} du {role.value}, {part} n° {self._index + 1}, page {page + 1}"

    def _append(self, role: SignerRole, kind: str, page: int, position: Dict[str, float],
                extra: Dict[str, Any]) -> None:
        field: Dict[str, Any] = {
            "field_type_name": kind,
            "field_label": LABELS[kind],
            "field_name": self._name(role, kind, page),
            "document_id": self.document.document_id,
            "action_id": self._action_ids[role],
            "page_no": page,
            "is_mandatory": True,
            **position,
            **extra,
        }
        self._fields[role][_GROUP_OF[kind]].append(field)


_SPACE = r"\s"  # espace, tabulation, et espaces insécables pour le moteur JavaScript de Zoho
_APOSTROPHE = "['\u2019]"
_REGEX_SPECIAL = set("\\^$.|?*+()[]{}/")
# Limites de Zoho mesurées le 2026-12-06 (au-delà : « too many characters », code 9011).
REGEX_MAX = 255
ERROR_MESSAGE_MAX = 100


def exact_copy(line: str, number: int) -> Dict[str, str]:
    """Validation Zoho (`validation_type` CUSTOM) : la ligne exacte, accents, majuscules et ponctuation
    compris. Tolère ce qui ne change pas le texte : espaces en trop, apostrophe typographique (mise d'office
    par les téléphones), guillemets recopiés avec la ligne, espace absente avant « : »."""
    pattern: List[str] = []
    for char in line:
        if char.isspace():
            if not pattern or pattern[-1] != _SPACE + "+":
                pattern.append(_SPACE + "+")
        elif char in "'\u2019":
            pattern.append(_APOSTROPHE)
        else:
            if char in ":;!?" and pattern and pattern[-1] == _SPACE + "+":
                pattern[-1] = _SPACE + "*"
            pattern.append("\\" + char if char in _REGEX_SPECIAL else char)
    regex = f'^{_SPACE}*[«"]?{_SPACE}*{"".join(pattern)}{_SPACE}*[»"]?{_SPACE}*$'
    message = f"Recopiez la ligne {number} exactement, accents et ponctuation compris."
    if len(regex) > REGEX_MAX or len(message) > ERROR_MESSAGE_MAX:
        raise ValueError(f"Validation de la ligne {number} trop longue pour Zoho ({len(regex)} caractères)")
    return {"validation_type": "CUSTOM", "validation_regex": regex, "validation_error_message": message}


def initial_count(fields: Fields, role: SignerRole, document_id: Optional[str] = None) -> int:
    """Nombre de paraphes d'un signataire (sur un document, ou sur toute l'enveloppe)."""
    return sum(
        1
        for f in fields[role]["image_fields"]
        if f["field_type_name"] == "Initial" and (document_id is None or f["document_id"] == document_id)
    )
