"""Position des champs Zoho Sign sur les pages : le seul endroit qui connaît la mise en page des modèles.

Unités Zoho : points PDF, origine en haut à gauche, pages numérotées à partir de 0.

Bail et acte (modèles Google Docs, A4 595 x 842), mesurés sur un bail réel avec pdfplumber puis validés
par une enveloppe signée (2026-12-06) :
- texte jusqu'à y 762, numéro de page en bas à droite (x 511-523, y 793-804) : paraphes à y 768, à
  gauche du numéro ;
- page de signature du bail (saut de page avant) : intitulés « Signature du Bailleur / du Preneur / du
  garant » à y 74 / 175 / 277 ;
- acte (2 pages, saut de page avant l'article 22-1, mesuré le 2026-12-06) : la mention de la caution, en
  10 pt, imprime une ligne tous les 41,4 points à partir de y 276, chacune suivie d'une ligne vide où le
  garant la recopie ; toujours 8 lignes (complétées par des lignes vides), donc « Signature de la
  caution : » reste à y 607.

Annexes (diagnostics, notice) : PDF de toutes tailles, donc positions en pourcentage de la page.
"""
from __future__ import annotations

from dataclasses import dataclass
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
    EnvelopePart.CAUTION_ACT: {GUARANTOR: 607},
}

# Mention de la caution : un champ de saisie sous chaque ligne imprimée, avec la ligne en infobulle.
MENTION_FIRST_Y = 288
MENTION_LINE_PITCH = 41.4
MENTION_FIELD = (72, 451, 20)  # x, largeur, hauteur
MENTION_TEXT = {"text_property": {"is_fixed_width": True, "font_size": 10}}

# Notice d'information (US Letter 612 x 792) : paraphes à x 430 / 485, y 745, ramenés en pourcentage.
ANNEX_INITIAL_X_PCT = {TENANT: 70.3, GUARANTOR: 79.2}
ANNEX_INITIAL_Y_PCT = 94.1
ANNEX_INITIAL_SIZE_PCT = (7.8, 3.3)

# Date de signature : remplie par Zoho, non modifiable. Le nom du signataire est écrit dans le modèle, sur
# la ligne de l'intitulé (un champ Nom en lecture seule reste vide chez Zoho, constaté le 2026-12-06).
LOCKED_DATE = {"text_property": {"is_fixed_width": True, "font_size": 9, "is_read_only": True}}

GROUPS = ("image_fields", "text_fields", "date_fields", "file_fields")
_GROUP_OF = {
    "Signature": "image_fields",
    "Initial": "image_fields",
    "Date": "date_fields",
    "Textfield": "text_fields",
    "Attachment": "file_fields",
}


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
                placer.add_relative(role, "Initial", page, (ANNEX_INITIAL_X_PCT[role], ANNEX_INITIAL_Y_PCT, width, height))
            else:
                placer.add(role, "Initial", page, (INITIAL_X[role], INITIAL_Y, *INITIAL_SIZE))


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
            self.add(role, "Attachment", page, (470, top - 8, 30, 24))
        self.add(role, "Signature", page, (72, top + 16, 451, 40))
        self.add(role, "Date", page, (455, top + 60, 70, 16), date_format="dd/MM/yyyy", **LOCKED_DATE)

    def mention(self, role: SignerRole, lines: Sequence[str]) -> None:
        """Champs obligatoires où le signataire recopie la mention, ligne par ligne, avant de signer.
        Zoho ne vérifie pas le texte saisi : le bailleur le compare avant de contresigner."""
        page = self.document.total_pages - 1
        x, width, height = MENTION_FIELD
        for number, line in enumerate(lines, start=1):
            y = MENTION_FIRST_Y + (number - 1) * MENTION_LINE_PITCH
            self.add(role, "Textfield", page, (x, y, width, height), field_label=f"Mention ligne {number}",
                     field_name=f"Mention_{role.name}_{self._index}_{number}", description_tooltip=line,
                     **MENTION_TEXT)

    def add(self, role: SignerRole, kind: str, page: int, box: Box, **extra: Any) -> None:
        # Points entiers : Zoho refuse 288.0 ou 329.4 (« You have entered too many characters », code 9011).
        x, y, width, height = (round(value) for value in box)
        self._append(role, kind, page, {"x_coord": x, "y_coord": y, "abs_width": width, "abs_height": height}, extra)

    def add_relative(self, role: SignerRole, kind: str, page: int, box: Box) -> None:
        x, y, width, height = box
        self._append(role, kind, page, {"x_value": x, "y_value": y, "width": width, "height": height}, {})

    def _append(self, role: SignerRole, kind: str, page: int, position: Dict[str, float],
                extra: Dict[str, Any]) -> None:
        field: Dict[str, Any] = {
            "field_type_name": kind,
            "field_label": kind,
            "field_name": f"{kind}_{role.name}_{self._index}_{page}",
            "document_id": self.document.document_id,
            "action_id": self._action_ids[role],
            "page_no": page,
            "is_mandatory": True,
            **position,
            **extra,
        }
        self._fields[role][_GROUP_OF[kind]].append(field)


def initial_count(fields: Fields, role: SignerRole, document_id: Optional[str] = None) -> int:
    """Nombre de paraphes d'un signataire (sur un document, ou sur toute l'enveloppe)."""
    return sum(
        1
        for f in fields[role]["image_fields"]
        if f["field_type_name"] == "Initial" and (document_id is None or f["document_id"] == document_id)
    )
