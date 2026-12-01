"""Exceptions du domaine."""


class DomainError(Exception):
    """Base des erreurs métier."""


class InvalidLease(DomainError):
    """Un bail ne respecte pas un invariant (dates incohérentes, champ obligatoire vide...)."""
