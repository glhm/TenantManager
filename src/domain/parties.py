"""Les personnes du bail : locataire et garant."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from src.domain.errors import InvalidLease


@dataclass(frozen=True)
class Tenant:
    """Le locataire, en tant que personne.

    La date et le lieu de naissance sont du texte libre recopié tel quel dans le bail.
    """

    full_name: str
    email: str = ""
    birth_date: str = ""
    birth_place: str = ""
    phone: str = ""  # tel que saisi ; sert au code de vérification par SMS de la signature

    def __post_init__(self) -> None:
        if not self.full_name.strip():
            raise InvalidLease("Le locataire doit avoir un nom")


@dataclass(frozen=True)
class Landlord:
    """Le bailleur, signataire du bail."""

    full_name: str
    email: str


class Guarantor(ABC):
    """Garantie du bail. Chaque type sait ce qu'il exige."""

    @abstractmethod
    def requires_caution_act(self) -> bool:
        """Faut-il faire signer un acte de cautionnement solidaire ?"""


@dataclass(frozen=True)
class PhysicalGuarantor(Guarantor):
    """Caution solidaire d'une personne physique."""

    full_name: str
    address: str = ""
    birth_date: str = ""
    birth_place: str = ""
    email: str = ""
    phone: str = ""

    def __post_init__(self) -> None:
        if not self.full_name.strip():
            raise InvalidLease("Le garant doit avoir un nom")

    def requires_caution_act(self) -> bool:
        return True


@dataclass(frozen=True)
class VisaleGuarantor(Guarantor):
    """Garantie Visale (Action Logement) : le contrat Visale est annexé au bail, pas d'acte de caution."""

    visa_number: str = ""
    contract_number: str = ""
    issue_date: str = ""

    def requires_caution_act(self) -> bool:
        return False
